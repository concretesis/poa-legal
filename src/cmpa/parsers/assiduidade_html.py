"""Parser for CMPA plenary attendance HTML reports from votacoes.camarapoa.rs.gov.br."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any
from urllib.parse import parse_qs, urlparse

import pyarrow as pa
from selectolax.lexbor import LexborHTMLParser

PARSER_VERSION = "1.1.0"

ASSIDUIDADE_PORTAL_SCHEMA = pa.schema(
    [
        pa.field("sessao_id", pa.string(), nullable=False),
        pa.field("numero", pa.int32(), nullable=True),
        pa.field("tipo", pa.string(), nullable=False),
        pa.field("data", pa.date32(), nullable=False),
        pa.field("ordem", pa.int32(), nullable=False),
        pa.field("nome_encontrado", pa.string(), nullable=False),
        pa.field("partido_sigla", pa.string(), nullable=True),
        pa.field("situacao", pa.string(), nullable=False),
        pa.field("presente", pa.bool_(), nullable=False),
        pa.field("_raw_sha256", pa.string(), nullable=False),
        pa.field("_source_url", pa.string(), nullable=False),
        pa.field("_parser_version", pa.string(), nullable=False),
        pa.field("_extracted_at", pa.timestamp("us", tz="UTC"), nullable=False),
    ]
)

_SESSAO_FILENAME_RE = re.compile(r"assiduidade_(\d+)")
_HEADER_RE = re.compile(
    r"(?:(?P<numero>\d+)[ªº°]?\s+)?Sess[aã]o\s+(?:de\s+)?(?P<tipo>[^\s,]+)"
    r"\s*,\s*de\s+(?P<day>\d{2})/(?P<month>\d{2})/(?P<year>\d{4})",
    re.IGNORECASE,
)

_TIPO_MAP: dict[str, str] = {
    "ordinaria": "ordinaria",
    "extraordinaria": "extraordinaria",
    "solene": "solene",
    "especial": "especial",
    "instalacao": "instalacao",
}


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())


def _strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def extract_assiduidade_sessao_id(source_url: str) -> str:
    """Extract the plenary session ID from an attendance URL or fixture filename."""
    parsed = urlparse(source_url)
    query_ids = parse_qs(parsed.query).get("sessao_plenaria_id")
    if query_ids:
        candidate = query_ids[0].strip()
        if candidate.isdigit():
            return candidate
    filename_match = _SESSAO_FILENAME_RE.search(source_url)
    if filename_match:
        return filename_match.group(1)
    raise ValueError(f"Nao foi possivel extrair sessao_id de assiduidade: {source_url!r}")


def parse_assiduidade_header(text: str) -> tuple[int | None, str, date]:
    """Parse session number, normalized type, and date from ``div.ui.small.header``."""
    clean = _collapse_ws(text)
    match = _HEADER_RE.search(clean)
    if not match:
        raise ValueError(f"Cabecalho de assiduidade nao reconhecido: {clean!r}")

    raw_numero = match.group("numero")
    numero = int(raw_numero) if raw_numero is not None else None
    raw_tipo = _strip_accents(match.group("tipo")).lower()
    tipo = _TIPO_MAP.get(raw_tipo)
    if tipo is None:
        raise ValueError(f"Tipo de sessao desconhecido no cabecalho: {match.group('tipo')!r}")

    session_date = date(
        int(match.group("year")),
        int(match.group("month")),
        int(match.group("day")),
    )
    return numero, tipo, session_date


def parse_assiduidade(raw: bytes, *, source_url: str) -> list[dict[str, Any]]:
    """Parse a CMPA attendance HTML page into structured attendance rows."""
    html = raw.decode("utf-8", errors="replace")
    tree = LexborHTMLParser(html)

    header_node = tree.css_first("div.ui.small.header")
    if header_node is None:
        raise ValueError(f"Cabecalho div.ui.small.header ausente em {source_url!r}")

    sessao_id = extract_assiduidade_sessao_id(source_url)
    numero, tipo, session_date = parse_assiduidade_header(header_node.text())

    report_item = None
    for item in tree.css("div.ui.list > div.item"):
        title_node = item.css_first("div.titulo_votacao")
        if title_node is None:
            continue
        title_norm = _strip_accents(_collapse_ws(title_node.text())).lower()
        if title_norm.startswith("relatorio de comparecimento"):
            report_item = item
            break

    if report_item is None:
        return []

    records: list[dict[str, Any]] = []
    for idx, row in enumerate(report_item.css("table.votacao tbody tr"), start=1):
        cells = [_collapse_ws(td.text()) for td in row.css("td")]
        if len(cells) < 3:
            continue
        nome_encontrado, partido_sigla, situacao = cells[0], cells[1], cells[2]
        if not nome_encontrado or not situacao:
            continue
        presente = _strip_accents(situacao).lower() == "presente"
        records.append(
            {
                "sessao_id": sessao_id,
                "numero": numero,
                "tipo": tipo,
                "data": session_date,
                "ordem": idx,
                "nome_encontrado": nome_encontrado,
                "partido_sigla": partido_sigla or None,
                "situacao": situacao,
                "presente": presente,
            }
        )
    return records
