"""Unit tests for the CMPA attendance HTML parser using real fixtures."""

import json
from datetime import date
from pathlib import Path

import pytest

from cmpa.parsers.assiduidade_html import (
    PARSER_VERSION,
    extract_assiduidade_sessao_id,
    parse_assiduidade,
    parse_assiduidade_header,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "sessoes"


def test_parse_assiduidade_fixtures_match_expected() -> None:
    """Parser matches manually reviewed expected rows across all 5 real fixtures."""
    expected = json.loads((FIXTURES_DIR / "expected_assiduidades.json").read_text(encoding="utf-8"))
    assert len(expected) == 6

    for filename, expected_rows in expected.items():
        fixture_path = FIXTURES_DIR / filename
        raw = fixture_path.read_bytes()
        sessao_id = extract_assiduidade_sessao_id(fixture_path.name)
        source_url = (
            f"https://votacoes.camarapoa.rs.gov.br/assiduidades?sessao_plenaria_id={sessao_id}"
        )
        parsed = parse_assiduidade(raw, source_url=source_url)
        serialized = [
            {
                **row,
                "data": row["data"].isoformat(),
            }
            for row in parsed
        ]
        assert serialized == expected_rows, f"Divergencia no fixture {filename}"


def test_parse_assiduidade_supports_fixture_uri_fallback_and_strips_names() -> None:
    """Support local file URIs in extract_sessao_id and trim trailing whitespace in names."""
    fixture = FIXTURES_DIR / "assiduidade_84620_2026.html"
    rows = parse_assiduidade(fixture.read_bytes(), source_url=fixture.resolve().as_uri())

    assert PARSER_VERSION == "1.1.0"
    assert len(rows) == 35
    jonas = next(r for r in rows if r["nome_encontrado"] == "Jonas Reis")
    assert jonas["ordem"] == 18
    assert jonas["presente"] is True
    assert jonas["data"] == date(2026, 2, 4)


def test_parse_assiduidade_ignores_non_relatorio_tables_in_multi_item_page() -> None:
    """Parser reads only 'Relatório de Comparecimento' and ignores preceding CHAMADA/vote tables."""
    fixture = FIXTURES_DIR / "assiduidade_84638_2026.html"
    rows = parse_assiduidade(
        fixture.read_bytes(),
        source_url="https://votacoes.camarapoa.rs.gov.br/assiduidades?sessao_plenaria_id=84638",
    )

    assert len(rows) == 35
    assert {r["situacao"] for r in rows} == {"Presente", "Ausente"}
    assert sum(1 for r in rows if r["presente"]) == 32


def test_parse_assiduidade_header_and_error_cases() -> None:
    """Header parser handles ordinária/extraordinária/solene and rejects invalid HTML."""
    assert parse_assiduidade_header(
        "82ª Sessão ordinaria, de 14/12/2026 - Registros de presença e comparecimento"
    ) == (82, "ordinaria", date(2026, 12, 14))
    assert parse_assiduidade_header(
        "52ª Sessão extraordinária, de 16/12/2026 - Registros de presença"
    ) == (52, "extraordinaria", date(2026, 12, 16))
    assert parse_assiduidade_header("Sessão de Instalação, de 01/01/2025 - Registros") == (
        None,
        "instalacao",
        date(2025, 1, 1),
    )

    with pytest.raises(ValueError, match="Cabecalho div.ui.small.header ausente"):
        parse_assiduidade(b"<html><body><p>sem cabecalho</p></body></html>", source_url="x")

    with pytest.raises(ValueError, match="Nao foi possivel extrair sessao_id"):
        extract_assiduidade_sessao_id("https://votacoes.camarapoa.rs.gov.br/assiduidades")
