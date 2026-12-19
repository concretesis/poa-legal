"""Tests for the pure QBM expenses JSON parser and Brazilian decimal conversion."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from cmpa.parsers.gastos_json import (
    parse,
    parse_br_decimal,
    parse_optional_br_decimal,
    parse_setores,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "gastos"


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("1.234,56", Decimal("1234.56")),
        ("-R$ 1.496,31", Decimal("-1496.31")),
        ("R$ 13.903,32", Decimal("13903.32")),
        ("R$\u00a01.234.567,89", Decimal("1234567.89")),
        ("-R$ 0,43", Decimal("-0.43")),
        ("(250,50)", Decimal("-250.50")),
        ("138,00", Decimal("138.00")),
        ("-1496.31", Decimal("-1496.31")),
        ("-138.0", Decimal("-138.00")),
        (0, Decimal("0.00")),
        (Decimal("42.5"), Decimal("42.50")),
    ],
)
def test_parse_br_decimal_formats(
    raw_value: str | int | Decimal,
    expected: Decimal,
) -> None:
    """Brazilian and standard decimal strings normalize accurately to Decimal(12, 2)."""
    assert parse_br_decimal(raw_value) == expected


@pytest.mark.parametrize("bad_value", ["", "   ", "R$ ", "abc", True])
def test_parse_br_decimal_rejects_invalid_inputs(bad_value: str | bool) -> None:
    """Invalid monetary inputs raise ValueError."""
    with pytest.raises(ValueError):
        parse_br_decimal(bad_value)


def test_parse_optional_br_decimal_handles_none_and_blank() -> None:
    """Optional parser preserves None and converts non-empty Brazilian values."""
    assert parse_optional_br_decimal(None) is None
    assert parse_optional_br_decimal("   ") is None
    assert parse_optional_br_decimal("R$ 1.234,56") == Decimal("1234.56")


def test_parse_setores_fixture_matches_expected() -> None:
    """Setores parser extracts all 35 active cabinet sectors from the 11/2026 fixture."""
    expected = json.loads((FIXTURES_DIR / "expected_gastos.json").read_text(encoding="utf-8"))[
        "setores_2026_11"
    ]
    raw = (FIXTURES_DIR / "setores_2026_11.json").read_bytes()
    setores = parse_setores(raw)

    assert len(setores) == expected["count"]
    assert setores[0].setor_id == expected["first"]["setor_id"]
    assert setores[0].nome == expected["first"]["nome"]
    assert setores[0].tipo == expected["first"]["tipo"]
    assert setores[-1].setor_id == expected["last"]["setor_id"]
    assert setores[-1].nome == expected["last"]["nome"]
    assert setores[-1].tipo == expected["last"]["tipo"]


@pytest.mark.parametrize(
    "fixture_name",
    [
        "lancamentos_setor23_2022_05.json",
        "lancamentos_setor23_2024_05.json",
        "lancamentos_setor23_2026_11.json",
    ],
)
def test_parse_lancamentos_fixtures_across_years(fixture_name: str) -> None:
    """Expense parser produces identical structured records across 2022, 2024, and 2026."""
    expected = json.loads((FIXTURES_DIR / "expected_gastos.json").read_text(encoding="utf-8"))[
        "lancamentos"
    ][fixture_name]
    raw = (FIXTURES_DIR / fixture_name).read_bytes()
    payload = json.loads(raw.decode("utf-8"))

    # Confirm Brazilian formatted strings convert to exact same Decimal as raw decimal strings
    for item in payload["lancamentos"]:
        assert parse_br_decimal(item["formatado"]["valor"]) == parse_br_decimal(item["valor"])

    records = parse(raw, source_url=f"file://{FIXTURES_DIR / fixture_name}")
    assert len(records) == expected["count"]

    expected_comp = date.fromisoformat(expected["competencia"])
    expected_quota = Decimal(expected["quota_mes"])
    expected_gastos = Decimal(expected["gastos_mes"])
    expected_economia = Decimal(expected["economia_mes"])

    for got, exp_item in zip(records, expected["items"], strict=True):
        assert got["lancamento_id"] == exp_item["lancamento_id"]
        assert got["setor_id"] == exp_item["setor_id"]
        assert got["setor_nome"] == exp_item["setor_nome"]
        assert got["competencia"] == expected_comp
        assert got["categoria_id"] == exp_item["categoria_id"]
        assert got["categoria_codigo"] == exp_item["categoria_codigo"]
        assert got["categoria_nome"] == exp_item["categoria_nome"]
        assert got["categoria_raiz_nome"] == exp_item["categoria_raiz_nome"]
        assert got["servico_id"] == exp_item["servico_id"]
        assert got["quantidade"] == exp_item["quantidade"]
        assert got["valor"] == Decimal(exp_item["valor"])
        assert got["valor_formatado"] == exp_item["valor_formatado"]
        assert got["quota_mes"] == expected_quota
        assert got["gastos_mes"] == expected_gastos
        assert got["economia_mes"] == expected_economia

    total_debitos = sum(-r["valor"] for r in records if r["valor"] < Decimal("0.00"))
    assert total_debitos == expected_gastos


def test_parse_uses_formatted_br_value_when_valor_absent() -> None:
    """Parser falls back to Brazilian formatted value when numeric 'valor' is omitted."""
    payload = {
        "gastos": "1.234,56",
        "creditos": "13.903,32",
        "economia": "12.668,76",
        "lancamentos": [
            {
                "id": 999001,
                "valor": None,
                "descricao": "Teste fallback BR",
                "quantidade": 2,
                "created_at": "2026-10-15T10:00:00.000+00:00",
                "setor": {"id": 23, "nome": "Gab. Ver(a). Aldacir Oliboni"},
                "servico_id": 3,
                "categoria": {"id": 17, "nome": "Colorida", "codigo": "2.1.10"},
                "categoria_raiz": {"id": 5, "nome": "Reprografia", "codigo": "2"},
                "formatado": {"valor": "-R$ 1.234,56"},
            }
        ],
    }
    records = parse(
        json.dumps(payload).encode("utf-8"),
        source_url="https://portal-api.camarapoa.rs.gov.br/v1/lancamentos.json?mes=10/2026&setor_id=23",
    )
    assert len(records) == 1
    assert records[0]["competencia"] == date(2026, 10, 1)
    assert records[0]["valor"] == Decimal("-1234.56")
    assert records[0]["gastos_mes"] == Decimal("1234.56")
    assert records[0]["quota_mes"] == Decimal("13903.32")


def test_parse_empty_lancamentos_returns_empty_list_and_invalid_raises() -> None:
    """Empty lancamentos array returns [] cleanly; malformed JSON raises ValueError."""
    empty_payload = json.dumps({"lancamentos": [], "gastos": "0.0"}).encode("utf-8")
    assert (
        parse(
            empty_payload,
            source_url="https://portal-api.camarapoa.rs.gov.br/v1/lancamentos.json?mes=01/2026&setor_id=23",
        )
        == []
    )

    with pytest.raises(ValueError):
        parse(b"{not-json", source_url="https://example.test/lancamentos.json?mes=01/2026")
    with pytest.raises(ValueError):
        parse(b'{"outro": []}', source_url="https://example.test/lancamentos.json?mes=01/2026")
