"""Collector and extractor for CMPA plenary sessions (atas)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
from selectolax.lexbor import LexborHTMLParser

from cmpa.http import HttpClient, RobotsDisallowedError, is_from_cache
from cmpa.listing import ListingPager
from cmpa.logging import get_logger
from cmpa.manifest import Manifest, compute_content_hash, compute_sha256
from cmpa.parsers.anais_pdf import (
    FALA_PARTIDO_SCHEMA,
    parse_anais,
)
from cmpa.parsers.anais_pdf import (
    PARSER_VERSION as ANAIS_PARSER_VERSION,
)
from cmpa.parsers.assiduidade_html import (
    ASSIDUIDADE_PORTAL_SCHEMA,
    parse_assiduidade,
)
from cmpa.parsers.assiduidade_html import (
    PARSER_VERSION as ASSIDUIDADE_PARSER_VERSION,
)
from cmpa.parsers.ata_pdf import (
    PARSER_VERSION,
    PRESENCA_BRUTA_SCHEMA,
    SESSAO_SCHEMA,
    extract_sessao_id,
    parse_ata,
)
from cmpa.storage import Storage, raw_storage_key

SOURCE_NAME = "sessoes"
MANIFEST_SOURCE_ATA = "sessoes_ata"
MANIFEST_SOURCE_ANAIS = "sessoes_anais"
MANIFEST_SOURCE_ASSIDUIDADE = "sessoes_assiduidade"
ENTITY_SESSAO = "sessao"
ENTITY_PRESENCA = "presenca_bruta"
ENTITY_FALA = "fala_partido"
ENTITY_ASSIDUIDADE = "assiduidade_portal"
BASE_URL = "https://www.camarapoa.rs.gov.br"
LISTING_URL = f"{BASE_URL}/sessoes_plenarias"
ASSIDUIDADE_URL_TEMPLATE = (
    "https://votacoes.camarapoa.rs.gov.br/assiduidades?sessao_plenaria_id={sessao_id}"
)
CURRENT_LEGISLATURA = "XIX Legislatura"
# 2025 takes hours on the CMPA site; use ``since`` to collect it.
SESSOES_DESDE = date(2026, 1, 1)
ASSIDUIDADE_START_DATE = date(2026, 1, 1)
ASSIDUIDADE_RECHECK_DAYS = 14
BRASILIA_TZ = ZoneInfo("America/Sao_Paulo")

_DATE_BR_RE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")
_SESSAO_HREF_ID_RE = re.compile(r"/sessoes_plenarias/(\d+)")

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class SessionListingItem:
    """Metadata row parsed from a paginated ``/sessoes_plenarias`` listing page."""

    sessao_id: str
    detail_url: str
    titulo_sessao: str | None
    sessao_legislativa_texto: str | None
    legislatura_texto: str | None
    data: date | None


@dataclass(frozen=True, slots=True)
class SessionDocumentLinks:
    """Document PDF URLs discovered inside a session detail page."""

    sessao_id: str
    atas: list[str]
    pronunciamentos: list[str]
    anais: list[str]


@dataclass(slots=True)
class SessoesIngestSummary:
    """Counters summarizing an ingestion run for plenary sessions."""

    source: str
    pages_scanned: int = 0
    sessions_discovered: int = 0
    downloaded: int = 0
    anais_downloaded: int = 0
    assiduidade_downloaded: int = 0
    unchanged: int = 0
    from_cache: int = 0
    missing_ata: int = 0
    missing_anais: int = 0
    errors: int = 0


@dataclass(slots=True)
class SessoesExtractSummary:
    """Counters summarizing an extraction run for plenary session minutes and transcripts."""

    source: str
    extracted: int = 0
    sessao_rows: int = 0
    presenca_rows: int = 0
    fala_rows: int = 0
    assiduidade_rows: int = 0
    errors: int = 0


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())


def _parse_br_date(text: str) -> date | None:
    match = _DATE_BR_RE.search(text)
    if not match:
        return None
    day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
    return date(year, month, day)


def _classify_listing_dds(
    dd_texts: list[str],
) -> tuple[str | None, str | None, str | None, date | None]:
    titulo_sessao: str | None = None
    sessao_legislativa_texto: str | None = None
    legislatura_texto: str | None = None
    parsed_date: date | None = None

    for raw_text in dd_texts:
        text = _collapse_ws(raw_text)
        if not text:
            continue
        lower = text.lower()
        found_date = _parse_br_date(text)
        if found_date is not None and parsed_date is None:
            parsed_date = found_date
        elif "legislatura" in lower and legislatura_texto is None:
            legislatura_texto = text
        elif "sessão legislativa" in lower and sessao_legislativa_texto is None:
            sessao_legislativa_texto = text
        elif titulo_sessao is None:
            titulo_sessao = text

    return titulo_sessao, sessao_legislativa_texto, legislatura_texto, parsed_date


def parse_listing_page(
    raw: bytes,
    *,
    base_url: str = BASE_URL,
) -> tuple[list[SessionListingItem], str | None]:
    """Parse one ``/sessoes_plenarias`` HTML page into session items and the next-page URL."""
    tree = LexborHTMLParser(raw.decode("utf-8", errors="replace"))
    items: list[SessionListingItem] = []

    for article in tree.css("div.lista > section.ui.relaxed.divided.items > article.item"):
        anchor = article.css_first("div.extra > a.ui.button")
        if anchor is None:
            continue
        href = anchor.attributes.get("href")
        if not href:
            continue
        id_match = _SESSAO_HREF_ID_RE.search(href)
        if not id_match:
            continue

        sessao_id = id_match.group(1)
        detail_url = urljoin(base_url, href.strip())
        dd_texts = [dd.text() for dd in article.css("div.description > dl > dd")]
        titulo, sl_texto, leg_texto, session_date = _classify_listing_dds(dd_texts)

        items.append(
            SessionListingItem(
                sessao_id=sessao_id,
                detail_url=detail_url,
                titulo_sessao=titulo,
                sessao_legislativa_texto=sl_texto,
                legislatura_texto=leg_texto,
                data=session_date,
            )
        )

    next_url: str | None = None
    next_link = tree.css_first("div.ui.pagination a.next_page")
    if next_link is not None:
        classes = (next_link.attributes.get("class") or "").split()
        next_href = (next_link.attributes.get("href") or "").strip()
        if "disabled" not in classes and next_href and next_href != "#":
            next_url = urljoin(base_url, next_href)

    return items, next_url


def parse_detail_documents(
    raw: bytes,
    *,
    sessao_id: str,
    base_url: str = BASE_URL,
) -> SessionDocumentLinks:
    """Extract document PDF URLs from ``aba-docs`` on ``/sessoes_plenarias/{id}``."""
    tree = LexborHTMLParser(raw.decode("utf-8", errors="replace"))
    docs_tab = tree.css_first('div[data-tab="aba-docs"]')

    buckets: dict[str, list[str]] = {
        "atas": [],
        "pronunciamentos": [],
        "anais": [],
    }
    seen: dict[str, set[str]] = {key: set() for key in buckets}

    if docs_tab is not None:
        current_bucket: str | None = None
        for node in docs_tab.iter():
            if node.tag == "h2":
                heading = _collapse_ws(node.text()).lower()
                if heading.startswith("atas"):
                    current_bucket = "atas"
                elif "pronunciamento" in heading:
                    current_bucket = "pronunciamentos"
                elif heading.startswith("anais"):
                    current_bucket = "anais"
                else:
                    current_bucket = None
            elif current_bucket is not None:
                links = [node] if node.tag == "a" else node.css('a[href*="/draco/"]')
                for link in links:
                    href = (link.attributes.get("href") or "").strip()
                    if "/draco/" in href:
                        resolved = urljoin(base_url, href)
                        if resolved not in seen[current_bucket]:
                            seen[current_bucket].add(resolved)
                            buckets[current_bucket].append(resolved)

    return SessionDocumentLinks(
        sessao_id=sessao_id,
        atas=buckets["atas"],
        pronunciamentos=buckets["pronunciamentos"],
        anais=buckets["anais"],
    )


def _safe_extract_sessao_id(url: str) -> str | None:
    try:
        return extract_sessao_id(url)
    except ValueError:
        return None


def _download_session_pdfs(
    urls: list[str],
    *,
    manifest_source: str,
    known_urls: set[str],
    known_sessao_ids: set[str],
    sessao_id: str,
    session_year: int | None,
    full: bool,
    http_client: HttpClient,
    storage: Storage,
    manifest: Manifest,
    summary: SessoesIngestSummary,
) -> tuple[int, int]:
    """Download unseen session PDFs for ``manifest_source``, returning (downloaded, unchanged)."""
    downloaded = 0
    unchanged = 0
    for pdf_url in urls:
        if not full and (
            pdf_url in known_urls or manifest.has_successful_url(manifest_source, pdf_url)
        ):
            unchanged += 1
            continue

        try:
            pdf_resp = http_client.get(pdf_url)
        except (httpx.HTTPError, RobotsDisallowedError) as exc:
            logger.error(
                "ingest_pdf_failed",
                source=SOURCE_NAME,
                manifest_source=manifest_source,
                sessao_id=sessao_id,
                url=pdf_url,
                error=str(exc),
            )
            summary.errors += 1
            continue

        if is_from_cache(pdf_resp):
            summary.from_cache += 1

        raw_bytes = pdf_resp.content
        sha256 = compute_sha256(raw_bytes)
        content_type = pdf_resp.headers.get("content-type") or "application/pdf"
        content_hash = compute_content_hash(raw_bytes, content_type)
        now = datetime.now(UTC)
        year = session_year if session_year is not None else now.year
        storage_key = raw_storage_key(SOURCE_NAME, year, sha256, "pdf")

        storage.put_bytes(storage_key, raw_bytes)
        is_new = manifest.record_download(
            source=manifest_source,
            url=pdf_url,
            sha256=sha256,
            content_hash=content_hash,
            storage_key=storage_key,
            content_type=content_type,
            size_bytes=len(raw_bytes),
            http_status=pdf_resp.status_code,
            downloaded_at=now,
        )
        known_urls.add(pdf_url)
        known_sessao_ids.add(sessao_id)
        if is_new:
            downloaded += 1
        else:
            unchanged += 1
    return downloaded, unchanged


def _is_assiduidade_candidate(item: SessionListingItem) -> bool:
    if item.data is None or item.data < ASSIDUIDADE_START_DATE:
        return False
    titulo = (item.titulo_sessao or "").lower()
    return "solene" not in titulo and "especial" not in titulo


def _download_assiduidade(
    item: SessionListingItem,
    *,
    effective_today: date,
    known_assiduidade_urls: set[str],
    full: bool,
    http_client: HttpClient,
    storage: Storage,
    manifest: Manifest,
    summary: SessoesIngestSummary,
) -> bool:
    """Download the portal attendance HTML for a 2026+ plenary session if new or recent."""
    if not _is_assiduidade_candidate(item):
        return False
    assert item.data is not None
    assid_url = ASSIDUIDADE_URL_TEMPLATE.format(sessao_id=item.sessao_id)
    is_recent = (effective_today - item.data).days <= ASSIDUIDADE_RECHECK_DAYS
    if not full and assid_url in known_assiduidade_urls and not is_recent:
        return False

    try:
        assid_resp = http_client.get(assid_url)
    except (httpx.HTTPError, RobotsDisallowedError) as exc:
        logger.error(
            "ingest_assiduidade_failed",
            source=SOURCE_NAME,
            manifest_source=MANIFEST_SOURCE_ASSIDUIDADE,
            sessao_id=item.sessao_id,
            url=assid_url,
            error=str(exc),
        )
        summary.errors += 1
        return False

    if is_from_cache(assid_resp):
        summary.from_cache += 1

    raw_bytes = assid_resp.content
    sha256 = compute_sha256(raw_bytes)
    content_type = assid_resp.headers.get("content-type") or "text/html"
    content_hash = compute_content_hash(raw_bytes, content_type)
    now = datetime.now(UTC)
    storage_key = raw_storage_key(SOURCE_NAME, item.data.year, sha256, "html")

    latest = manifest.get_latest(MANIFEST_SOURCE_ASSIDUIDADE, assid_url)
    if latest is None or (latest.sha256 != sha256 and latest.content_hash != content_hash):
        storage.put_bytes(storage_key, raw_bytes)

    is_new = manifest.record_download(
        source=MANIFEST_SOURCE_ASSIDUIDADE,
        url=assid_url,
        sha256=sha256,
        content_hash=content_hash,
        storage_key=storage_key,
        content_type=content_type,
        size_bytes=len(raw_bytes),
        http_status=assid_resp.status_code,
        downloaded_at=now,
    )
    known_assiduidade_urls.add(assid_url)
    if is_new:
        summary.downloaded += 1
        summary.assiduidade_downloaded += 1
        return True
    summary.unchanged += 1
    return False


def ingest_sessoes(
    http_client: HttpClient,
    storage: Storage,
    manifest: Manifest,
    *,
    since: date | None = None,
    full: bool = False,
    legislatura: str = CURRENT_LEGISLATURA,
    max_pages: int | None = None,
    today: date | None = None,
) -> SessoesIngestSummary:
    """Collect plenary session listings, PDFs (atas/anais), and 2026+ attendance HTML."""
    summary = SessoesIngestSummary(source=SOURCE_NAME)
    effective_today = today or datetime.now(BRASILIA_TZ).date()
    known_ata_urls = manifest.list_successful_urls(MANIFEST_SOURCE_ATA)
    known_ata_sessao_ids = {
        sid for url in known_ata_urls if (sid := _safe_extract_sessao_id(url)) is not None
    }
    known_anais_urls = manifest.list_successful_urls(MANIFEST_SOURCE_ANAIS)
    known_anais_sessao_ids = {
        sid for url in known_anais_urls if (sid := _safe_extract_sessao_id(url)) is not None
    }
    known_assiduidade_urls = manifest.list_successful_urls(MANIFEST_SOURCE_ASSIDUIDADE)

    pager = ListingPager(LISTING_URL)
    for page_url in pager:
        if max_pages is not None and summary.pages_scanned >= max_pages:
            break

        try:
            listing_resp = http_client.get(page_url)
        except (httpx.HTTPError, RobotsDisallowedError) as exc:
            logger.error("ingest_listing_failed", source=SOURCE_NAME, url=page_url, error=str(exc))
            summary.errors += 1
            pager.failed()
            continue

        if is_from_cache(listing_resp):
            summary.from_cache += 1

        summary.pages_scanned += 1
        items, next_page_url = parse_listing_page(listing_resp.content, base_url=BASE_URL)
        should_stop = not items
        for item in items:
            if since is not None:
                if item.data is not None and item.data < since:
                    should_stop = True
                    continue
            elif not full and (
                (
                    item.legislatura_texto is not None
                    and item.legislatura_texto.lower() != legislatura.lower()
                )
                or (item.data is not None and item.data < SESSOES_DESDE)
            ):
                should_stop = True
                continue

            summary.sessions_discovered += 1

            _download_assiduidade(
                item,
                effective_today=effective_today,
                known_assiduidade_urls=known_assiduidade_urls,
                full=full,
                http_client=http_client,
                storage=storage,
                manifest=manifest,
                summary=summary,
            )

            if (
                not full
                and item.sessao_id in known_ata_sessao_ids
                and item.sessao_id in known_anais_sessao_ids
            ):
                summary.unchanged += 1
                continue

            try:
                detail_resp = http_client.get(item.detail_url)
            except (httpx.HTTPError, RobotsDisallowedError) as exc:
                logger.error(
                    "ingest_detail_failed",
                    source=SOURCE_NAME,
                    sessao_id=item.sessao_id,
                    url=item.detail_url,
                    error=str(exc),
                )
                summary.errors += 1
                continue

            if is_from_cache(detail_resp):
                summary.from_cache += 1

            docs = parse_detail_documents(
                detail_resp.content,
                sessao_id=item.sessao_id,
                base_url=BASE_URL,
            )
            session_year = item.data.year if item.data is not None else None

            if not docs.atas:
                summary.missing_ata += 1
            else:
                dl_ata, unch_ata = _download_session_pdfs(
                    docs.atas,
                    manifest_source=MANIFEST_SOURCE_ATA,
                    known_urls=known_ata_urls,
                    known_sessao_ids=known_ata_sessao_ids,
                    sessao_id=item.sessao_id,
                    session_year=session_year,
                    full=full,
                    http_client=http_client,
                    storage=storage,
                    manifest=manifest,
                    summary=summary,
                )
                summary.downloaded += dl_ata
                summary.unchanged += unch_ata

            if not docs.anais:
                summary.missing_anais += 1
            else:
                dl_anais, unch_anais = _download_session_pdfs(
                    docs.anais,
                    manifest_source=MANIFEST_SOURCE_ANAIS,
                    known_urls=known_anais_urls,
                    known_sessao_ids=known_anais_sessao_ids,
                    sessao_id=item.sessao_id,
                    session_year=session_year,
                    full=full,
                    http_client=http_client,
                    storage=storage,
                    manifest=manifest,
                    summary=summary,
                )
                summary.downloaded += dl_anais
                summary.anais_downloaded += dl_anais
                summary.unchanged += unch_anais

        pager.read(None if should_stop else next_page_url)

    if pager.unread:
        logger.error("ingest_listing_incomplete", source=SOURCE_NAME, unread_pages=pager.unread)

    logger.info(
        "ingest_completed",
        source=summary.source,
        pages_scanned=summary.pages_scanned,
        sessions_discovered=summary.sessions_discovered,
        downloaded=summary.downloaded,
        anais_downloaded=summary.anais_downloaded,
        assiduidade_downloaded=summary.assiduidade_downloaded,
        unchanged=summary.unchanged,
        from_cache=summary.from_cache,
        missing_ata=summary.missing_ata,
        missing_anais=summary.missing_anais,
        errors=summary.errors,
    )
    return summary


def _write_entity_parquet(
    records: list[dict[str, Any]],
    *,
    schema: pa.Schema,
    entity: str,
    sha256: str,
    storage: Storage | None,
    output_dir: Path | None,
) -> None:
    table = pa.Table.from_pylist(records, schema=schema)
    filename = f"part-{sha256[:12]}.parquet"
    if output_dir is not None:
        entity_dir = output_dir / entity
        entity_dir.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, entity_dir / filename)
        return

    assert storage is not None
    sink = pa.BufferOutputStream()
    pq.write_table(table, sink)
    key = f"extracted/{SOURCE_NAME}/{entity}/{filename}"
    storage.put_bytes(key, sink.getvalue().to_pybytes())


def _enrich_ata_records(
    raw: bytes,
    *,
    sha256: str,
    source_url: str,
    extracted_at: datetime,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    parsed = parse_ata(raw, source_url=source_url)
    lineage = {
        "_raw_sha256": sha256,
        "_source_url": source_url,
        "_parser_version": PARSER_VERSION,
        "_extracted_at": extracted_at,
    }
    sessao_row = {
        **parsed.sessao,
        "data": date.fromisoformat(str(parsed.sessao["data"])),
        **lineage,
    }
    presenca_rows = [{**row, **lineage} for row in parsed.presencas]
    return sessao_row, presenca_rows


def _enrich_anais_records(
    raw: bytes,
    *,
    sha256: str,
    source_url: str,
    extracted_at: datetime,
) -> list[dict[str, Any]]:
    parsed = parse_anais(raw, source_url=source_url)
    lineage = {
        "_raw_sha256": sha256,
        "_source_url": source_url,
        "_parser_version": ANAIS_PARSER_VERSION,
        "_extracted_at": extracted_at,
    }
    return [
        {
            **row,
            "data": date.fromisoformat(str(row["data"])),
            **lineage,
        }
        for row in parsed
    ]


def _enrich_assiduidade_records(
    raw: bytes,
    *,
    sha256: str,
    source_url: str,
    extracted_at: datetime,
) -> list[dict[str, Any]]:
    parsed = parse_assiduidade(raw, source_url=source_url)
    lineage = {
        "_raw_sha256": sha256,
        "_source_url": source_url,
        "_parser_version": ASSIDUIDADE_PARSER_VERSION,
        "_extracted_at": extracted_at,
    }
    return [{**row, **lineage} for row in parsed]


def extract_sessoes(
    storage: Storage,
    manifest: Manifest,
    *,
    reprocess: bool = False,
    input_dir: Path | None = None,
    output_dir: Path | None = None,
) -> SessoesExtractSummary:
    """Extract plenary session headers, attendance, and speech records into Parquet."""
    summary = SessoesExtractSummary(source=SOURCE_NAME)
    now = datetime.now(UTC)

    if input_dir is not None:
        ata_paths = sorted(input_dir.glob("ata_*.pdf"))
        anais_paths = sorted(input_dir.glob("anais_*.pdf"))
        assiduidade_paths = sorted(input_dir.glob("assiduidade_*.html"))
        if not ata_paths and not anais_paths and not assiduidade_paths:
            ata_paths = sorted(input_dir.glob("*.pdf"))

        for pdf_path in ata_paths:
            raw = pdf_path.read_bytes()
            sha256 = compute_sha256(raw)
            source_url = pdf_path.resolve().as_uri()
            try:
                sessao_row, presenca_rows = _enrich_ata_records(
                    raw,
                    sha256=sha256,
                    source_url=source_url,
                    extracted_at=now,
                )
                _write_entity_parquet(
                    [sessao_row],
                    schema=SESSAO_SCHEMA,
                    entity=ENTITY_SESSAO,
                    sha256=sha256,
                    storage=storage,
                    output_dir=output_dir,
                )
                if presenca_rows:
                    _write_entity_parquet(
                        presenca_rows,
                        schema=PRESENCA_BRUTA_SCHEMA,
                        entity=ENTITY_PRESENCA,
                        sha256=sha256,
                        storage=storage,
                        output_dir=output_dir,
                    )
                summary.extracted += 1
                summary.sessao_rows += 1
                summary.presenca_rows += len(presenca_rows)
            except Exception as exc:
                logger.error(
                    "extract_failed",
                    source=SOURCE_NAME,
                    path=str(pdf_path),
                    error=str(exc),
                )
                summary.errors += 1

        for pdf_path in anais_paths:
            raw = pdf_path.read_bytes()
            sha256 = compute_sha256(raw)
            source_url = pdf_path.resolve().as_uri()
            try:
                fala_rows = _enrich_anais_records(
                    raw,
                    sha256=sha256,
                    source_url=source_url,
                    extracted_at=now,
                )
                if fala_rows:
                    _write_entity_parquet(
                        fala_rows,
                        schema=FALA_PARTIDO_SCHEMA,
                        entity=ENTITY_FALA,
                        sha256=sha256,
                        storage=storage,
                        output_dir=output_dir,
                    )
                summary.extracted += 1
                summary.fala_rows += len(fala_rows)
            except Exception as exc:
                logger.error(
                    "extract_failed",
                    source=SOURCE_NAME,
                    path=str(pdf_path),
                    error=str(exc),
                )
                summary.errors += 1

        for html_path in assiduidade_paths:
            raw = html_path.read_bytes()
            sha256 = compute_sha256(raw)
            source_url = html_path.resolve().as_uri()
            try:
                assid_rows = _enrich_assiduidade_records(
                    raw,
                    sha256=sha256,
                    source_url=source_url,
                    extracted_at=now,
                )
                if assid_rows:
                    _write_entity_parquet(
                        assid_rows,
                        schema=ASSIDUIDADE_PORTAL_SCHEMA,
                        entity=ENTITY_ASSIDUIDADE,
                        sha256=sha256,
                        storage=storage,
                        output_dir=output_dir,
                    )
                summary.extracted += 1
                summary.assiduidade_rows += len(assid_rows)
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
            sessao_rows=summary.sessao_rows,
            presenca_rows=summary.presenca_rows,
            fala_rows=summary.fala_rows,
            assiduidade_rows=summary.assiduidade_rows,
            errors=summary.errors,
        )
        return summary

    pending_ata = manifest.list_pending_extraction(
        MANIFEST_SOURCE_ATA,
        PARSER_VERSION,
        reprocess=reprocess,
    )
    for entry in pending_ata:
        extracted_at = datetime.now(UTC)
        try:
            raw = storage.get_bytes(entry.storage_key)
            sessao_row, presenca_rows = _enrich_ata_records(
                raw,
                sha256=entry.sha256,
                source_url=entry.url,
                extracted_at=extracted_at,
            )
            _write_entity_parquet(
                [sessao_row],
                schema=SESSAO_SCHEMA,
                entity=ENTITY_SESSAO,
                sha256=entry.sha256,
                storage=storage,
                output_dir=output_dir,
            )
            if presenca_rows:
                _write_entity_parquet(
                    presenca_rows,
                    schema=PRESENCA_BRUTA_SCHEMA,
                    entity=ENTITY_PRESENCA,
                    sha256=entry.sha256,
                    storage=storage,
                    output_dir=output_dir,
                )
            manifest.mark_extracted(
                source=MANIFEST_SOURCE_ATA,
                url=entry.url,
                sha256=entry.sha256,
                parser_version=PARSER_VERSION,
                extracted_at=extracted_at,
            )
            summary.extracted += 1
            summary.sessao_rows += 1
            summary.presenca_rows += len(presenca_rows)
        except Exception as exc:
            logger.error(
                "extract_failed",
                source=SOURCE_NAME,
                manifest_source=MANIFEST_SOURCE_ATA,
                url=entry.url,
                sha256=entry.sha256,
                error=str(exc),
            )
            manifest.mark_extract_error(
                source=MANIFEST_SOURCE_ATA,
                url=entry.url,
                sha256=entry.sha256,
                error=str(exc),
                extracted_at=extracted_at,
            )
            summary.errors += 1

    pending_anais = manifest.list_pending_extraction(
        MANIFEST_SOURCE_ANAIS,
        ANAIS_PARSER_VERSION,
        reprocess=reprocess,
    )
    for entry in pending_anais:
        extracted_at = datetime.now(UTC)
        try:
            raw = storage.get_bytes(entry.storage_key)
            fala_rows = _enrich_anais_records(
                raw,
                sha256=entry.sha256,
                source_url=entry.url,
                extracted_at=extracted_at,
            )
            if fala_rows:
                _write_entity_parquet(
                    fala_rows,
                    schema=FALA_PARTIDO_SCHEMA,
                    entity=ENTITY_FALA,
                    sha256=entry.sha256,
                    storage=storage,
                    output_dir=output_dir,
                )
            manifest.mark_extracted(
                source=MANIFEST_SOURCE_ANAIS,
                url=entry.url,
                sha256=entry.sha256,
                parser_version=ANAIS_PARSER_VERSION,
                extracted_at=extracted_at,
            )
            summary.extracted += 1
            summary.fala_rows += len(fala_rows)
        except Exception as exc:
            logger.error(
                "extract_failed",
                source=SOURCE_NAME,
                manifest_source=MANIFEST_SOURCE_ANAIS,
                url=entry.url,
                sha256=entry.sha256,
                error=str(exc),
            )
            manifest.mark_extract_error(
                source=MANIFEST_SOURCE_ANAIS,
                url=entry.url,
                sha256=entry.sha256,
                error=str(exc),
                extracted_at=extracted_at,
            )
            summary.errors += 1

    pending_assiduidade = manifest.list_pending_extraction(
        MANIFEST_SOURCE_ASSIDUIDADE,
        ASSIDUIDADE_PARSER_VERSION,
        reprocess=reprocess,
    )
    for entry in pending_assiduidade:
        extracted_at = datetime.now(UTC)
        try:
            raw = storage.get_bytes(entry.storage_key)
            assid_rows = _enrich_assiduidade_records(
                raw,
                sha256=entry.sha256,
                source_url=entry.url,
                extracted_at=extracted_at,
            )
            if assid_rows:
                _write_entity_parquet(
                    assid_rows,
                    schema=ASSIDUIDADE_PORTAL_SCHEMA,
                    entity=ENTITY_ASSIDUIDADE,
                    sha256=entry.sha256,
                    storage=storage,
                    output_dir=output_dir,
                )
            manifest.mark_extracted(
                source=MANIFEST_SOURCE_ASSIDUIDADE,
                url=entry.url,
                sha256=entry.sha256,
                parser_version=ASSIDUIDADE_PARSER_VERSION,
                extracted_at=extracted_at,
            )
            summary.extracted += 1
            summary.assiduidade_rows += len(assid_rows)
        except Exception as exc:
            logger.error(
                "extract_failed",
                source=SOURCE_NAME,
                manifest_source=MANIFEST_SOURCE_ASSIDUIDADE,
                url=entry.url,
                sha256=entry.sha256,
                error=str(exc),
            )
            manifest.mark_extract_error(
                source=MANIFEST_SOURCE_ASSIDUIDADE,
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
        sessao_rows=summary.sessao_rows,
        presenca_rows=summary.presenca_rows,
        fala_rows=summary.fala_rows,
        assiduidade_rows=summary.assiduidade_rows,
        errors=summary.errors,
    )
    return summary
