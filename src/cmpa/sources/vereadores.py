"""Collector and extractor for CMPA councilors (vereadores)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pyarrow as pa
import pyarrow.parquet as pq

from cmpa.http import HttpClient, RobotsDisallowedError, is_from_cache
from cmpa.logging import get_logger
from cmpa.manifest import Manifest, compute_content_hash, compute_sha256
from cmpa.parsers.vereadores_html import (
    PARSER_VERSION,
    VEREADOR_SNAPSHOT_SCHEMA,
    extract_og_url,
    extract_profile_urls,
    parse,
)
from cmpa.storage import Storage, raw_storage_key

SOURCE_NAME = "vereadores"
ENTITY_NAME = "vereador_snapshot"
LISTING_URL = "https://www.camarapoa.rs.gov.br/vereadores"

logger = get_logger(__name__)


@dataclass(slots=True)
class IngestSummary:
    """Counters summarizing an ingestion run for a single source."""

    source: str
    downloaded: int = 0
    unchanged: int = 0
    from_cache: int = 0
    errors: int = 0


@dataclass(slots=True)
class ExtractSummary:
    """Counters summarizing an extraction run for a single source."""

    source: str
    extracted: int = 0
    rows: int = 0
    errors: int = 0


def ingest_vereadores(
    http_client: HttpClient,
    storage: Storage,
    manifest: Manifest,
    *,
    full: bool = False,
) -> IngestSummary:
    """Download the councilors listing and individual profiles, storing unchanged snapshots once."""
    summary = IngestSummary(source=SOURCE_NAME)

    def fetch_and_store(url: str) -> bytes | None:
        try:
            response = http_client.get(url)
        except (httpx.HTTPError, RobotsDisallowedError) as exc:
            logger.error("ingest_fetch_failed", source=SOURCE_NAME, url=url, error=str(exc))
            summary.errors += 1
            return None

        if is_from_cache(response):
            summary.from_cache += 1

        raw_bytes = response.content
        sha256 = compute_sha256(raw_bytes)
        content_type = response.headers.get("content-type")
        content_hash = compute_content_hash(raw_bytes, content_type)
        now = datetime.now(UTC)

        latest = manifest.get_latest(SOURCE_NAME, url)
        if (
            not full
            and latest is not None
            and (latest.sha256 == sha256 or latest.content_hash == content_hash)
        ):
            manifest.record_check(SOURCE_NAME, url, latest.sha256, checked_at=now)
            summary.unchanged += 1
            return raw_bytes

        if (
            full
            and latest is not None
            and (latest.sha256 == sha256 or latest.content_hash == content_hash)
        ):
            manifest.record_check(SOURCE_NAME, url, latest.sha256, checked_at=now)
            summary.unchanged += 1
            return raw_bytes

        storage_key = raw_storage_key(SOURCE_NAME, now.year, sha256, "html")
        storage.put_bytes(storage_key, raw_bytes)
        manifest.record_download(
            source=SOURCE_NAME,
            url=url,
            sha256=sha256,
            content_hash=content_hash,
            storage_key=storage_key,
            content_type=content_type,
            size_bytes=len(raw_bytes),
            http_status=response.status_code,
            downloaded_at=now,
        )
        summary.downloaded += 1
        return raw_bytes

    listing_bytes = fetch_and_store(LISTING_URL)
    if listing_bytes is None:
        logger.info(
            "ingest_completed",
            source=summary.source,
            downloaded=summary.downloaded,
            unchanged=summary.unchanged,
            from_cache=summary.from_cache,
            errors=summary.errors,
        )
        return summary

    profile_urls = extract_profile_urls(listing_bytes)
    for profile_url in profile_urls:
        fetch_and_store(profile_url)

    logger.info(
        "ingest_completed",
        source=summary.source,
        downloaded=summary.downloaded,
        unchanged=summary.unchanged,
        from_cache=summary.from_cache,
        errors=summary.errors,
        profiles_discovered=len(profile_urls),
    )
    return summary


def _write_parquet(
    records: list[dict[str, Any]],
    *,
    sha256: str,
    storage: Storage | None,
    output_dir: Path | None,
) -> None:
    table = pa.Table.from_pylist(records, schema=VEREADOR_SNAPSHOT_SCHEMA)
    filename = f"part-{sha256[:12]}.parquet"
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, output_dir / filename)
        return

    assert storage is not None
    sink = pa.BufferOutputStream()
    pq.write_table(table, sink)
    key = f"extracted/{SOURCE_NAME}/{ENTITY_NAME}/{filename}"
    storage.put_bytes(key, sink.getvalue().to_pybytes())


def _enrich_records(
    records: list[dict[str, Any]],
    *,
    sha256: str,
    source_url: str,
    coletado_em: datetime,
    extracted_at: datetime,
) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for row in records:
        enriched.append(
            {
                **row,
                "coletado_em": coletado_em,
                "_raw_sha256": sha256,
                "_source_url": source_url,
                "_parser_version": PARSER_VERSION,
                "_extracted_at": extracted_at,
            }
        )
    return enriched


def extract_vereadores(
    storage: Storage,
    manifest: Manifest,
    *,
    reprocess: bool = False,
    input_dir: Path | None = None,
    output_dir: Path | None = None,
) -> ExtractSummary:
    """Extract councilor snapshots from raw HTML files into Parquet."""
    summary = ExtractSummary(source=SOURCE_NAME)
    now = datetime.now(UTC)

    if input_dir is not None:
        for html_path in sorted(input_dir.glob("*.html")):
            raw = html_path.read_bytes()
            sha256 = compute_sha256(raw)
            source_url = extract_og_url(raw) or html_path.resolve().as_uri()
            try:
                records = parse(raw, source_url=source_url)
                enriched = _enrich_records(
                    records,
                    sha256=sha256,
                    source_url=source_url,
                    coletado_em=now,
                    extracted_at=now,
                )
                _write_parquet(
                    enriched,
                    sha256=sha256,
                    storage=storage,
                    output_dir=output_dir,
                )
                summary.extracted += 1
                summary.rows += len(enriched)
            except Exception as exc:
                logger.error(
                    "extract_failed",
                    source=SOURCE_NAME,
                    path=str(html_path),
                    error=str(exc),
                )
                summary.errors += 1

        logger.info(
            "extract_completed",
            source=summary.source,
            extracted=summary.extracted,
            rows=summary.rows,
            errors=summary.errors,
        )
        return summary

    pending = manifest.list_pending_extraction(SOURCE_NAME, PARSER_VERSION, reprocess=reprocess)
    for entry in pending:
        extracted_at = datetime.now(UTC)
        try:
            raw = storage.get_bytes(entry.storage_key)
            records = parse(raw, source_url=entry.url)
            enriched = _enrich_records(
                records,
                sha256=entry.sha256,
                source_url=entry.url,
                coletado_em=entry.downloaded_at,
                extracted_at=extracted_at,
            )
            _write_parquet(
                enriched,
                sha256=entry.sha256,
                storage=storage,
                output_dir=output_dir,
            )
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
        errors=summary.errors,
    )
    return summary
