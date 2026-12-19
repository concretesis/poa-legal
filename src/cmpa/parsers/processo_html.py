"""Pure HTML parser for CMPA legislative proposals (``/processos/{id}``)."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any

import pyarrow as pa
from selectolax.lexbor import LexborHTMLParser, LexborNode

PARSER_VERSION = "1.0.0"

PROPOSICAO_SCHEMA = pa.schema(
    [
        pa.field("processo_id", pa.string(), nullable=False),
        pa.field("numero_processo", pa.string(), nullable=False),
        pa.field("tipo", pa.string(), nullable=False),
        pa.field("numero", pa.int32(), nullable=False),
        pa.field("ano", pa.int32(), nullable=False),
        pa.field("ementa", pa.string(), nullable=False),
        pa.field("data_protocolo", pa.date32(), nullable=False),
        pa.field("situacao", pa.string(), nullable=False),
        pa.field("situacao_plenaria", pa.string(), nullable=True),
        pa.field("localizacao_atual", pa.string(), nullable=True),
        pa.field("data_ultima_tramitacao", pa.date32(), nullable=True),
        pa.field("autores_bruto", pa.string(), nullable=False),
        pa.field("autores", pa.list_(pa.string()), nullable=False),
        pa.field("coautoria_resumida", pa.bool_(), nullable=False),
        pa.field("norma_gerada", pa.string(), nullable=True),
        pa.field("virou_lei", pa.bool_(), nullable=False),
        pa.field("_raw_sha256", pa.string(), nullable=False),
        pa.field("_source_url", pa.string(), nullable=False),
        pa.field("_parser_version", pa.string(), nullable=False),
        pa.field("_extracted_at", pa.timestamp("us", tz="UTC"), nullable=False),
    ]
)

_PROCESSO_URL_ID_RE = re.compile(r"/processos/(\d+)")
_FIXTURE_ID_RE = re.compile(r"processo_(\d+)(?:_|\.)")
_PROCESSO_NUM_RE = re.compile(
    r"(?:Processo|PROC\.?\s*(?:N[º°o\.]?)?)\s*(\d+\s*/\s*\d{2,4})",
    re.IGNORECASE,
)
_PROPOSICAO_HEADER_RE = re.compile(
    r"-\s*([A-Z]{2,6})\s+(\d+)\s*/\s*(\d{2,4})\b",
    re.IGNORECASE,
)
_PROPOSICAO_FALLBACK_RE = re.compile(
    r"\b(EXEC|IND|PA|PDL|PELO|PI|PLCE|PLCL|PLE|PLL|PP|PR|REQ|VC)\s+(\d+)\s*/\s*(\d{2,4})\b",
    re.IGNORECASE,
)
_DATE_BR_RE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")

_E_OUTROS_SUFFIX_RE = re.compile(r"(?:\s+e\s+outr[oa]s)\s*\.?$", re.IGNORECASE)
_E_COLETIVO_RE = re.compile(
    r"\s+(e)\s+((?:mandato\s+)?coletiv[oa]?\b)",
    re.IGNORECASE,
)
_COMMA_SEMI_SPLIT_RE = re.compile(r"\s*[,;]\s*")
_AND_SPLIT_RE = re.compile(r"\s+e\s+", re.IGNORECASE)
_INSTITUTIONAL_HINT_RE = re.compile(
    r"\b(?:comiss[ãa]o|mesa|governo|bancada|frente|procuradoria|conselho|"
    r"executivo|tribunal|iniciativa|corregedoria|ouvidoria|plen[áa]rio|cpi)\b",
    re.IGNORECASE,
)
_INSTITUTIONAL_AND_PARLAMENTAR_RE = re.compile(
    r"\s+e\s+(?=(?:vereadores|vereadoras|vereadora|vereador|vers\.?|veras\.?|"
    r"ver\.?\s*[ªº]\.?|ver\.a\.?|ver\.)\s+)",
    re.IGNORECASE,
)
_AUTHOR_PREFIX_RE = re.compile(
    r"^(?:vereadores|vereadoras|vereadora|vereador|vers\.?|veras\.?|"
    r"ver\.?\s*[ªº]\.?|ver\.a\.?|ver\.)\s+",
    re.IGNORECASE,
)
_NORMA_TEXT_RE = re.compile(
    r"^(?:Lei(?:\s+(?:Complementar|Ordin[áa]ria))?|"
    r"Emenda\s+[àa]\s+Lei\s+Org[âa]nica|"
    r"Resolu[çc][ãa]o|"
    r"Decreto\s+Legislativo)\s+n[º°o\.]?\s*[\d\.]+(?:/\d{2,4})?",
    re.IGNORECASE,
)
_LEI_PREFIX_RE = re.compile(r"^Lei(?:\s+(?:Complementar|Ordin[áa]ria))?\b", re.IGNORECASE)
_LEI_PDF_RE = re.compile(r"/(?:Lei|LC)_\d+[^/]*\.pdf$", re.IGNORECASE)

_COLETIVO_PLACEHOLDER = "\u0000COLETIVO_E\u0000"


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _normalize_dt_key(text: str) -> str:
    cleaned = _collapse_ws(text).rstrip(":").strip().lower()
    return _strip_accents(cleaned)


def _expand_year(raw_year: str) -> int:
    year = int(raw_year)
    if len(raw_year) <= 2:
        return 2000 + year if year <= 50 else 1900 + year
    return year


def _parse_br_date_iso(text: str | None) -> str | None:
    if not text:
        return None
    match = _DATE_BR_RE.search(text)
    if not match:
        return None
    day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
    return date(year, month, day).isoformat()


def _extract_og_url(tree: LexborHTMLParser) -> str | None:
    meta = tree.css_first('meta[property="og:url"]')
    if meta is None:
        return None
    content = meta.attributes.get("content")
    return content.strip() if content and content.strip() else None


def extract_processo_id(source_url: str, raw: bytes | None = None) -> str:
    """Extract numeric ``processo_id`` from ``source_url``, ``og:url``, or fixture filename."""
    match = _PROCESSO_URL_ID_RE.search(source_url)
    if match:
        return match.group(1)

    if raw is not None:
        tree = LexborHTMLParser(raw.decode("utf-8", errors="replace"))
        og_url = _extract_og_url(tree)
        if og_url:
            og_match = _PROCESSO_URL_ID_RE.search(og_url)
            if og_match:
                return og_match.group(1)

    fixture_match = _FIXTURE_ID_RE.search(source_url)
    if fixture_match:
        return fixture_match.group(1)

    raise ValueError(f"Could not extract processo_id from source_url={source_url!r}")


def _clean_author_piece(piece: str) -> str:
    cleaned = _collapse_ws(piece).strip(" .;,")
    while True:
        updated = _AUTHOR_PREFIX_RE.sub("", cleaned).strip(" .;,")
        if updated == cleaned:
            break
        cleaned = updated
    return _collapse_ws(cleaned)


def parse_authors(raw_text: str) -> tuple[list[str], bool]:
    """Split raw CMPA author strings into ordered author names and a truncated-coauthorship flag."""
    normalized = _collapse_ws(raw_text).strip(" ,;")
    if not normalized:
        return [], False

    coautoria_resumida = False
    if _E_OUTROS_SUFFIX_RE.search(normalized):
        coautoria_resumida = True
        normalized = _E_OUTROS_SUFFIX_RE.sub("", normalized).strip(" ,;.")

    protected = _E_COLETIVO_RE.sub(
        lambda m: f" {m.group(1)}{_COLETIVO_PLACEHOLDER}{m.group(2)}",
        normalized,
    )

    chunks = [chunk for chunk in _COMMA_SEMI_SPLIT_RE.split(protected) if chunk.strip()]
    split_parts: list[str] = []
    for chunk in chunks:
        if _INSTITUTIONAL_HINT_RE.search(chunk):
            subparts = _INSTITUTIONAL_AND_PARLAMENTAR_RE.split(chunk)
        else:
            subparts = _AND_SPLIT_RE.split(chunk)
        split_parts.extend(subparts)

    authors: list[str] = []
    seen: set[str] = set()
    for part in split_parts:
        restored = part.replace(_COLETIVO_PLACEHOLDER, " ")
        cleaned = _clean_author_piece(restored)
        if not cleaned:
            continue
        dedupe_key = _strip_accents(cleaned).lower()
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        authors.append(cleaned)

    return authors, coautoria_resumida


def _extract_h2_main_and_ementa(h2_node: LexborNode) -> tuple[str, str]:
    sub_node = h2_node.css_first("p.ui.sub.header")
    ementa = _collapse_ws(sub_node.text()) if sub_node is not None else ""
    if sub_node is not None:
        sub_node.decompose()
    main_text = _collapse_ws(h2_node.text())
    return main_text, ementa


def _extract_dl_dados(tree: LexborHTMLParser) -> dict[str, str]:
    dl = tree.css_first('div[data-tab="dados"] dl.dados')
    if dl is None:
        return {}
    pairs: dict[str, str] = {}
    current_key: str | None = None
    for child in dl.iter():
        if child.tag == "dt":
            current_key = _normalize_dt_key(child.text())
        elif child.tag == "dd" and current_key is not None:
            pairs[current_key] = _collapse_ws(child.text())
            current_key = None
    return pairs


def _fallback_protocolo_from_tramitacoes(tree: LexborHTMLParser) -> str | None:
    dates: list[str] = []
    for row in tree.css('div[data-tab="tramitacoes"] table tbody tr'):
        cells = row.css("td")
        if len(cells) >= 2:
            parsed = _parse_br_date_iso(cells[1].text())
            if parsed is not None:
                dates.append(parsed)
    return min(dates) if dates else None


def _extract_norma_and_virou_lei(tree: LexborHTMLParser) -> tuple[str | None, bool]:
    norma_gerada: str | None = None
    virou_lei = False
    for anchor in tree.css('div[data-tab="documentos"] a[href*="/draco/"]'):
        text = _collapse_ws(anchor.text())
        href = (anchor.attributes.get("href") or "").strip()
        if norma_gerada is None and text and _NORMA_TEXT_RE.match(text):
            norma_gerada = text
            if _LEI_PREFIX_RE.match(text):
                virou_lei = True
        if href and _LEI_PDF_RE.search(href):
            virou_lei = True
            if norma_gerada is None and text:
                norma_gerada = text
    return norma_gerada, virou_lei


def parse(raw: bytes, *, source_url: str) -> list[dict[str, Any]]:
    """Parse a CMPA ``/processos/{id}`` HTML page into a single-item list of proposal dicts."""
    tree = LexborHTMLParser(raw.decode("utf-8", errors="replace"))
    processo_id = extract_processo_id(source_url, raw=raw)

    h1_node = tree.css_first("h1.ui.header")
    h2_node = tree.css_first("h2.ui.header")
    if h2_node is None:
        raise ValueError(f"Missing h2.ui.header in processo page ({source_url})")

    h1_text = _collapse_ws(h1_node.text()) if h1_node is not None else ""
    h2_main_text, ementa = _extract_h2_main_and_ementa(h2_node)
    dados = _extract_dl_dados(tree)

    numero_processo = dados.get("processo", "").strip()
    if not numero_processo:
        for candidate in (h1_text, h2_main_text):
            proc_match = _PROCESSO_NUM_RE.search(candidate)
            if proc_match:
                numero_processo = re.sub(r"\s+", "", proc_match.group(1))
                break
    if not numero_processo:
        raise ValueError(f"Missing numero_processo in processo page ({source_url})")

    prop_match = _PROPOSICAO_HEADER_RE.search(h2_main_text) or _PROPOSICAO_FALLBACK_RE.search(
        h2_main_text
    )
    if not prop_match:
        raise ValueError(
            f"Could not parse proposicao tipo/numero/ano from {h2_main_text!r} ({source_url})"
        )

    tipo = prop_match.group(1).upper()
    numero = int(prop_match.group(2))
    ano = _expand_year(prop_match.group(3))

    data_protocolo = _parse_br_date_iso(
        dados.get("data da abertura")
    ) or _fallback_protocolo_from_tramitacoes(tree)
    if data_protocolo is None:
        raise ValueError(f"Missing data_protocolo in processo page ({source_url})")

    situacao = dados.get("situacao", "").strip()
    if not situacao:
        raise ValueError(f"Missing situacao in processo page ({source_url})")

    situacao_plenaria = dados.get("situacao plenaria") or None
    localizacao_atual = dados.get("localizacao atual") or None
    data_ultima_tramitacao = _parse_br_date_iso(dados.get("ultima tramitacao"))

    autores_bruto = dados.get("autores", "").strip()
    autores, coautoria_resumida = parse_authors(autores_bruto)
    norma_gerada, virou_lei = _extract_norma_and_virou_lei(tree)

    return [
        {
            "processo_id": processo_id,
            "numero_processo": numero_processo,
            "tipo": tipo,
            "numero": numero,
            "ano": ano,
            "ementa": ementa,
            "data_protocolo": data_protocolo,
            "situacao": situacao,
            "situacao_plenaria": situacao_plenaria,
            "localizacao_atual": localizacao_atual,
            "data_ultima_tramitacao": data_ultima_tramitacao,
            "autores_bruto": autores_bruto,
            "autores": autores,
            "coautoria_resumida": coautoria_resumida,
            "norma_gerada": norma_gerada,
            "virou_lei": virou_lei,
        }
    ]
