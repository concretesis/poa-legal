"""Collector and extractor for CMPA legislative proposals (proposicoes)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urljoin

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
from selectolax.lexbor import LexborHTMLParser

from cmpa.http import HttpClient, RobotsDisallowedError, is_from_cache
from cmpa.listing import ListingPager
from cmpa.logging import get_logger
from cmpa.manifest import Manifest, compute_content_hash, compute_sha256
from cmpa.parsers.processo_html import (
    PARSER_VERSION,
    PROPOSICAO_SCHEMA,
    _expand_year,
    extract_processo_id,
    parse,
)
from cmpa.storage import Storage, raw_storage_key

SOURCE_NAME = "proposicoes"
ENTITY_PROPOSICAO = "proposicao"
BASE_URL = "https://www.camarapoa.rs.gov.br"
SEARCH_URL = f"{BASE_URL}/processos"
CURRENT_LEGISLATURA_START = date(2025, 1, 1)
DEFAULT_RECENT_DAYS = 14
XHR_HEADERS = {
    "Accept": "text/javascript, application/javascript, */*; q=0.01",
    "X-Requested-With": "XMLHttpRequest",
}

_UJS_REPLACE_RE = re.compile(r"\$\(['\"]\.view['\"]\)\.replaceWith\((['\"])(.*)\1\);", re.DOTALL)
_UJS_ESCAPE_RE = re.compile(r"\\(.)")
_PROCESSO_HREF_ID_RE = re.compile(r"/processos/(\d+)")
_HEADER_PROC_PROP_RE = re.compile(
    r"PROC\.?\s*(?:N[º°o\.]?)?\s*(?P<num_proc>\d+\s*/\s*\d{2,4})\s*-\s*"
    r"(?P<tipo>[A-Z]{2,6})\s+(?P<num>\d+)\s*/\s*(?P<ano>\d{2,4})",
    re.IGNORECASE,
)
_STATUS_TOTAL_RE = re.compile(r"de\s+(\d+)\s+no\s+total", re.IGNORECASE)
_DATE_BR_RE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ProcessListingItem:
    """Metadata row parsed from a paginated ``/processos`` search page."""

    processo_id: str
    detail_url: str
    numero_processo: str | None
    tipo: str | None
    numero: int | None
    ano: int | None
    ultima_tramitacao: date | None
    situacao: str | None
    autor_resumo: str | None


@dataclass(slots=True)
class ProposicoesIngestSummary:
    """Counters summarizing an ingestion run for legislative proposals."""

    source: str
    mode: str
    pages_scanned: int = 0
    processes_discovered: int = 0
    downloaded: int = 0
    unchanged: int = 0
    skipped_outside_scope: int = 0
    from_cache: int = 0
    errors: int = 0


@dataclass(slots=True)
class ProposicoesExtractSummary:
    """Counters summarizing an extraction run for legislative proposals."""

    source: str
    extracted: int = 0
    rows: int = 0
    errors: int = 0


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())


def unescape_ujs_response(raw: bytes) -> str:
    """Extract and unescape HTML from a Rails UJS ``$('.view').replaceWith(...)`` payload."""
    text = raw.decode("utf-8", errors="replace")
    match = _UJS_REPLACE_RE.search(text)
    if not match:
        return text

    body = match.group(2)
    escape_map = {
        "/": "/",
        '"': '"',
        "'": "'",
        "\\": "\\",
        "n": "\n",
        "r": "\r",
        "t": "\t",
    }
    return _UJS_ESCAPE_RE.sub(lambda m: escape_map.get(m.group(1), m.group(1)), body)


def _parse_listing_date(time_node_datetime: str | None, fallback_text: str) -> date | None:
    if time_node_datetime:
        prefix = time_node_datetime.strip()[:10]
        try:
            return date.fromisoformat(prefix)
        except ValueError:
            pass
    match = _DATE_BR_RE.search(fallback_text)
    if match:
        return date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
    return None


def parse_search_page(
    raw: bytes,
    *,
    base_url: str = BASE_URL,
) -> tuple[list[ProcessListingItem], str | None, int | None]:
    """Parse one ``/processos`` Rails UJS (or HTML) search page into items, next URL, and total."""
    html = unescape_ujs_response(raw)
    tree = LexborHTMLParser(html)

    total_results: int | None = None
    status_node = tree.css_first("div.lista p#status-pagina") or tree.css_first("p#status-pagina")
    if status_node is not None:
        total_match = _STATUS_TOTAL_RE.search(_collapse_ws(status_node.text()))
        if total_match:
            total_results = int(total_match.group(1))

    items: list[ProcessListingItem] = []
    # Strict selector excludes the sidebar "10 Projetos Mais Acessados"
    for article in tree.css("div.lista > section.ui.relaxed.items > article.item"):
        anchor = article.css_first("h2.header > a")
        if anchor is None:
            continue
        href = (anchor.attributes.get("href") or "").strip()
        id_match = _PROCESSO_HREF_ID_RE.search(href)
        if not id_match:
            continue

        processo_id = id_match.group(1)
        detail_url = urljoin(base_url, href)
        header_text = _collapse_ws(anchor.text())

        numero_processo: str | None = None
        tipo: str | None = None
        numero: int | None = None
        ano: int | None = None
        header_match = _HEADER_PROC_PROP_RE.search(header_text)
        if header_match:
            numero_processo = re.sub(r"\s+", "", header_match.group("num_proc"))
            tipo = header_match.group("tipo").upper()
            numero = int(header_match.group("num"))
            ano = _expand_year(header_match.group("ano"))

        autor_resumo: str | None = None
        situacao: str | None = None
        for meta_item in article.css("div.meta div.ui.horizontal.relaxed.list > span.item"):
            label_node = meta_item.css_first("span.header")
            label = _collapse_ws(label_node.text()).lower() if label_node is not None else ""
            if label_node is not None:
                label_node.decompose()
            value = _collapse_ws(meta_item.text())
            if not value:
                continue
            if label.startswith("autor"):
                autor_resumo = value
            elif label.startswith("situa"):
                situacao = value

        time_node = article.css_first("div.meta > time")
        ultima_tramitacao = (
            _parse_listing_date(
                time_node.attributes.get("datetime"),
                _collapse_ws(time_node.text()),
            )
            if time_node is not None
            else None
        )

        items.append(
            ProcessListingItem(
                processo_id=processo_id,
                detail_url=detail_url,
                numero_processo=numero_processo,
                tipo=tipo,
                numero=numero,
                ano=ano,
                ultima_tramitacao=ultima_tramitacao,
                situacao=situacao,
                autor_resumo=autor_resumo,
            )
        )

    next_url: str | None = None
    next_link = tree.css_first("div.lista div.ui.pagination a.next_page") or tree.css_first(
        "div.ui.pagination a.next_page"
    )
    if next_link is not None:
        classes = (next_link.attributes.get("class") or "").split()
        next_href = (next_link.attributes.get("href") or "").strip()
        if "disabled" not in classes and next_href and next_href != "#":
            next_url = urljoin(base_url, next_href)

    return items, next_url, total_results


def _build_search_url(year: int) -> str:
    return f"{SEARCH_URL}?{urlencode({'ultima_tramitacao': str(year)})}"


def _resolve_storage_year(item: ProcessListingItem, raw_bytes: bytes, fallback_year: int) -> int:
    if item.ano is not None:
        return item.ano
    try:
        parsed = parse(raw_bytes, source_url=item.detail_url)
        if parsed and parsed[0].get("ano") is not None:
            return int(parsed[0]["ano"])
    except Exception:
        pass
    return fallback_year


def ingest_proposicoes(
    http_client: HttpClient,
    storage: Storage,
    manifest: Manifest,
    *,
    since: date | None = None,
    full: bool = False,
    recent_days: int = DEFAULT_RECENT_DAYS,
    today: date | None = None,
    max_pages: int | None = None,
) -> ProposicoesIngestSummary:
    """Collect CMPA proposals: historical legislature once, then daily recent updates."""
    ref_today = today or date.today()
    has_history = manifest.count_by_source(SOURCE_NAME) > 0
    is_historical = full or since is not None or not has_history
    mode = "historico" if is_historical else "recentes"

    summary = ProposicoesIngestSummary(source=SOURCE_NAME, mode=mode)

    if is_historical:
        start_date = since or CURRENT_LEGISLATURA_START
        min_year = start_date.year
        years_to_scan = list(range(ref_today.year, min_year - 1, -1))
        cutoff_date: date | None = None
    else:
        cutoff_date = ref_today - timedelta(days=recent_days)
        min_year = CURRENT_LEGISLATURA_START.year
        years_to_scan = [ref_today.year]
        if cutoff_date.year < ref_today.year and (ref_today.year - 1) >= min_year:
            years_to_scan.append(ref_today.year - 1)

    seen_processo_ids: set[str] = set()
    processed_count = 0

    for scan_year in years_to_scan:
        pager = ListingPager(_build_search_url(scan_year))
        for page_url in pager:
            if max_pages is not None and summary.pages_scanned >= max_pages:
                break

            try:
                listing_resp = http_client.get(page_url, headers=XHR_HEADERS)
            except (httpx.HTTPError, RobotsDisallowedError) as exc:
                logger.error(
                    "ingest_listing_failed",
                    source=SOURCE_NAME,
                    url=page_url,
                    error=str(exc),
                )
                summary.errors += 1
                pager.failed()
                continue

            if is_from_cache(listing_resp):
                summary.from_cache += 1

            summary.pages_scanned += 1
            items, next_page_url, _ = parse_search_page(listing_resp.content, base_url=BASE_URL)
            for item in items:
                if item.ano is not None and item.ano < min_year:
                    summary.skipped_outside_scope += 1
                    continue
                if item.processo_id in seen_processo_ids:
                    continue
                seen_processo_ids.add(item.processo_id)
                summary.processes_discovered += 1

                latest = manifest.get_latest(SOURCE_NAME, item.detail_url)
                if latest is not None and not full:
                    if (
                        cutoff_date is not None
                        and item.ultima_tramitacao is not None
                        and item.ultima_tramitacao < cutoff_date
                    ):
                        summary.unchanged += 1
                        continue
                    if (
                        item.ultima_tramitacao is None
                        or item.ultima_tramitacao < latest.downloaded_at.date()
                    ):
                        summary.unchanged += 1
                        continue

                try:
                    detail_resp = http_client.get(item.detail_url)
                except (httpx.HTTPError, RobotsDisallowedError) as exc:
                    logger.error(
                        "ingest_detail_failed",
                        source=SOURCE_NAME,
                        processo_id=item.processo_id,
                        url=item.detail_url,
                        error=str(exc),
                    )
                    summary.errors += 1
                    continue

                if is_from_cache(detail_resp):
                    summary.from_cache += 1

                raw_bytes = detail_resp.content
                sha256 = compute_sha256(raw_bytes)
                content_type = detail_resp.headers.get("content-type") or "text/html; charset=utf-8"
                content_hash = compute_content_hash(raw_bytes, content_type)
                now = datetime.now(UTC)

                if latest is not None and (
                    latest.sha256 == sha256 or latest.content_hash == content_hash
                ):
                    manifest.record_check(
                        SOURCE_NAME, item.detail_url, latest.sha256, checked_at=now
                    )
                    summary.unchanged += 1
                else:
                    storage_year = _resolve_storage_year(item, raw_bytes, scan_year)
                    storage_key = raw_storage_key(SOURCE_NAME, storage_year, sha256, "html")
                    storage.put_bytes(storage_key, raw_bytes)
                    is_new = manifest.record_download(
                        source=SOURCE_NAME,
                        url=item.detail_url,
                        sha256=sha256,
                        content_hash=content_hash,
                        storage_key=storage_key,
                        content_type=content_type,
                        size_bytes=len(raw_bytes),
                        http_status=detail_resp.status_code,
                        downloaded_at=now,
                    )
                    if is_new:
                        summary.downloaded += 1
                    else:
                        summary.unchanged += 1

                processed_count += 1
                if processed_count % 50 == 0:
                    logger.info(
                        "ingest_proposicoes_progress",
                        mode=mode,
                        scan_year=scan_year,
                        pages_scanned=summary.pages_scanned,
                        processes_discovered=summary.processes_discovered,
                        downloaded=summary.downloaded,
                        unchanged=summary.unchanged,
                        errors=summary.errors,
                    )

            pager.read(next_page_url if items else None)

        if pager.unread:
            logger.error("ingest_listing_incomplete", source=SOURCE_NAME, unread_pages=pager.unread)

        if max_pages is not None and summary.pages_scanned >= max_pages:
            break

    logger.info(
        "ingest_completed",
        source=summary.source,
        mode=summary.mode,
        pages_scanned=summary.pages_scanned,
        processes_discovered=summary.processes_discovered,
        downloaded=summary.downloaded,
        unchanged=summary.unchanged,
        skipped_outside_scope=summary.skipped_outside_scope,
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
    table = pa.Table.from_pylist(records, schema=PROPOSICAO_SCHEMA)
    filename = f"part-{sha256[:12]}.parquet"
    if output_dir is not None:
        entity_dir = output_dir / ENTITY_PROPOSICAO
        entity_dir.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, entity_dir / filename)
        return

    assert storage is not None
    sink = pa.BufferOutputStream()
    pq.write_table(table, sink)
    key = f"extracted/{SOURCE_NAME}/{ENTITY_PROPOSICAO}/{filename}"
    storage.put_bytes(key, sink.getvalue().to_pybytes())


def _enrich_records(
    raw: bytes,
    *,
    sha256: str,
    source_url: str,
    extracted_at: datetime,
) -> list[dict[str, Any]]:
    records = parse(raw, source_url=source_url)
    enriched: list[dict[str, Any]] = []
    for row in records:
        data_ultima = row["data_ultima_tramitacao"]
        enriched.append(
            {
                **row,
                "data_protocolo": date.fromisoformat(str(row["data_protocolo"])),
                "data_ultima_tramitacao": (
                    date.fromisoformat(str(data_ultima)) if data_ultima is not None else None
                ),
                "_raw_sha256": sha256,
                "_source_url": source_url,
                "_parser_version": PARSER_VERSION,
                "_extracted_at": extracted_at,
            }
        )
    return enriched


def extract_proposicoes(
    storage: Storage,
    manifest: Manifest,
    *,
    reprocess: bool = False,
    input_dir: Path | None = None,
    output_dir: Path | None = None,
) -> ProposicoesExtractSummary:
    """Extract legislative proposals from raw HTML files into Parquet."""
    summary = ProposicoesExtractSummary(source=SOURCE_NAME)
    now = datetime.now(UTC)

    if input_dir is not None:
        for html_path in sorted(input_dir.glob("*.html")):
            raw = html_path.read_bytes()
            sha256 = compute_sha256(raw)
            fallback_url = html_path.resolve().as_uri()
            try:
                pid = extract_processo_id(fallback_url, raw=raw)
                source_url = f"{BASE_URL}/processos/{pid}"
            except ValueError:
                source_url = fallback_url

            try:
                enriched = _enrich_records(
                    raw,
                    sha256=sha256,
                    source_url=source_url,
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
            enriched = _enrich_records(
                raw,
                sha256=entry.sha256,
                source_url=entry.url,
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
