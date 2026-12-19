"""Tests for the plenary session minutes (ata_pdf) parser."""

import json
from datetime import date
from pathlib import Path

import pytest

from cmpa.parsers import ata_pdf

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "sessoes"


@pytest.mark.parametrize(
    "filename",
    [
        "ata_83461_2021.pdf",
        "ata_84176_2024.pdf",
        "ata_84398_2024.pdf",
        "ata_84421_2025.pdf",
        "ata_84705_2026.pdf",
    ],
)
def test_parse_real_atas_across_years_matches_expected(filename: str) -> None:
    """Real ata PDFs from 2021, 2024, 2025, and 2026 match expected_atas.json."""
    expected_all = json.loads((FIXTURES_DIR / "expected_atas.json").read_text(encoding="utf-8"))
    expected = expected_all[filename]

    raw = (FIXTURES_DIR / filename).read_bytes()
    sessao_id = expected["sessao"]["sessao_id"]
    source_url = f"https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/{sessao_id}/sample.pdf"

    result = ata_pdf.parse_ata(raw, source_url=source_url)
    assert result.sessao == expected["sessao"]
    assert result.presencas == expected["presencas"]

    flat = ata_pdf.parse(raw, source_url=source_url)
    assert flat[0] == {"entity": "sessao", **expected["sessao"]}
    assert flat[1:] == [{"entity": "presenca_bruta", **row} for row in expected["presencas"]]


def test_parse_real_ata_preserves_mandato_coletivo_and_abbreviations() -> None:
    """2024 fixture keeps 'Giovani Culau e Coletivo' intact and does not stop at 'Prof.'."""
    raw = (FIXTURES_DIR / "ata_84398_2024.pdf").read_bytes()
    result = ata_pdf.parse_ata(
        raw,
        source_url="https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/84398/1742222446.pdf",
    )

    names = [row["nome_encontrado"] for row in result.presencas]
    assert "Giovani Culau e Coletivo" in names
    assert "Giovani Culau" not in names
    assert "Coletivo" not in names
    assert "Engº Comassetto" in names
    assert "Prof. Alex Fraga" in names
    assert names[-1] == "Roberto Robaina"
    assert len(names) == 33


def test_split_name_list_protects_collective_mandates_in_any_position() -> None:
    """split_name_list never splits 'e Coletivo' or 'e Mandato Coletivo' across positions."""
    assert ata_pdf.split_name_list("Giovani Culau e Coletivo, Jonas Reis e Pedro Ruas") == [
        "Giovani Culau e Coletivo",
        "Jonas Reis",
        "Pedro Ruas",
    ]

    assert ata_pdf.split_name_list("Adeli Sell, Giovani Culau e Coletivo e Roberto Robaina") == [
        "Adeli Sell",
        "Giovani Culau e Coletivo",
        "Roberto Robaina",
    ]

    assert ata_pdf.split_name_list("Adeli Sell e Giovani Culau e Coletivo") == [
        "Adeli Sell",
        "Giovani Culau e Coletivo",
    ]

    assert ata_pdf.split_name_list("Giovani Culau e Coletivo") == ["Giovani Culau e Coletivo"]
    assert ata_pdf.split_name_list("Bancada e Mandato Coletivo, Ana") == [
        "Bancada e Mandato Coletivo",
        "Ana",
    ]


