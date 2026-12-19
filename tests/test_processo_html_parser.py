"""Unit tests for the CMPA legislative proposal detail HTML parser."""

import json
from pathlib import Path

import pytest

from cmpa.parsers.processo_html import extract_processo_id, parse, parse_authors

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "proposicoes"


def test_parse_all_processo_fixtures_matches_expected() -> None:
    """Every real processo HTML fixture matches its hand-verified expected output."""
    expected_text = (FIXTURES_DIR / "expected_processos.json").read_text(encoding="utf-8")
    expected_map = json.loads(expected_text)

    for filename, spec in expected_map.items():
        raw = (FIXTURES_DIR / filename).read_bytes()
        rows = parse(raw, source_url=spec["source_url"])
        assert len(rows) == 1
        row = rows[0]
        assert row == spec["expected"]
        # Ensure process number and proposition number are kept distinct
        assert row["numero_processo"] != f"{row['numero']}/{row['ano'] % 100:02d}"


def test_parse_authors_handles_coauthorship_collectives_and_institutions() -> None:
    """parse_authors handles plurals, collective mandates, 'e outros', and institutional names."""
    assert parse_authors("Ver.ª Grazi Oliveira e Ver.ª Atena Roveda") == (
        ["Grazi Oliveira", "Atena Roveda"],
        False,
    )
    assert parse_authors(
        "Veras Natasha Ferreira, Grazi Oliveira e Juliana de Souza e "
        "Vers. Jonas Reis, Alexandre Bublitz, Pedro Ruas, Erick Dênil, "
        "Aldacir Oliboni e Giovani Culau e Coletivo"
    ) == (
        [
            "Natasha Ferreira",
            "Grazi Oliveira",
            "Juliana de Souza",
            "Jonas Reis",
            "Alexandre Bublitz",
            "Pedro Ruas",
            "Erick Dênil",
            "Aldacir Oliboni",
            "Giovani Culau e Coletivo",
        ],
        False,
    )
    assert parse_authors("Ver. Giovani Culau e Coletivo") == (
        ["Giovani Culau e Coletivo"],
        False,
    )
    assert parse_authors("Ver. Giovani Culau e Coletivo e outros") == (
        ["Giovani Culau e Coletivo"],
        True,
    )
    assert parse_authors("Ver.ª Grazi Oliveira e outras") == (
        ["Grazi Oliveira"],
        True,
    )
    assert parse_authors("Veras Vera Armando e Mariana Lescano") == (
        ["Vera Armando", "Mariana Lescano"],
        False,
    )
    assert parse_authors("COSMAM-COMISSAO DE SAUDE E MEIO AMBIENTE") == (
        ["COSMAM-COMISSAO DE SAUDE E MEIO AMBIENTE"],
        False,
    )
    assert parse_authors("GOVERNO MUNICIPAL, Ver. Ramiro Rosário") == (
        ["GOVERNO MUNICIPAL", "Ramiro Rosário"],
        False,
    )
    assert parse_authors(
        "Ver. Paulo Figueiro Sobrinho, Ver. Coronel Ustra e Ver. Fernanda Barth."
    ) == (
        ["Paulo Figueiro Sobrinho", "Coronel Ustra", "Fernanda Barth"],
        False,
    )
    assert parse_authors("Verª ATENA ROVEDA, Verª Natasha Ferreira e  Ver. Giovani e Coletiv") == (
        ["ATENA ROVEDA", "Natasha Ferreira", "Giovani e Coletiv"],
        False,
    )


def test_extract_processo_id_and_invalid_html_error() -> None:
    """extract_processo_id handles URLs, og:url fallback, and parse fails on invalid HTML."""
    assert extract_processo_id("https://www.camarapoa.rs.gov.br/processos/141242") == "141242"
    raw_with_og = (FIXTURES_DIR / "processo_141242_2025.html").read_bytes()
    assert extract_processo_id("file:///tmp/copy.html", raw=raw_with_og) == "141242"
    assert extract_processo_id("file:///tmp/processo_99999_2025.html") == "99999"

    with pytest.raises(ValueError):
        extract_processo_id("https://www.camarapoa.rs.gov.br/outro")

    with pytest.raises(ValueError, match="h2.ui.header"):
        parse(
            b"<html><body><p>Vazio</p></body></html>",
            source_url="https://www.camarapoa.rs.gov.br/processos/1",
        )
