"""Parser for CMPA plenary session transcripts (anais) PDFs."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

import pyarrow as pa

from cmpa.parsers.ata_pdf import (
    _MESES_PT,
    _strip_accents,
    extract_pdf_text,
    extract_sessao_id,
    normalize_text,
    parse_header,
)

PARSER_VERSION = "1.0.1"

FALA_PARTIDO_SCHEMA = pa.schema(
    [
        pa.field("sessao_id", pa.string(), nullable=False),
        pa.field("data", pa.date32(), nullable=False),
        pa.field("ordem", pa.int32(), nullable=False),
        pa.field("nome_encontrado", pa.string(), nullable=False),
        pa.field("partido_sigla", pa.string(), nullable=False),
        pa.field("cargo", pa.string(), nullable=False),
        pa.field("_raw_sha256", pa.string(), nullable=False),
        pa.field("_source_url", pa.string(), nullable=False),
        pa.field("_parser_version", pa.string(), nullable=False),
        pa.field("_extracted_at", pa.timestamp("us", tz="UTC"), nullable=False),
    ]
)

_FALLBACK_EM_DATE_RE = re.compile(
    r"EM\s+(?P<dia>\d{1,2})[º°o]?-(?P<mes>\d{1,2})-(?P<ano>\d{4})\.",
    re.IGNORECASE,
)
_FALLBACK_EXTENSO_DATE_RE = re.compile(
    r"No\s+dia\s+(?P<dia>\d{1,2})[º°o]?\s+de\s+(?P<mes>[A-Za-zÀ-ÿ]+)\s+de\s+(?P<ano>\d{4})",
    re.IGNORECASE,
)
_FALLBACK_SLASH_DATE_RE = re.compile(r"(?P<dia>\d{2})/(?P<mes>\d{2})/(?P<ano>\d{4})")

_ANNOTATION_GROUP = (
    r"\((?:Requerimento|Aparte|Pela\s+[Oo]rdem|Quest[ãa]o\s+de\s+[Oo]rdem|"
    r"Declara[çc][ãa]o\s+de\s+[Vv]oto|Explica[çc][ãa]o\s+[Pp]essoal)\)"
)
_SPEAKER_LINE_RE = re.compile(
    r"^(?P<cargo>VEREADORA?|PRES?IDENTE)\s+"
    r"(?P<nome>.+?)\s+"
    rf"(?:{_ANNOTATION_GROUP}\s+)?"
    r"\((?P<partido>[A-Za-zÀ-ÿ]+(?:\s+[A-Za-zÀ-ÿ]+)?)\)"
    r"(?:\s*\([^)]+\)|\s*[–—-][^:]+)*\s*:",
    re.IGNORECASE,
)


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())


def _normalize_cargo(raw_cargo: str) -> str:
    cleaned = raw_cargo.strip().lower()
    if cleaned in {"preidente", "presidente"}:
        return "presidente"
    if cleaned in {"vereador", "vereadora"}:
        return cleaned
    raise ValueError(f"Unknown speaker role: {raw_cargo!r}")


def extract_session_date(text: str) -> date:
    """Extract the plenary session date from normalized anais text."""
    try:
        header = parse_header(text)
        return header["data"]
    except ValueError:
        pass

    em_match = _FALLBACK_EM_DATE_RE.search(text)
    if em_match:
        return date(
            int(em_match.group("ano")),
            int(em_match.group("mes")),
            int(em_match.group("dia")),
        )

    extenso_match = _FALLBACK_EXTENSO_DATE_RE.search(text)
    if extenso_match:
        mes_key = _strip_accents(extenso_match.group("mes").lower())
        if mes_key in _MESES_PT:
            return date(
                int(extenso_match.group("ano")),
                _MESES_PT[mes_key],
                int(extenso_match.group("dia")),
            )

    slash_match = _FALLBACK_SLASH_DATE_RE.search(text[:1000])
    if slash_match:
        return date(
            int(slash_match.group("ano")),
            int(slash_match.group("mes")),
            int(slash_match.group("dia")),
        )

    preview = _collapse_ws(text[:400])
    raise ValueError(f"Could not extract session date from anais text: {preview!r}")


def parse_text(text: str, *, source_url: str) -> list[dict[str, Any]]:
    """Parse already-extracted anais text into speaker-party-date speech records."""
    normalized = normalize_text(text)
    sessao_id = extract_sessao_id(source_url)
    session_date = extract_session_date(normalized)
    session_date_iso = session_date.isoformat()

    records: list[dict[str, Any]] = []
    ordem = 1
    for line in normalized.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        match = _SPEAKER_LINE_RE.match(stripped)
        if not match:
            continue

        cargo = _normalize_cargo(match.group("cargo"))
        nome = _collapse_ws(match.group("nome"))
        partido = _collapse_ws(match.group("partido"))
        records.append(
            {
                "sessao_id": sessao_id,
                "data": session_date_iso,
                "ordem": ordem,
                "nome_encontrado": nome,
                "partido_sigla": partido,
                "cargo": cargo,
            }
        )
        ordem += 1

    return records


def parse_anais(raw: bytes, *, source_url: str) -> list[dict[str, Any]]:
    """Parse raw session transcript (anais) PDF bytes into speech records."""
    text = extract_pdf_text(raw)
    return parse_text(text, source_url=source_url)


def parse(raw: bytes, *, source_url: str) -> list[dict[str, Any]]:
    """Parse raw session transcript (anais) PDF bytes into a list of records."""
    return parse_anais(raw, source_url=source_url)
