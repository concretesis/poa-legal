"""Tests for the plenary session transcripts (anais_pdf) parser."""

import json
from pathlib import Path

import pytest

from cmpa.parsers import anais_pdf

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "sessoes"


@pytest.mark.parametrize(
    "filename,sessao_id",
    [
        ("anais_83461_2021.pdf", "83461"),
        ("anais_84176_2024.pdf", "84176"),
        ("anais_84398_2024.pdf", "84398"),
        ("anais_84705_2026.pdf", "84705"),
    ],
)
def test_parse_real_anais_across_years_matches_expected(filename: str, sessao_id: str) -> None:
    """Real anais PDFs from 2021, 2024, and 2026 match expected_anais.json."""
    expected_all = json.loads((FIXTURES_DIR / "expected_anais.json").read_text(encoding="utf-8"))
    expected = expected_all[filename]

    raw = (FIXTURES_DIR / filename).read_bytes()
    source_url = f"https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/{sessao_id}/sample.pdf"

    assert anais_pdf.parse_anais(raw, source_url=source_url) == expected
    assert anais_pdf.parse(raw, source_url=source_url) == expected


def test_parse_real_anais_filters_non_councilors_and_captures_variants() -> None:
    """Anais parser excludes non-councilors and handles mixed case, suffixes, and typos."""
    rows_2021 = anais_pdf.parse_anais(
        (FIXTURES_DIR / "anais_83461_2021.pdf").read_bytes(),
        source_url="https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/83461/sample.pdf",
    )
    names_2021 = {row["nome_encontrado"] for row in rows_2021}
    assert "LUIZ AFONSO DE MELO PERES" not in names_2021
    assert any(
        r["nome_encontrado"] == "MÁRCIO BINS ELY"
        and r["partido_sigla"] == "PDT"
        and r["cargo"] == "presidente"
        and r["data"] == "2021-05-19"
        for r in rows_2021
    )
    assert any(
        r["nome_encontrado"] == "Moisés Barboza" and r["partido_sigla"] == "PSDB" for r in rows_2021
    )
    assert any(
        r["nome_encontrado"] == "JESSÉ SANGALLI" and r["partido_sigla"] == "Cidadania"
        for r in rows_2021
    )

    rows_2024 = anais_pdf.parse_anais(
        (FIXTURES_DIR / "anais_84398_2024.pdf").read_bytes(),
        source_url="https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/84398/sample.pdf",
    )
    assert any(
        r["nome_encontrado"] == "GIOVANI CULAU E COLETIVO" and r["partido_sigla"] == "PCdoB"
        for r in rows_2024
    )
    assert any(
        r["nome_encontrado"] == "CLAUDIO JANTA" and r["partido_sigla"] == "SOLIDARIEDADE"
        for r in rows_2024
    )

    rows_2026 = anais_pdf.parse_anais(
        (FIXTURES_DIR / "anais_84705_2026.pdf").read_bytes(),
        source_url="https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/84705/sample.pdf",
    )
    names_2026 = {row["nome_encontrado"] for row in rows_2026}
    assert "MARCUS VINÍCIUS TEXTOR" not in names_2026
    assert "FERNANDA MAINIERI MENDES" not in names_2026
    assert "colegas queridos da bancada da diversidade" not in names_2026
    assert any(
        r["nome_encontrado"] == "Jonas Reis"
        and r["partido_sigla"] == "PT"
        and r["cargo"] == "vereador"
        for r in rows_2026
    )
    assert any(
        r["nome_encontrado"] == "Pedro Ruas"
        and r["partido_sigla"] == "PSOL"
        and r["cargo"] == "vereador"
        for r in rows_2026
    )
    # Real stenographer typo "PREIDENTE MOISÉS BARBOZA (PSDB):" is normalized to "presidente"
    assert (
        sum(
            1
            for r in rows_2026
            if r["nome_encontrado"] == "MOISÉS BARBOZA" and r["cargo"] == "presidente"
        )
        >= 2
    )


def test_parse_anais_repairs_broken_chars_in_uppercase_speaker_names() -> None:
    """Broken glyph replacements repair uppercase speaker names before regex matching."""
    text = (
        "ATA DA S\ufffdTIMA SESS\ufffdO ORDIN\ufffdRIA DA TERCEIRA SESS\ufffdO LEGISLATIVA\n"
        "ORDIN\ufffdRIA DA D\ufffdCIMA OITAVA LEGISLATURA, EM 1\ufffd-03-2023.\n"
        "PRESIDENTE M\ufffdRCIO BINS ELY (PDT) – às 14h15min): Boa tarde.\n"
        "VEREADORA CL\ufffdUDIA ARA\ufffdJO (PSD): Obrigada, Presidente.\n"
        "VEREADOR ENG\ufffd COMASSETTO (PT) (Requerimento): Pela ordem.\n"
        "SR. LUIZ AFONSO DE MELO PERES (Diretor Legislativo): Apregoo.\n"
    )
    rows = anais_pdf.parse_text(
        text,
        source_url="https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/83999/1.pdf",
    )
    assert rows == [
        {
            "sessao_id": "83999",
            "data": "2023-03-01",
            "ordem": 1,
            "nome_encontrado": "MÁRCIO BINS ELY",
            "partido_sigla": "PDT",
            "cargo": "presidente",
        },
        {
            "sessao_id": "83999",
            "data": "2023-03-01",
            "ordem": 2,
            "nome_encontrado": "CLÁUDIA ARAÚJO",
            "partido_sigla": "PSD",
            "cargo": "vereadora",
        },
        {
            "sessao_id": "83999",
            "data": "2023-03-01",
            "ordem": 3,
            "nome_encontrado": "ENGº COMASSETTO",
            "partido_sigla": "PT",
            "cargo": "vereador",
        },
    ]


def test_parse_anais_handles_leading_annotation_before_party() -> None:
    """Annotations such as (Requerimento) before (PARTY) do not leak into partido_sigla."""
    text = (
        "ATA DA 29ª SESSÃO ORDINÁRIA DA 2ª SESSÃO LEGISLATIVA ORDINÁRIA DA XIX LEGISLATURA.\n"
        "No dia 27 de maio de 2026, reuniu-se...\n"
        "Vereador Roberto Robaina (Requerimento) (PSOL): Sr. Presidente, peço a palavra.\n"
    )
    rows = anais_pdf.parse_text(
        text,
        source_url="https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/84685/1.pdf",
    )
    assert rows == [
        {
            "sessao_id": "84685",
            "data": "2026-05-27",
            "ordem": 1,
            "nome_encontrado": "Roberto Robaina",
            "partido_sigla": "PSOL",
            "cargo": "vereador",
        }
    ]


def test_parse_anais_raises_on_scanned_pdf_without_text_layer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Scanned PDFs with empty extracted text raise ValueError instead of silent success."""
    monkeypatch.setattr(anais_pdf, "extract_pdf_text", _raise_no_text)
    with pytest.raises(ValueError, match="no extractable text layer"):
        anais_pdf.parse_anais(
            b"%PDF-scanned",
            source_url="https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/83197/1.pdf",
        )


def _raise_no_text(_raw: bytes) -> str:
    raise ValueError("PDF has no extractable text layer")
