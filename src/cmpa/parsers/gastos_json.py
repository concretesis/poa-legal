"""Pure JSON parser for CMPA cabinet expenses (gastos QBM) from portal-api."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from urllib.parse import parse_qs, urlparse

import pyarrow as pa

PARSER_VERSION = "1.0.0"

GASTO_LANCAMENTO_SCHEMA = pa.schema(
    [
        pa.field("lancamento_id", pa.int64(), nullable=False),
        pa.field("setor_id", pa.int64(), nullable=False),
        pa.field("setor_nome", pa.string(), nullable=False),
        pa.field("competencia", pa.date32(), nullable=False),
        pa.field("categoria_id", pa.int64(), nullable=True),
        pa.field("categoria_codigo", pa.string(), nullable=True),
        pa.field("categoria_nome", pa.string(), nullable=True),
        pa.field("categoria_raiz_id", pa.int64(), nullable=True),
        pa.field("categoria_raiz_codigo", pa.string(), nullable=True),
        pa.field("categoria_raiz_nome", pa.string(), nullable=True),
        pa.field("servico_id", pa.int64(), nullable=True),
        pa.field("descricao", pa.string(), nullable=True),
        pa.field("quantidade", pa.int64(), nullable=True),
        pa.field("valor", pa.decimal128(12, 2), nullable=False),
        pa.field("valor_formatado", pa.string(), nullable=True),
        pa.field("quota_mes", pa.decimal128(12, 2), nullable=True),
        pa.field("gastos_mes", pa.decimal128(12, 2), nullable=True),
        pa.field("economia_mes", pa.decimal128(12, 2), nullable=True),
        pa.field("created_at", pa.timestamp("us", tz="UTC"), nullable=True),
        pa.field("_raw_sha256", pa.string(), nullable=False),
        pa.field("_source_url", pa.string(), nullable=False),
        pa.field("_parser_version", pa.string(), nullable=False),
        pa.field("_extracted_at", pa.timestamp("us", tz="UTC"), nullable=False),
    ]
)

_MES_QUERY_RE = re.compile(r"^(\d{1,2})/(\d{4})$")
_FIXTURE_MONTH_RE = re.compile(r"_(\d{4})_(\d{2})\.json$", re.IGNORECASE)
_CURRENCY_RE = re.compile(r"r\$\s*", re.IGNORECASE)
_CENTAVOS = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class SetorItem:
    """Active cabinet/sector returned by ``/v1/lancamentos/setores.json``."""

    setor_id: int
    nome: str
    tipo: str


def _clean_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _parse_optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


def _parse_iso_datetime(value: Any) -> datetime | None:
    text = _clean_optional_str(value)
    if text is None:
        return None
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def parse_br_decimal(value: str | int | float | Decimal) -> Decimal:
    """Convert Brazilian formatted numbers (e.g. ``1.234,56`` or ``-R$ 1.496,31``) to Decimal."""
    if isinstance(value, bool):
        raise ValueError(f"Invalid numeric value: {value!r}")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"Non-finite Decimal value: {value!r}")
        return value.quantize(_CENTAVOS, rounding=ROUND_HALF_UP)
    if isinstance(value, int):
        return Decimal(value).quantize(_CENTAVOS, rounding=ROUND_HALF_UP)
    if isinstance(value, float):
        return Decimal(str(value)).quantize(_CENTAVOS, rounding=ROUND_HALF_UP)
    if not isinstance(value, str):
        raise ValueError(f"Unsupported value type for decimal parsing: {type(value).__name__}")

    cleaned = value.replace("\u00a0", " ").strip()
    if not cleaned:
        raise ValueError("Empty monetary/numeric string")

    negative = False
    if cleaned.startswith("(") and cleaned.endswith(")"):
        negative = True
        cleaned = cleaned[1:-1].strip()

    cleaned = _CURRENCY_RE.sub("", cleaned).strip()
    if cleaned.startswith("-"):
        negative = not negative
        cleaned = cleaned[1:].strip()
    elif cleaned.startswith("+"):
        cleaned = cleaned[1:].strip()

    cleaned = _CURRENCY_RE.sub("", cleaned).replace(" ", "")
    if not cleaned:
        raise ValueError(f"Invalid monetary/numeric string: {value!r}")

    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            # Brazilian format: 1.234,56
            normalized = cleaned.replace(".", "").replace(",", ".")
        else:
            # US format: 1,234.56
            normalized = cleaned.replace(",", "")
    elif "," in cleaned:
        normalized = cleaned.replace(",", ".")
    elif cleaned.count(".") > 1:
        # Thousands-separated integer without decimal part: 1.234.567
        normalized = cleaned.replace(".", "")
    else:
        normalized = cleaned

    try:
        dec = Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid monetary/numeric string: {value!r}") from exc

    if not dec.is_finite():
        raise ValueError(f"Non-finite decimal value: {value!r}")

    if negative:
        dec = -abs(dec)
    return dec.quantize(_CENTAVOS, rounding=ROUND_HALF_UP)


def parse_optional_br_decimal(value: str | int | float | Decimal | None) -> Decimal | None:
    """Convert optional Brazilian or standard numeric strings to ``Decimal(12, 2)``."""
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return parse_br_decimal(value)


def parse_setores(raw: bytes) -> list[SetorItem]:
    """Parse ``/v1/lancamentos/setores.json`` payload into a list of :class:`SetorItem`."""
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid JSON in setores payload: {exc}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("setores"), list):
        raise ValueError("Expected JSON object with 'setores' list")

    items: list[SetorItem] = []
    for entry in payload["setores"]:
        if not isinstance(entry, dict):
            raise ValueError(f"Expected object inside 'setores', got {type(entry).__name__}")
        setor_id = entry.get("id")
        nome = _clean_optional_str(entry.get("nome"))
        tipo = _clean_optional_str(entry.get("tipo"))
        if setor_id is None or nome is None or tipo is None:
            raise ValueError(f"Incomplete setor entry: {entry!r}")
        items.append(SetorItem(setor_id=int(setor_id), nome=nome, tipo=tipo))
    return items


def extract_competencia(
    source_url: str,
    lancamentos: list[dict[str, Any]] | None = None,
) -> date:
    """Resolve competence month (first day of month) from query string, filename, or items."""
    parsed_url = urlparse(source_url)
    mes_values = parse_qs(parsed_url.query).get("mes")
    if mes_values:
        match = _MES_QUERY_RE.match(mes_values[0].strip())
        if match:
            month, year = int(match.group(1)), int(match.group(2))
            return date(year, month, 1)

    path_match = _FIXTURE_MONTH_RE.search(parsed_url.path or source_url)
    if path_match:
        year, month = int(path_match.group(1)), int(path_match.group(2))
        return date(year, month, 1)

    if lancamentos:
        for item in lancamentos:
            created = _parse_iso_datetime(item.get("created_at"))
            if created is not None:
                return date(created.year, created.month, 1)

    raise ValueError(f"Could not determine competencia month from {source_url!r}")


def parse(raw: bytes, *, source_url: str) -> list[dict[str, Any]]:
    """Parse ``/v1/lancamentos.json`` raw JSON bytes into normalized expense records."""
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid JSON in lancamentos payload: {exc}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("lancamentos"), list):
        raise ValueError("Expected JSON object with 'lancamentos' list")

    lancamentos = payload["lancamentos"]
    if not lancamentos:
        return []

    competencia = extract_competencia(source_url, lancamentos=lancamentos)
    quota_mes = parse_optional_br_decimal(payload.get("creditos"))
    gastos_mes = parse_optional_br_decimal(payload.get("gastos"))
    economia_mes = parse_optional_br_decimal(payload.get("economia"))

    records: list[dict[str, Any]] = []
    for item in lancamentos:
        if not isinstance(item, dict):
            raise ValueError(f"Expected object inside 'lancamentos', got {type(item).__name__}")

        lancamento_id = item.get("id")
        if lancamento_id is None:
            raise ValueError(f"Missing 'id' in lancamento item: {item!r}")

        setor = item.get("setor") or {}
        if not isinstance(setor, dict) or setor.get("id") is None:
            raise ValueError(f"Missing 'setor.id' in lancamento {lancamento_id!r}")
        setor_nome = _clean_optional_str(setor.get("nome"))
        if setor_nome is None:
            raise ValueError(f"Missing 'setor.nome' in lancamento {lancamento_id!r}")

        categoria = item.get("categoria") or {}
        categoria_raiz = item.get("categoria_raiz") or {}
        formatado = item.get("formatado") or {}
        valor_formatado = (
            _clean_optional_str(formatado.get("valor")) if isinstance(formatado, dict) else None
        )

        raw_valor = item.get("valor")
        if raw_valor is not None and str(raw_valor).strip() != "":
            valor = parse_br_decimal(raw_valor)
        elif valor_formatado is not None:
            valor = parse_br_decimal(valor_formatado)
        else:
            raise ValueError(f"Missing 'valor' in lancamento {lancamento_id!r}")

        records.append(
            {
                "lancamento_id": int(lancamento_id),
                "setor_id": int(setor["id"]),
                "setor_nome": setor_nome,
                "competencia": competencia,
                "categoria_id": _parse_optional_int(
                    categoria.get("id") if isinstance(categoria, dict) else None
                ),
                "categoria_codigo": _clean_optional_str(
                    categoria.get("codigo") if isinstance(categoria, dict) else None
                ),
                "categoria_nome": _clean_optional_str(
                    categoria.get("nome") if isinstance(categoria, dict) else None
                ),
                "categoria_raiz_id": _parse_optional_int(
                    categoria_raiz.get("id") if isinstance(categoria_raiz, dict) else None
                ),
                "categoria_raiz_codigo": _clean_optional_str(
                    categoria_raiz.get("codigo") if isinstance(categoria_raiz, dict) else None
                ),
                "categoria_raiz_nome": _clean_optional_str(
                    categoria_raiz.get("nome") if isinstance(categoria_raiz, dict) else None
                ),
                "servico_id": _parse_optional_int(item.get("servico_id")),
                "descricao": _clean_optional_str(item.get("descricao")),
                "quantidade": _parse_optional_int(item.get("quantidade")),
                "valor": valor,
                "valor_formatado": valor_formatado,
                "quota_mes": quota_mes,
                "gastos_mes": gastos_mes,
                "economia_mes": economia_mes,
                "created_at": _parse_iso_datetime(item.get("created_at")),
            }
        )

    return records
