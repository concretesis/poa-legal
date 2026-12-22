"""Collector and extractor for CMPA's monthly attendance reports (efetividade dos vereadores)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
import pyarrow as pa
import pyarrow.parquet as pq

from cmpa.http import HttpClient, RobotsDisallowedError, is_from_cache
from cmpa.logging import get_logger
from cmpa.manifest import Manifest, compute_content_hash, compute_sha256
from cmpa.parsers.efetividade_pdf import (
    ADENDO_SCHEMA,
    NOTA_SCHEMA,
    PARSER_VERSION,
    REGISTRO_SCHEMA,
    SESSAO_SCHEMA,
    VEREADOR_SCHEMA,
    EfetividadeParseError,
    parse_amendment,
    parse_listing,
    parse_report,
    parse_report_path,
)
from cmpa.storage import Storage, raw_storage_key

SOURCE_NAME = "efetividade"

BASE_URL = "https://transparencia.camarapoa.rs.gov.br"
LISTING_URL = BASE_URL + "/vereadores/efetividade"

# The current legislature (XIX) started in January 2025.
EFETIVIDADE_DESDE_ANO = 2025

logger = get_logger(__name__)


@dataclass(slots=True)
class EfetividadeIngestSummary:
    """Counters summarizing an attendance report ingestion run."""

    source: str
    reports_discovered: int = 0
    downloaded: int = 0
    unchanged: int = 0
    from_cache: int = 0
    errors: int = 0


@dataclass(slots=True)
class EfetividadeExtractSummary:
    """Counters summarizing an attendance report extraction run."""

    source: str
    extracted: int = 0
    vereador_rows: int = 0
    registro_rows: int = 0
    sessao_rows: int = 0
    nota_rows: int = 0
    adendos: int = 0
    errors: int = 0


def _fetch(
    http_client: HttpClient, url: str, summary: EfetividadeIngestSummary
) -> httpx.Response | None:
    try:
        response = http_client.get(url)
    except (httpx.HTTPError, RobotsDisallowedError) as exc:
        logger.error(
            "ingest_efetividade_request_failed", source=SOURCE_NAME, url=url, error=str(exc)
        )
        summary.errors += 1
        return None
    if is_from_cache(response):
        summary.from_cache += 1
    return response


def ingest_efetividade(
    http_client: HttpClient,
    storage: Storage,
    manifest: Manifest,
    *,
    since_year: int = EFETIVIDADE_DESDE_ANO,
) -> EfetividadeIngestSummary:
    """Fetch every report and amendment from ``since_year`` on.

    The whole set is about 15 files a year, so each run checks all of them: the Chamber
    corrects past months, and a replaced PDF keeps its URL.
    """
    summary = EfetividadeIngestSummary(source=SOURCE_NAME)
    listing = _fetch(http_client, LISTING_URL, summary)
    links = parse_listing(listing.content) if listing is not None else []
    if listing is not None and not links:
        logger.error("ingest_efetividade_listing_empty", source=SOURCE_NAME, url=LISTING_URL)
        summary.errors += 1

    for link in links:
        if link.ano < since_year:
            continue
        summary.reports_discovered += 1
        url = BASE_URL + link.path
        response = _fetch(http_client, url, summary)
        if response is None:
            continue

        raw = response.content
        sha256 = compute_sha256(raw)
        content_type = response.headers.get("content-type")
        now = datetime.now(UTC)
        latest = manifest.get_latest(SOURCE_NAME, url)
        if latest is not None and latest.sha256 == sha256:
            manifest.record_check(SOURCE_NAME, url, sha256, checked_at=now)
            summary.unchanged += 1
            continue

        storage_key = raw_storage_key(SOURCE_NAME, link.ano, sha256, "pdf")
        storage.put_bytes(storage_key, raw)
        manifest.record_download(
            source=SOURCE_NAME,
            url=url,
            sha256=sha256,
            content_hash=compute_content_hash(raw, content_type),
            storage_key=storage_key,
            content_type=content_type,
            size_bytes=len(raw),
            http_status=response.status_code,
            downloaded_at=now,
        )
        summary.downloaded += 1

    logger.info(
        "ingest_completed",
        source=summary.source,
        reports_discovered=summary.reports_discovered,
        downloaded=summary.downloaded,
        unchanged=summary.unchanged,
        from_cache=summary.from_cache,
        errors=summary.errors,
    )
    return summary


def _write_parquet(
    storage: Storage, records: list[dict[str, Any]], schema: pa.Schema, entity: str, part: str
) -> None:
    sink = pa.BufferOutputStream()
    pq.write_table(pa.Table.from_pylist(records, schema=schema), sink)
    storage.put_bytes(
        f"extracted/{SOURCE_NAME}/{entity}/part-{part}.parquet", sink.getvalue().to_pybytes()
    )


def extract_efetividade(
    storage: Storage,
    manifest: Manifest,
    *,
    reprocess: bool = False,
) -> EfetividadeExtractSummary:
    """Turn each PDF into people, records, sessions and notes, or into an amendment text."""
    summary = EfetividadeExtractSummary(source=SOURCE_NAME)

    for entry in manifest.list_pending_extraction(SOURCE_NAME, PARSER_VERSION, reprocess=reprocess):
        extracted_at = datetime.now(UTC)
        lineage = {
            "_raw_sha256": entry.sha256,
            "_source_url": entry.url,
            "_parser_version": PARSER_VERSION,
            "_extracted_at": extracted_at,
        }
        try:
            link = parse_report_path(entry.url)
            if link is None:
                raise EfetividadeParseError(f"unexpected report URL: {entry.url}")
            raw = storage.get_bytes(entry.storage_key)
            # The same amendment can be published for two months, so the hash is not enough.
            part = f"{link.ano}-{link.mes:02d}-{entry.sha256[:12]}"
            if link.adendo:
                record = {"ano": link.ano, "mes": link.mes, "texto": parse_amendment(raw)}
                _write_parquet(storage, [{**record, **lineage}], ADENDO_SCHEMA, "adendo", part)
                summary.adendos += 1
            else:
                report = parse_report(raw, ano=link.ano, mes=link.mes)
                for entity, rows, schema in (
                    ("vereador", report.vereadores, VEREADOR_SCHEMA),
                    ("registro", report.registros, REGISTRO_SCHEMA),
                    ("sessao", report.sessoes, SESSAO_SCHEMA),
                    ("nota", report.notas, NOTA_SCHEMA),
                ):
                    _write_parquet(
                        storage, [{**row, **lineage} for row in rows], schema, entity, part
                    )
                summary.vereador_rows += len(report.vereadores)
                summary.registro_rows += len(report.registros)
                summary.sessao_rows += len(report.sessoes)
                summary.nota_rows += len(report.notas)
            manifest.mark_extracted(
                source=SOURCE_NAME,
                url=entry.url,
                sha256=entry.sha256,
                parser_version=PARSER_VERSION,
                extracted_at=extracted_at,
            )
            summary.extracted += 1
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
        vereador_rows=summary.vereador_rows,
        registro_rows=summary.registro_rows,
        sessao_rows=summary.sessao_rows,
        nota_rows=summary.nota_rows,
        adendos=summary.adendos,
        errors=summary.errors,
    )
    return summary
