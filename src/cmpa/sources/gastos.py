"""Collector and extractor for CMPA cabinet expenses (gastos QBM)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx
import pyarrow as pa
import pyarrow.parquet as pq

from cmpa.http import HttpClient, RobotsDisallowedError, is_from_cache
from cmpa.logging import get_logger
from cmpa.manifest import Manifest, compute_content_hash, compute_sha256
from cmpa.parsers.gastos_json import (
    GASTO_LANCAMENTO_SCHEMA,
    PARSER_VERSION,
    parse,
    parse_setores,
)
from cmpa.storage import Storage, raw_storage_key

SOURCE_NAME = "gastos"
MANIFEST_SOURCE_SETORES = "gastos_setores"
ENTITY_GASTO_LANCAMENTO = "gasto_lancamento"
API_BASE_URL = "https://portal-api.camarapoa.rs.gov.br/v1"
CURRENT_LEGISLATURA_START = date(2025, 1, 1)
DEFAULT_RECENT_MONTHS = 3
JSON_HEADERS = {"Accept": "application/json"}

logger = get_logger(__name__)


@dataclass(slots=True)
class GastosIngestSummary:
    """Counters summarizing an ingestion run for cabinet expenses."""

    source: str
    months_scanned: int = 0
    sectors_discovered: int = 0
    downloaded: int = 0
    unchanged: int = 0
    from_cache: int = 0
    errors: int = 0


@dataclass(slots=True)
class GastosExtractSummary:
    """Counters summarizing an extraction run for cabinet expenses."""

    source: str
    extracted: int = 0
    rows: int = 0
    empty_files: int = 0
    errors: int = 0


def build_setores_url(year: int, month: int) -> str:
    """Build the API URL listing active sectors for ``month/year``."""
    return f"{API_BASE_URL}/lancamentos/setores.json?tipos[]=GAB&tipos[]=PEN&mes={month:02d}/{year}"


def build_lancamentos_url(year: int, month: int, setor_id: int) -> str:
    """Build the API URL returning monthly QBM entries for ``setor_id``."""
    return (
        f"{API_BASE_URL}/lancamentos.json"
        f"?mes={month:02d}/{year}&setor_id={setor_id}&agregadores=true"
    )


def iter_months(start: date, end: date) -> list[tuple[int, int]]:
    """Return all ``(year, month)`` pairs between ``start`` and ``end`` inclusive."""
    start_ym = start.year * 12 + (start.month - 1)
    end_ym = end.year * 12 + (end.month - 1)
    if start_ym > end_ym:
        return []
    return [(ym // 12, (ym % 12) + 1) for ym in range(start_ym, end_ym + 1)]


def _subtract_months(ref_month: date, months: int) -> date:
    ym = ref_month.year * 12 + (ref_month.month - 1) - months
    return date(ym // 12, (ym % 12) + 1, 1)


def _fetch_and_record(
    http_client: HttpClient,
    storage: Storage,
    manifest: Manifest,
    *,
    manifest_source: str,
    url: str,
    year: int,
    summary: GastosIngestSummary,
) -> bytes | None:
    try:
        response = http_client.get(url, headers=JSON_HEADERS)
    except (httpx.HTTPError, RobotsDisallowedError) as exc:
        logger.error(
            "ingest_gastos_request_failed",
            source=manifest_source,
            url=url,
            error=str(exc),
        )
        summary.errors += 1
        return None

    if is_from_cache(response):
        summary.from_cache += 1

    raw_bytes = response.content
    sha256 = compute_sha256(raw_bytes)
    content_type = response.headers.get("content-type") or "application/json; charset=utf-8"
    content_hash = compute_content_hash(raw_bytes, content_type)
    now = datetime.now(UTC)

    latest = manifest.get_latest(manifest_source, url)
    if latest is not None and (latest.sha256 == sha256 or latest.content_hash == content_hash):
        manifest.record_check(manifest_source, url, latest.sha256, checked_at=now)
        summary.unchanged += 1
        return raw_bytes

    storage_key = raw_storage_key(SOURCE_NAME, year, sha256, "json")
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
    if is_new:
        summary.downloaded += 1
    else:
        summary.unchanged += 1
    return raw_bytes


def ingest_gastos(
    http_client: HttpClient,
    storage: Storage,
    manifest: Manifest,
    *,
    since: date | None = None,
    full: bool = False,
    recent_months: int = DEFAULT_RECENT_MONTHS,
    today: date | None = None,
) -> GastosIngestSummary:
    """Collect active sectors and monthly QBM expense statements from ``portal-api``."""
    ref_today = today or date.today()
    start_date = since or CURRENT_LEGISLATURA_START
    cutoff_month = _subtract_months(ref_today.replace(day=1), max(recent_months - 1, 0))

    summary = GastosIngestSummary(source=SOURCE_NAME)

    for year, month in iter_months(start_date, ref_today):
        summary.months_scanned += 1
        is_closed = date(year, month, 1) < cutoff_month
        setores_url = build_setores_url(year, month)

        setores_raw: bytes | None = None
        if is_closed and not full:
            latest_setores = manifest.get_latest(MANIFEST_SOURCE_SETORES, setores_url)
            if latest_setores is not None and storage.exists(latest_setores.storage_key):
                setores_raw = storage.get_bytes(latest_setores.storage_key)
                summary.unchanged += 1

        if setores_raw is None:
            setores_raw = _fetch_and_record(
                http_client,
                storage,
                manifest,
                manifest_source=MANIFEST_SOURCE_SETORES,
                url=setores_url,
                year=year,
                summary=summary,
            )

        if setores_raw is None:
            continue

        try:
            setores = parse_setores(setores_raw)
        except ValueError as exc:
            logger.error(
                "ingest_setores_parse_failed",
                source=MANIFEST_SOURCE_SETORES,
                url=setores_url,
                error=str(exc),
            )
            summary.errors += 1
            continue

        summary.sectors_discovered += len(setores)

        for setor in setores:
            lanc_url = build_lancamentos_url(year, month, setor.setor_id)
            if is_closed and not full and manifest.has_successful_url(SOURCE_NAME, lanc_url):
                summary.unchanged += 1
                continue

            _fetch_and_record(
                http_client,
                storage,
                manifest,
                manifest_source=SOURCE_NAME,
                url=lanc_url,
                year=year,
                summary=summary,
            )

    logger.info(
        "ingest_completed",
        source=summary.source,
        months_scanned=summary.months_scanned,
        sectors_discovered=summary.sectors_discovered,
        downloaded=summary.downloaded,
        unchanged=summary.unchanged,
        from_cache=summary.from_cache,
        errors=summary.errors,
    )
    return summary


def _write_parquet(
    records: list[dict[str, Any]],
    *,
    sha256: str,
    storage: Storage | None,
    output_dir: Path | None,
) -> None:
    table = pa.Table.from_pylist(records, schema=GASTO_LANCAMENTO_SCHEMA)
    filename = f"part-{sha256[:12]}.parquet"
    if output_dir is not None:
        entity_dir = output_dir / ENTITY_GASTO_LANCAMENTO
        entity_dir.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, entity_dir / filename)
        return

    assert storage is not None
    sink = pa.BufferOutputStream()
    pq.write_table(table, sink)
    key = f"extracted/{SOURCE_NAME}/{ENTITY_GASTO_LANCAMENTO}/{filename}"
    storage.put_bytes(key, sink.getvalue().to_pybytes())


def _enrich_records(
    raw: bytes,
    *,
    sha256: str,
    source_url: str,
    extracted_at: datetime,
) -> list[dict[str, Any]]:
    records = parse(raw, source_url=source_url)
    return [
        {
            **row,
            "_raw_sha256": sha256,
            "_source_url": source_url,
            "_parser_version": PARSER_VERSION,
            "_extracted_at": extracted_at,
        }
        for row in records
    ]


def _is_non_lancamento_fixture(path: Path) -> bool:
    name = path.name.lower()
    return name.startswith("setores") or name.startswith("expected")


def extract_gastos(
    storage: Storage,
    manifest: Manifest,
    *,
    reprocess: bool = False,
    input_dir: Path | None = None,
    output_dir: Path | None = None,
) -> GastosExtractSummary:
    """Extract cabinet expense entries from raw JSON files into Parquet."""
    summary = GastosExtractSummary(source=SOURCE_NAME)
    now = datetime.now(UTC)

    if input_dir is not None:
        for json_path in sorted(input_dir.glob("*.json")):
            if _is_non_lancamento_fixture(json_path):
                continue

            raw = json_path.read_bytes()
            sha256 = compute_sha256(raw)
            source_url = json_path.resolve().as_uri()
            try:
                enriched = _enrich_records(
                    raw,
                    sha256=sha256,
                    source_url=source_url,
                    extracted_at=now,
                )
                if enriched:
                    _write_parquet(
                        enriched,
                        sha256=sha256,
                        storage=storage,
                        output_dir=output_dir,
                    )
                else:
                    summary.empty_files += 1
                summary.extracted += 1
                summary.rows += len(enriched)
            except Exception as exc:
                logger.error(
                    "extract_failed",
                    source=SOURCE_NAME,
                    path=str(json_path),
                    error=str(exc),
                )
                summary.errors += 1

        logger.info(
            "extract_completed",
            source=summary.source,
            extracted=summary.extracted,
            rows=summary.rows,
            empty_files=summary.empty_files,
            errors=summary.errors,
        )
        return summary

    pending = manifest.list_pending_extraction(SOURCE_NAME, PARSER_VERSION, reprocess=reprocess)
    for entry in pending:
        extracted_at = datetime.now(UTC)
        try:
            raw = storage.get_bytes(entry.storage_key)
            enriched = _enrich_records(
                raw,
                sha256=entry.sha256,
                source_url=entry.url,
                extracted_at=extracted_at,
            )
            if enriched:
                _write_parquet(
                    enriched,
                    sha256=entry.sha256,
                    storage=storage,
                    output_dir=output_dir,
                )
            else:
                summary.empty_files += 1
            manifest.mark_extracted(
                source=SOURCE_NAME,
                url=entry.url,
                sha256=entry.sha256,
                parser_version=PARSER_VERSION,
                extracted_at=extracted_at,
            )
            summary.extracted += 1
            summary.rows += len(enriched)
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
        rows=summary.rows,
        empty_files=summary.empty_files,
        errors=summary.errors,
    )
    return summary
