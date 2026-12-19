"""Tests for the vereadores HTML parser using real Phase 1 fixtures."""

import json
from pathlib import Path

from cmpa.parsers.vereadores_html import extract_og_url, extract_profile_urls, parse

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "vereadores"


def test_parse_listagem_matches_expected() -> None:
    """Listing HTML fixture parses all 38 councilors matching expected_listagem.json."""
    raw = (FIXTURES_DIR / "listagem.html").read_bytes()
    expected = json.loads((FIXTURES_DIR / "expected_listagem.json").read_text(encoding="utf-8"))

    actual = parse(raw, source_url="https://www.camarapoa.rs.gov.br/vereadores")
    assert actual == expected
    assert len(actual) == 38

    ids = [row["vereador_id"] for row in actual]
    assert len(ids) == len(set(ids))

    by_id = {row["vereador_id"]: row for row in actual}
    assert by_id["jane-pilar"]["url_perfil"] is None
    assert by_id["jane-pilar"]["situacao"] == "suplente_em_exercicio"
    assert by_id["jane-pilar"]["substituindo"] == "Natasha Ferreira"
    assert by_id["jonas-reis"]["nome_parlamentar"] == "Jonas Reis"
    assert by_id["giovani-culau-e-coletivo"]["mandato_coletivo"] is True
    assert by_id["comandante-nadia"]["situacao"] == "licenciado"


def test_extract_profile_urls_skips_placeholder_href() -> None:
    """extract_profile_urls returns 37 valid profile URLs and excludes '#'."""
    raw = (FIXTURES_DIR / "listagem.html").read_bytes()
    urls = extract_profile_urls(raw)
    assert len(urls) == 37
    assert all(url.startswith("https://www.camarapoa.rs.gov.br/vereadores/") for url in urls)


def test_parse_perfis_match_expected() -> None:
    """Individual profile HTML fixtures parse cleanly matching expected_perfis.json."""
    expected_map = json.loads((FIXTURES_DIR / "expected_perfis.json").read_text(encoding="utf-8"))

    for filename, expected_rows in expected_map.items():
        raw = (FIXTURES_DIR / filename).read_bytes()
        og_url = extract_og_url(raw)
        assert og_url is not None
        actual = parse(raw, source_url=og_url)
        assert actual == expected_rows
