"""Parser for the per-vote CSV export (votacoes/por_votacao.csv?votacao_id=N)."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import date, datetime, time
from typing import Any

import pyarrow as pa

PARSER_VERSION = "1.0.0"

VOTACAO_SCHEMA = pa.schema(
    [
        ("votacao_id", pa.int64()),
        ("titulo", pa.string()),
        ("tipo_sigla", pa.string()),
        ("numero", pa.string()),
        ("numero_processo", pa.string()),
        ("emenda", pa.string()),
        ("data", pa.date32()),
        ("autoria", pa.string()),
        ("resultado", pa.string()),
        ("hora_inicio", pa.time64("us")),
        ("hora_fim", pa.time64("us")),
        ("processo_id", pa.string()),
        ("url_processo", pa.string()),
        ("_raw_sha256", pa.string()),
        ("_source_url", pa.string()),
        ("_parser_version", pa.string()),
        ("_extracted_at", pa.timestamp("us", tz="UTC")),
    ]
)

VOTO_SCHEMA = pa.schema(
    [
        ("votacao_id", pa.int64()),
        ("ordem", pa.int32()),
        ("nome_encontrado", pa.string()),
        ("partido_sigla", pa.string()),
        ("voto_original", pa.string()),
        ("voto", pa.string()),
        ("_raw_sha256", pa.string()),
        ("_source_url", pa.string()),
        ("_parser_version", pa.string()),
        ("_extracted_at", pa.timestamp("us", tz="UTC")),
    ]
)

# Header labels in the third column of the first line, in the order they appear.
_LABELS = (
    "Projeto",
    "Data de votação",
    "Autoria",
    "Resultado",
    "Horário de início",
    "Horário de término",
    "Link para projeto",
)
_TITULO_RE = re.compile(
    r"^(?P<sigla>[A-ZÇ]+)\s+(?P<numero>\d+/\d+)\s*-\s*PROC\.\s*(?P<processo>\d+/\d+)"
    r"(?:\s*-\s*(?P<emenda>.+))?$",
    re.IGNORECASE,
)
_PROCESSO_ID_RE = re.compile(r"/processos/(\d+)")


def normalize_voto(text: str) -> str:
    """Map a vote label to a stable slug: "Não votou" -> "nao_votou"."""
    folded = unicodedata.normalize("NFKD", text.strip().lower())
    ascii_only = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "_", ascii_only).strip("_")


def _split_header(header: str) -> dict[str, str]:
    positions = []
    for label in _LABELS:
        idx = header.find(f"{label}:")
        if idx >= 0:
            positions.append((idx, label))
    positions.sort()
    values: dict[str, str] = {}
    for i, (idx, label) in enumerate(positions):
        start = idx + len(label) + 1
        end = positions[i + 1][0] if i + 1 < len(positions) else len(header)
        values[label] = header[start:end].strip().rstrip("-").strip()
    return values


def _parse_time(text: str | None) -> time | None:
    if not text:
        return None
    try:
        return datetime.strptime(text.strip(), "%H:%M:%S").time()
    except ValueError:
        return None


def _parse_date(text: str | None) -> date | None:
    if not text:
        return None
    try:
        return datetime.strptime(text.strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def parse_votacao_csv(
    raw: bytes, *, votacao_id: int
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Parse one vote export into (vote metadata, list of individual votes)."""
    text = raw.decode("utf-8-sig", errors="replace")
    if text.lstrip().startswith("<"):
        raise ValueError("Expected a CSV export but got an HTML page (likely a server error)")

    reader = csv.reader(io.StringIO(text))
    try:
        header_row = next(reader)
    except StopIteration as exc:
        raise ValueError("Empty CSV export") from exc
    if len(header_row) < 3 or header_row[0].strip() != "Vereador":
        raise ValueError("Unrecognized CSV header")

    fields = _split_header(",".join(header_row[2:]))
    titulo = re.sub(r"\s+", " ", fields.get("Projeto", "")).strip()
    titulo_match = _TITULO_RE.match(titulo)
    link = fields.get("Link para projeto") or None
    processo_match = _PROCESSO_ID_RE.search(link or "")

    votacao: dict[str, Any] = {
        "votacao_id": votacao_id,
        "titulo": titulo,
        "tipo_sigla": titulo_match.group("sigla").upper() if titulo_match else None,
        "numero": titulo_match.group("numero") if titulo_match else None,
        "numero_processo": titulo_match.group("processo") if titulo_match else None,
        "emenda": (titulo_match.group("emenda") or None) if titulo_match else None,
        "data": _parse_date(fields.get("Data de votação")),
        "autoria": fields.get("Autoria") or None,
        "resultado": fields.get("Resultado") or None,
        "hora_inicio": _parse_time(fields.get("Horário de início")),
        "hora_fim": _parse_time(fields.get("Horário de término")),
        "processo_id": processo_match.group(1) if processo_match else None,
        "url_processo": link,
    }

    votos: list[dict[str, Any]] = []
    for row in reader:
        if len(row) < 3 or not row[0].strip():
            continue
        original = row[2].strip()
        votos.append(
            {
                "votacao_id": votacao_id,
                "ordem": len(votos) + 1,
                "nome_encontrado": row[0].strip(),
                "partido_sigla": row[1].strip() or None,
                "voto_original": original,
                "voto": normalize_voto(original),
            }
        )
    return votacao, votos
