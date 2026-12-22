"""Tests for the roll-call vote parsers (listing HTML and per-vote CSV). Fictitious data only."""

from __future__ import annotations

from datetime import date, time
from pathlib import Path

import pytest

from cmpa.parsers.votacoes_csv import normalize_voto, parse_votacao_csv
from cmpa.parsers.votacoes_html import has_next_page, parse_detail, parse_listing

FIXTURES = Path(__file__).parent / "fixtures" / "votacoes"

LISTING_HTML = """
<html><body>
<div class="ui pagination secondary menu">
  <a class="next_page item" rel="next" href="/votacoes?filtro=nominais&amp;page=2">Próxima</a>
</div>
<table><tbody>
  <tr class="votacao"><td>09/12/2026</td><td>PLL 001/26 - PROC. 0001/26</td>
    <td>20</td><td>9</td><td>1</td><td>Aprovado</td>
    <td><a class="ui button" href="/votacoes/90001">Ver detalhes</a></td></tr>
  <tr class="votacao"><td>09/12/2026</td><td>Verificação de Quorum</td>
    <td>18</td><td>14</td><td>1</td><td>nao_informado</td>
    <td><a class="ui button" href="/votacoes/90002">Ver detalhes</a></td></tr>
  <tr class="votacao"><td>31/07/2026</td><td>PLE 002/26 - PROC. 0002/26 - EMENDA 01</td>
    <td>3</td><td>25</td><td>0</td><td>Rejeitado</td>
    <td><a class="ui button" href="/votacoes/90003">Ver detalhes</a></td></tr>
</tbody></table>
</body></html>
""".encode()

LAST_PAGE_HTML = """
<div class="ui pagination secondary menu">
  <a class="next_page disabled item" href="#">Próxima</a>
</div>
<table><tbody></tbody></table>
""".encode()

CSV_BYTES = (
    "﻿Vereador,Partido,Projeto: PLL 001/26 - PROC. 0001/26 - EMENDA 02 - "
    "Data de votação: 09/12/2026 - Autoria: Verª Ana Exemplo - Resultado: Aprovado - "
    "Horário de início: 18:14:57  - Horário de término: 18:17:05 - "
    "Link para projeto: http://camarapoa.rs.gov.br/processos/900001\n"
    "Ana Exemplo,PX,Sim\n"
    "Bruno Ficticio,PY,Não\n"
    "Carla Modelo,PZ,Não votou\n"
    "Davi Teste,PX,Abstenção\n"
    "Eva Amostra,PY,Representação externa\n"
).encode()


def test_parse_listing_rows() -> None:
    rows = parse_listing(LISTING_HTML)

    assert [r.votacao_id for r in rows] == [90001, 90002, 90003]
    first = rows[0]
    assert first.data == date(2026, 12, 9)
    assert first.titulo == "PLL 001/26 - PROC. 0001/26"
    assert (first.sim, first.nao, first.abstencoes) == (20, 9, 1)
    assert first.resultado == "Aprovado"
    assert first.e_proposicao is True
    assert rows[1].e_proposicao is False  # quorum checks have no bill (and no CSV)
    assert rows[2].e_proposicao is True


def test_has_next_page() -> None:
    assert has_next_page(LISTING_HTML) is True
    assert has_next_page(LAST_PAGE_HTML) is False


def test_parse_votacao_csv_header_and_votes() -> None:
    votacao, votos = parse_votacao_csv(CSV_BYTES, votacao_id=90001)

    assert votacao["votacao_id"] == 90001
    assert votacao["titulo"] == "PLL 001/26 - PROC. 0001/26 - EMENDA 02"
    assert votacao["tipo_sigla"] == "PLL"
    assert votacao["numero"] == "001/26"
    assert votacao["numero_processo"] == "0001/26"
    assert votacao["emenda"] == "EMENDA 02"
    assert votacao["data"] == date(2026, 12, 9)
    assert votacao["autoria"] == "Verª Ana Exemplo"
    assert votacao["resultado"] == "Aprovado"
    assert votacao["hora_inicio"] == time(18, 14, 57)
    assert votacao["hora_fim"] == time(18, 17, 5)
    assert votacao["processo_id"] == "900001"

    assert [v["voto"] for v in votos] == [
        "sim",
        "nao",
        "nao_votou",
        "abstencao",
        "representacao_externa",
    ]
    assert votos[0] == {
        "votacao_id": 90001,
        "ordem": 1,
        "nome_encontrado": "Ana Exemplo",
        "partido_sigla": "PX",
        "voto_original": "Sim",
        "voto": "sim",
    }


def test_parse_votacao_csv_without_emenda() -> None:
    raw = CSV_BYTES.decode("utf-8-sig").replace(" - EMENDA 02", "").encode()
    votacao, _ = parse_votacao_csv(raw, votacao_id=90001)
    assert votacao["emenda"] is None
    assert votacao["titulo"] == "PLL 001/26 - PROC. 0001/26"


def test_parse_votacao_csv_rejects_html_error_page() -> None:
    with pytest.raises(ValueError, match="CSV"):
        parse_votacao_csv(b"<!DOCTYPE html><html>500</html>", votacao_id=90002)


@pytest.mark.parametrize(
    ("original", "expected"),
    [
        ("Sim", "sim"),
        ("Não", "nao"),
        ("Abstenção", "abstencao"),
        ("Não votou", "nao_votou"),
        ("Justificado", "justificado"),
        ("Representação externa", "representacao_externa"),
        ("  Presidente  ", "presidente"),
    ],
)
def test_normalize_voto(original: str, expected: str) -> None:
    assert normalize_voto(original) == expected


@pytest.mark.parametrize(
    ("filename", "titulo", "data", "nominal", "e_proposicao"),
    [
        (
            "votacao_19076_2026_emenda.html",
            "PLL 238/25 - PROC. 0575/25 - EMENDA 03",
            date(2026, 12, 16),
            True,
            True,
        ),
        (
            "votacao_18756_2026_simbolica.html",
            "PLL 168/26 - PROC. 0268/26 - EMENDA 01",
            date(2026, 8, 12),
            False,
            True,
        ),
        (
            "votacao_19040_2026_chamada.html",
            "CHAMADA PARA ORDEM DO DIA",
            date(2026, 12, 14),
            True,
            False,
        ),
    ],
)
def test_parse_detail_of_official_pages(
    filename: str, titulo: str, data: date, nominal: bool, e_proposicao: bool
) -> None:
    detail = parse_detail((FIXTURES / filename).read_bytes())

    assert (detail.titulo, detail.data) == (titulo, data)
    assert (detail.nominal, detail.e_proposicao) == (nominal, e_proposicao)


def test_parse_detail_rejects_a_page_without_vote_data() -> None:
    with pytest.raises(ValueError, match="vote detail"):
        parse_detail(b"<html><body>Erro</body></html>")
