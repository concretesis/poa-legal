"""Collector and extractor for CMPA roll-call votes (votacoes.camarapoa.rs.gov.br)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pyarrow as pa
import pyarrow.parquet as pq

from cmpa.http import HttpClient, RobotsDisallowedError, is_from_cache
from cmpa.listing import ListingPager, following_page
from cmpa.logging import get_logger
from cmpa.manifest import Manifest, compute_content_hash, compute_sha256
from cmpa.parsers.votacoes_csv import (
    PARSER_VERSION,
    VOTACAO_SCHEMA,
    VOTO_SCHEMA,
    parse_votacao_csv,
)
from cmpa.parsers.votacoes_html import has_next_page, parse_detail, parse_listing
from cmpa.storage import Storage, raw_storage_key

SOURCE_NAME = "votacoes"
MANIFEST_SOURCE_LISTAGEM = "votacoes_listagem"
MANIFEST_SOURCE_DETALHE = "votacoes_detalhe"
ENTITY_VOTACAO = "votacao"
ENTITY_VOTO = "voto"

BASE_URL = "https://votacoes.camarapoa.rs.gov.br"
LISTING_URL_TEMPLATE = BASE_URL + "/votacoes?filtro=nominais&page={page}"
DETAIL_URL_TEMPLATE = BASE_URL + "/votacoes/{votacao_id}"
CSV_URL_TEMPLATE = BASE_URL + "/votacoes/por_votacao.csv?votacao_id={votacao_id}"

# Scope agreed for the dashboard: roll-call votes from August 2026 onward.
VOTACOES_DESDE = date(2026, 8, 1)
# Recent votes are fetched again for a while in case the export is corrected.
RECHECK_DAYS = 14
MAX_PAGES = 500

logger = get_logger(__name__)


@dataclass(slots=True)
class VotacoesIngestSummary:
    """Counters summarizing a roll-call vote ingestion run."""

    source: str
    pages_scanned: int = 0
    votacoes_discovered: int = 0
    skipped_sem_csv: int = 0
    repeated_in_listing: int = 0
    recovered: int = 0
    downloaded: int = 0
    unchanged: int = 0
    from_cache: int = 0
    errors: int = 0


@dataclass(slots=True)
class VotacoesExtractSummary:
    """Counters summarizing a roll-call vote extraction run."""

    source: str
    extracted: int = 0
    votacao_rows: int = 0
    voto_rows: int = 0
    errors: int = 0


def build_csv_url(votacao_id: int) -> str:
    return CSV_URL_TEMPLATE.format(votacao_id=votacao_id)


def _fetch_and_record(
    http_client: HttpClient,
    storage: Storage,
    manifest: Manifest,
    *,
    manifest_source: str,
    url: str,
    year: int,
    ext: str,
    summary: VotacoesIngestSummary,
    missing_ok: bool = False,
) -> bytes | None:
    try:
        response = http_client.get(url)
    except (httpx.HTTPError, RobotsDisallowedError) as exc:
        if (
            missing_ok
            and isinstance(exc, httpx.HTTPStatusError)
            and exc.response.status_code == httpx.codes.NOT_FOUND
        ):
            return None
        logger.error(
            "ingest_votacoes_request_failed", source=manifest_source, url=url, error=str(exc)
        )
        summary.errors += 1
        return None

    if is_from_cache(response):
        summary.from_cache += 1

    raw_bytes = response.content
    sha256 = compute_sha256(raw_bytes)
    content_type = response.headers.get("content-type")
    content_hash = compute_content_hash(raw_bytes, content_type)
    now = datetime.now(UTC)

    latest = manifest.get_latest(manifest_source, url)
    if latest is not None and (latest.sha256 == sha256 or latest.content_hash == content_hash):
        manifest.record_check(manifest_source, url, latest.sha256, checked_at=now)
        if manifest_source == SOURCE_NAME:  # counters describe vote CSVs, not listing pages
            summary.unchanged += 1
        return raw_bytes

    storage_key = raw_storage_key(SOURCE_NAME, year, sha256, ext)
    storage.put_bytes(storage_key, raw_bytes)
    is_new = manifest.record_download(
        source=manifest_source,
        url=url,
        sha256=sha256,
        content_hash=content_hash,
        storage_key=storage_key,
        content_type=content_type,
        size_bytes=len(raw_bytes),
        http_status=response.status_code,
        downloaded_at=now,
    )
    if manifest_source == SOURCE_NAME:
        if is_new:
            summary.downloaded += 1
        else:
            summary.unchanged += 1
    return raw_bytes


def _missing_ids(listed: dict[int, date], since: date) -> list[int]:
    """Return the vote numbers absent from the listing between the cutoff and the newest vote."""
    in_scope = [votacao_id for votacao_id, data in listed.items() if data >= since]
    if not in_scope:
        return []
    oldest = min(in_scope)
    before = [votacao_id for votacao_id in listed if votacao_id < oldest]
    first = max(before) + 1 if before else oldest
    return [votacao_id for votacao_id in range(first, max(in_scope)) if votacao_id not in listed]


def _find_unlisted_votes(
    http_client: HttpClient,
    storage: Storage,
    manifest: Manifest,
    *,
    listed: dict[int, date],
    since: date,
    summary: VotacoesIngestSummary,
) -> list[tuple[int, date]]:
    """Open the page of each missing number and return the roll-call votes on bills.

    The portal repeats rows between listing pages, which pushes other votes out of the
    listing. Voice votes are numbered in the same sequence, so most gaps are not votes lost.
    """
    found: list[tuple[int, date]] = []
    for votacao_id in _missing_ids(listed, since):
        url = DETAIL_URL_TEMPLATE.format(votacao_id=votacao_id)
        known = manifest.get_latest(MANIFEST_SOURCE_DETALHE, url)
        raw = (
            storage.get_bytes(known.storage_key)
            if known is not None
            else _fetch_and_record(
                http_client,
                storage,
                manifest,
                manifest_source=MANIFEST_SOURCE_DETALHE,
                url=url,
                year=listed[max(listed)].year,
                ext="html",
                summary=summary,
                missing_ok=True,
            )
        )
        if raw is None:
            continue
        try:
            detail = parse_detail(raw)
        except ValueError as exc:
            logger.error("ingest_votacoes_detail_unreadable", url=url, error=str(exc))
            summary.errors += 1
            continue
        if detail.nominal and detail.e_proposicao and detail.data >= since:
            found.append((votacao_id, detail.data))
    return found


def ingest_votacoes(
    http_client: HttpClient,
    storage: Storage,
    manifest: Manifest,
    *,
    since: date = VOTACOES_DESDE,
    full: bool = False,
    today: date | None = None,
    max_pages: int = MAX_PAGES,
) -> VotacoesIngestSummary:
    """Fetch the CSV of each roll-call vote on a bill since ``since``.

    Walks the listing (newest first), then checks the vote numbers it did not show.
    """
    ref_today = today or date.today()
    recheck_from = ref_today - timedelta(days=RECHECK_DAYS)
    summary = VotacoesIngestSummary(source=SOURCE_NAME)

    listed: dict[int, date] = {}

    def fetch_csv(votacao_id: int, data: date) -> None:
        csv_url = build_csv_url(votacao_id)
        is_old = data < recheck_from
        if is_old and not full and manifest.has_successful_url(SOURCE_NAME, csv_url):
            summary.unchanged += 1
            return
        _fetch_and_record(
            http_client,
            storage,
            manifest,
            manifest_source=SOURCE_NAME,
            url=csv_url,
            year=data.year,
            ext="csv",
            summary=summary,
        )

    walked_to_the_end = False
    pager = ListingPager(LISTING_URL_TEMPLATE.format(page=1))
    for listing_url in pager:
        if summary.pages_scanned >= max_pages:
            break
        listing_raw = _fetch_and_record(
            http_client,
            storage,
            manifest,
            manifest_source=MANIFEST_SOURCE_LISTAGEM,
            url=listing_url,
            year=ref_today.year,
            ext="html",
            summary=summary,
        )
        if listing_raw is None:
            logger.error("ingest_votacoes_listing_failed", source=SOURCE_NAME, url=listing_url)
            pager.failed()
            continue

        summary.pages_scanned += 1
        reached_cutoff = False
        for row in parse_listing(listing_raw):
            if row.votacao_id in listed:
                summary.repeated_in_listing += 1
                continue
            listed[row.votacao_id] = row.data
            if row.data < since:
                reached_cutoff = True
                continue
            summary.votacoes_discovered += 1
            if not row.e_proposicao:
                summary.skipped_sem_csv += 1
                continue
            fetch_csv(row.votacao_id, row.data)

        is_last = reached_cutoff or not has_next_page(listing_raw)
        walked_to_the_end = walked_to_the_end or is_last
        pager.read(None if is_last else following_page(listing_url))

    if pager.unread:
        logger.error("ingest_listing_incomplete", source=SOURCE_NAME, unread_pages=pager.unread)
    elif walked_to_the_end:
        unlisted = _find_unlisted_votes(
            http_client, storage, manifest, listed=listed, since=since, summary=summary
        )
        for votacao_id, data in unlisted:
            summary.recovered += 1
            summary.votacoes_discovered += 1
            fetch_csv(votacao_id, data)

    logger.info(
        "ingest_completed",
        source=summary.source,
        pages_scanned=summary.pages_scanned,
        votacoes_discovered=summary.votacoes_discovered,
        skipped_sem_csv=summary.skipped_sem_csv,
        repeated_in_listing=summary.repeated_in_listing,
        recovered=summary.recovered,
        downloaded=summary.downloaded,
        unchanged=summary.unchanged,
        from_cache=summary.from_cache,
        errors=summary.errors,
    )
    return summary


def _votacao_id_from_url(url: str) -> int:
    return int(httpx.URL(url).params["votacao_id"])


def _write_parquet(
    storage: Storage, records: list[dict[str, Any]], schema: pa.Schema, entity: str, sha256: str
) -> None:
    table = pa.Table.from_pylist(records, schema=schema)
    sink = pa.BufferOutputStream()
    pq.write_table(table, sink)
    key = f"extracted/{SOURCE_NAME}/{entity}/part-{sha256[:12]}.parquet"
    storage.put_bytes(key, sink.getvalue().to_pybytes())


def extract_votacoes(
    storage: Storage,
    manifest: Manifest,
    *,
    reprocess: bool = False,
) -> VotacoesExtractSummary:
    """Turn each downloaded vote CSV into one ``votacao`` row and its ``voto`` rows."""
    summary = VotacoesExtractSummary(source=SOURCE_NAME)

    for entry in manifest.list_pending_extraction(SOURCE_NAME, PARSER_VERSION, reprocess=reprocess):
        extracted_at = datetime.now(UTC)
        lineage = {
            "_raw_sha256": entry.sha256,
            "_source_url": entry.url,
            "_parser_version": PARSER_VERSION,
            "_extracted_at": extracted_at,
        }
        try:
            raw = storage.get_bytes(entry.storage_key)
            votacao, votos = parse_votacao_csv(raw, votacao_id=_votacao_id_from_url(entry.url))
            _write_parquet(
                storage, [{**votacao, **lineage}], VOTACAO_SCHEMA, ENTITY_VOTACAO, entry.sha256
            )
            _write_parquet(
                storage, [{**v, **lineage} for v in votos], VOTO_SCHEMA, ENTITY_VOTO, entry.sha256
            )
            manifest.mark_extracted(
                source=SOURCE_NAME,
                url=entry.url,
                sha256=entry.sha256,
                parser_version=PARSER_VERSION,
                extracted_at=extracted_at,
            )
            summary.extracted += 1
            summary.votacao_rows += 1
            summary.voto_rows += len(votos)
        except Exception as exc:
            logger.error(
                "extract_failed",
                source=SOURCE_NAME,
                url=entry.url,
                sha256=entry.sha256,
                error=str(exc),
            )
            manifest.mark_extract_error(
                source=SOURCE_NAME,
                url=entry.url,
                sha256=entry.sha256,
                error=str(exc),
                extracted_at=extracted_at,
            )
            summary.errors += 1

    logger.info(
        "extract_completed",
        source=summary.source,
        extracted=summary.extracted,
        votacao_rows=summary.votacao_rows,
        voto_rows=summary.voto_rows,
        errors=summary.errors,
    )
    return summary