def test_parse_ata_repairs_broken_chars_ligatures_and_hyphen_wraps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Parser recovers headers and names when PDF extraction emits U+FFFD, ligatures, or wraps."""
    corrupted_text = (
        "Av. Loureiro da Silva, 255 - Porto Alegre/RS\n"
        "ATA DA S\ufffdTIMA SESS\ufffdO ORDIN\ufffdRIA DA TERCEIRA SESS\ufffdO LEGISLATIVA\n"
        "ORDIN\ufffdRIA DA D\ufffdCIMA OITAVA LEGISLATURA, EM 1\ufffd-03-2023.\n"
        "Aos tr\ufffds dias do m\ufffds de mar\ufffdo, reuniu-se a C\ufffdmara Municipal no "
        "Plen\ufffdrio\n"
        "Ot\ufffdvio Rocha do Pal\ufffdcio Alo\ufffdsio Filho. Realizada a segunda chamada, "
        "na qual\n"
        "registraram presen\ufffda Cl\ufffdudia Ara\ufffdjo, M\ufffdrcio Bins Ely, Comandante "
        "N\ufffddia,\n"
        "Eng\ufffd Comassetto, Giovani Culau e Coletivo, Jess\ufffd Sangalli e Psic\ufffdloga\n"
        "Tanise Sabino. Ainda, durante a Sess\ufffdo, registraram presen\ufffda Jos\ufffd Freitas\n"
        "e Mois\ufffds Barboza. Em Vota\ufffd\ufffdo, a Mesa aﬁrmou o ﬂuxo e o Presidente "
        "afastou-\n"
        "se do cargo por moti-\nvo regimental e non-breaking\u2011hyphen.\n"
    )
    monkeypatch.setattr(ata_pdf, "extract_pdf_text", lambda _raw: corrupted_text)

    result = ata_pdf.parse_ata(
        b"%PDF-mock",
        source_url="https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/83999/1234.pdf",
    )

    assert result.sessao == {
        "sessao_id": "83999",
        "numero": 7,
        "tipo": "ordinaria",
        "data": "2023-03-01",
        "sessao_legislativa": 3,
        "sessao_legislativa_tipo": "ordinaria",
        "legislatura": 18,
        "declaratoria": False,
        "url_relatorio_presenca": None,
    }
    assert [p["nome_encontrado"] for p in result.presencas] == [
        "Cláudia Araújo",
        "Márcio Bins Ely",
        "Comandante Nádia",
        "Engº Comassetto",
        "Giovani Culau e Coletivo",
        "Jessé Sangalli",
        "Psicóloga Tanise Sabino",
        "José Freitas",
        "Moisés Barboza",
    ]

    normalized = ata_pdf.normalize_text(corrupted_text)
    assert "\ufffd" not in normalized
    assert "afirmou o fluxo" in normalized
    assert "afastou-se" in normalized
    assert "motivo regimental" in normalized
    assert "non-breaking-hyphen" in normalized


def test_parse_text_handles_instalacao_solene_and_ordinals_above_100() -> None:
    """Parser handles Sessão de Instalação (1º-01-2025) and ordinals > 100 (116ª)."""
    instalacao = (
        "ATA DA SESSÃO DE INSTALAÇÃO DA DÉCIMA NONA LEGISLATURA, EM 1º-01-2025.\n"
        "Ao primeiro dia do mês de janeiro do ano de dois mil e vinte e cinco..."
    )
    res_inst = ata_pdf.parse_text(
        instalacao,
        source_url="https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/84406/1742231370.pdf",
    )
    assert res_inst.sessao == {
        "sessao_id": "84406",
        "numero": None,
        "tipo": "instalacao",
        "data": "2025-01-01",
        "sessao_legislativa": None,
        "sessao_legislativa_tipo": None,
        "legislatura": 19,
        "declaratoria": False,
        "url_relatorio_presenca": None,
    }
    assert res_inst.presencas == []

    ordinaria_116 = (
        "ATA DA CENTÉSIMA DÉCIMA SEXTA SESSÃO ORDINÁRIA DA PRIMEIRA SESSÃO LEGISLATIVA "
        "ORDINÁRIA DA DÉCIMA NONA LEGISLATURA, EM 08-12-2025.\n"
        "Aos oito dias do mês de dezembro..."
    )
    res_116 = ata_pdf.parse_text(
        ordinaria_116,
        source_url="https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/84608/1780429087.pdf",
    )
    assert res_116.sessao["numero"] == 116
    assert res_116.sessao["data"] == "2025-12-08"
    assert res_116.sessao["legislatura"] == 19


@pytest.mark.parametrize("written", ["EM 25-6-2025\n", "EM 25-6--2025. ", "EM 25-6-2025. "])
def test_parse_header_accepts_typos_around_the_date(written: str) -> None:
    """Session 84495 has no period after the date; session 84593 has a doubled hyphen."""
    header = ata_pdf.parse_header(
        "ATA DECLARATÓRIA DA DÉCIMA SÉTIMA SESSÃO EXTRAORDINÁRIA DA PRIMEIRA SESSÃO "
        f"LEGISLATIVA\nORDINÁRIA DA DÉCIMA NONA LEGISLATURA, {written}Aos vinte e cinco dias"
    )
    assert header["data"] == date(2025, 6, 25)
    assert header["numero"] == 17
    assert header["declaratoria"] is True


def test_parse_ata_raises_on_scanned_pdf_without_text_layer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Scanned PDFs with empty extracted text raise ValueError instead of silent success."""
    monkeypatch.setattr(ata_pdf, "extract_pdf_text", _raise_no_text)
    with pytest.raises(ValueError, match="no extractable text layer"):
        ata_pdf.parse_ata(
            b"%PDF-scanned",
            source_url="https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/83197/1.pdf",
        )


def _raise_no_text(_raw: bytes) -> str:
    raise ValueError("PDF has no extractable text layer")
