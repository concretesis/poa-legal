"""Offline tests for the monthly attendance reports. Fictitious names and figures only."""

from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

import httpx
import pyarrow.parquet as pq
import pytest
from tenacity import wait_none

from cmpa.http import HttpClient
from cmpa.manifest import Manifest
from cmpa.parsers.efetividade_pdf import (
    PARSER_VERSION,
    EfetividadeParseError,
    parse_amendment,
    parse_days,
    parse_listing,
    parse_report,
)
from cmpa.sources.efetividade import SOURCE_NAME, extract_efetividade, ingest_efetividade
from cmpa.storage import LocalStorage

Page = list[tuple[str, list[list[str]]]]

TITULAR_HEADER = [
    ["Tabela I", "Afastamentos", "", "", "Faltas em Sessões", "", "Faltas em Reuniões", ""],
    [
        "Vereador",
        "Licenças Remuneradas",
        "Licenças Não Remuneradas",
        "Representação Externa",
        "Sessões Ordinárias",
        "Sessões Extraordinárias",
        "Reuniões Ordinárias",
        "Reuniões Extraordinárias",
    ],
]
SUPLENTE_HEADER = [
    ["Tabela II", "Dados", "", "", "Faltas em Sessões", "", "Faltas em Reuniões", ""],
    [
        "Suplente",
        "Vereador substituído",
        "Período",
        "Observações",
        "Sessões Ordinárias",
        "Sessões Extraordinárias",
        "Reuniões Ordinárias",
        "Reuniões Extraordinárias",
    ],
]
SESSOES = [
    ["Tabela III", "Quantidade", "Dias do mês", "Observações"],
    ["Sessões Ordinárias", "Três", "02, 04 e 09", ""],
    ["Sessões Extraordinárias", "Três", "04 (duas) e 11", ""],
    ["Sessões Solenes", "Uma", "05", ""],
]


def _pdf(pages: list[list[list[list[str]]]], footer: str = "") -> bytes:
    """Build a PDF with ruled tables, plus a Helvetica footer printed over the last row.

    Rows with a single column become plain text, without rules, like the notes of the report.
    """

    def text(font: str, size: int, x: float, y: float, value: str) -> str:
        escaped = value.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        return f"BT /{font} {size} Tf {x} {y} Td ({escaped}) Tj ET"

    streams: list[bytes] = []
    for tables in pages:
        ops: list[str] = []
        top = 780.0
        for rows in tables:
            width = 1120 / len(rows[0])
            ruled = len(rows[0]) > 1
            for row_index in range(len(rows) + 1 if ruled else 0):
                y = top - 20 * row_index
                ops.append(f"20 {y} m 1140 {y} l S")
            for column in range(len(rows[0]) + 1 if ruled else 0):
                x = 20 + width * column
                ops.append(f"{x} {top} m {x} {top - 20 * len(rows)} l S")
            for row_index, row in enumerate(rows):
                for column, cell in enumerate(row):
                    x, y = 24 + width * column, top - 20 * row_index - 14
                    ops.append(text("F1", 6, x, y, cell))
            if footer:
                ops.append(text("F2", 6, 24, top - 20 * len(rows) + 5, footer))
            top -= 20 * len(rows) + 30
        streams.append("\n".join(ops).encode("cp1252"))

    count = len(streams)
    kids = " ".join(f"{5 + 2 * i} 0 R" for i in range(count))
    font = "<< /Type /Font /Subtype /Type1 /BaseFont /{} /Encoding /WinAnsiEncoding >>"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode(),
        font.format("Times-Roman").encode(),
        font.format("Helvetica").encode(),
    ]
    for index, stream in enumerate(streams):
        objects.append(
            (
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 1160 800] "
                "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {6 + 2 * index} 0 R >>"
            ).encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))

    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref)
    return out


def _person(name: str, *columns: str) -> list[str]:
    return [name, *columns, *[""] * (7 - len(columns))]


NOTES = [
    ["*Substituindo Carla de Teste, que se encontra em LDCP desde 01/02/2026."],
    ["** Face à licença do vereador Bruno Modelo, nos dias 03 a"],
    ["05 de março de 2026, assumiu Ana Exemplo."],
]
SUPLENTES_TITLE = [["Efetividade dos Suplentes:"]]

REPORT = _pdf(
    [
        [
            [
                *TITULAR_HEADER,
                _person("Ana Exemplo*", "", "", "", "02 e 09", "04 (duas)"),
                _person("Bruno Modelo", "03 (13h) a 05"),
                _person("Carla de", "", "", "", "09"),
            ]
        ],
        [
            [_person("Teste"), _person("Davi Fictício", "", "", "02", "", "", "10")],
            NOTES,
            SUPLENTES_TITLE,
            [
                *SUPLENTE_HEADER,
                ["Edu Suplente", "Bruno Modelo", "03 e 04", "", "04", "", "", ""],
                ["", "Ana Exemplo", "11", "", "", "11", "", ""],
            ],
            SESSOES,
        ],
    ],
    footer="Relatório Mensal de Efetividade / pg. 3",
)


def _listing(*names: str) -> bytes:
    links = "".join(f'<a href="/uploads/efetividade_vereadores/{n}" >x</a>' for n in names)
    return f'<html><body><a href="/vereadores">x</a>{links}</body></html>'.encode()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", {}),
        ("--", {}),
        ("1º e 02", {1: 1, 2: 1}),
        ("03 a 06, 12 (duas) e 25****", {3: 1, 4: 1, 5: 1, 6: 1, 12: 2, 25: 1}),
        ("1º a 03", {1: 1, 2: 1, 3: 1}),
        ("24 (18h56) a 26", {24: 1, 25: 1, 26: 1}),
        ("17 (tarde), 18 (tarde) e 19", {17: 1, 18: 1, 19: 1}),
        ("02 (três)", {2: 3}),
    ],
)
def test_parse_days(text: str, expected: dict[int, int]) -> None:
    assert parse_days(text) == Counter(expected)


@pytest.mark.parametrize("text", ["sem registro", "09 a 03"])
def test_parse_days_rejects_what_it_cannot_read(text: str) -> None:
    with pytest.raises(EfetividadeParseError):
        parse_days(text)


def test_parse_report_reads_the_three_tables() -> None:
    report = parse_report(REPORT, ano=2026, mes=3)

    assert [(v["nome_encontrado"], v["suplente"]) for v in report.vereadores] == [
        ("Ana Exemplo", False),
        ("Bruno Modelo", False),
        ("Carla de Teste", False),  # split by the page break, under the footer
        ("Davi Fictício", False),
        ("Edu Suplente", True),
        ("Edu Suplente", True),
    ]
    assert [v["substituido_encontrado"] for v in report.vereadores[-2:]] == [
        "Bruno Modelo",
        "Ana Exemplo",
    ]
    found = {
        (r["nome_encontrado"], r["registro"], r["data"].day): r["quantidade"]
        for r in report.registros
    }
    assert found == {
        ("Ana Exemplo", "falta_ordinaria", 2): 1,
        ("Ana Exemplo", "falta_ordinaria", 9): 1,
        ("Ana Exemplo", "falta_extraordinaria", 4): 2,
        ("Bruno Modelo", "licenca_remunerada", 3): 1,
        ("Bruno Modelo", "licenca_remunerada", 4): 1,
        ("Bruno Modelo", "licenca_remunerada", 5): 1,
        ("Carla de Teste", "falta_ordinaria", 9): 1,
        ("Davi Fictício", "justificativa", 2): 1,
        ("Davi Fictício", "falta_comissao_ordinaria", 10): 1,
        ("Edu Suplente", "substituicao", 3): 1,
        ("Edu Suplente", "substituicao", 4): 1,
        ("Edu Suplente", "falta_ordinaria", 4): 1,
        ("Edu Suplente", "substituicao", 11): 1,
        ("Edu Suplente", "falta_extraordinaria", 11): 1,
    }
    assert [(s["tipo"], s["data"].day, s["quantidade"]) for s in report.sessoes] == [
        ("ordinaria", 2, 1),
        ("ordinaria", 4, 1),
        ("ordinaria", 9, 1),
        ("extraordinaria", 4, 2),
        ("extraordinaria", 11, 1),
    ]


def test_parse_report_keeps_the_notes_below_the_first_table() -> None:
    raw = _pdf(
        [
            [[*TITULAR_HEADER, _person("Ana Exemplo*"), _person("Bruno Modelo**")], NOTES[:2]],
            [
                NOTES[2:],
                SUPLENTES_TITLE,
                [*SUPLENTE_HEADER, ["Edu Suplente", "Bruno Modelo", "03", "", "", "", "", ""]],
                SESSOES,
                [["*DIA 09/03/2026 - REUNIÃO CONJUNTA"]],  # legend of the committees, not a note
            ],
        ],
        footer="Relatório Mensal de Efetividade / pg. 4",
    )
    assert parse_report(raw, ano=2026, mes=3).notas == [
        {
            "ano": 2026,
            "mes": 3,
            "ordem": 1,
            "marcador": "*",
            "texto": "Substituindo Carla de Teste, que se encontra em LDCP desde 01/02/2026.",
        },
        {
            "ano": 2026,
            "mes": 3,
            "ordem": 2,
            "marcador": "**",
            "texto": "Face à licença do vereador Bruno Modelo, nos dias 03 a 05 de março de 2026, "
            "assumiu Ana Exemplo.",
        },
    ]


def test_parse_report_without_the_title_that_ends_the_notes_keeps_none() -> None:
    raw = _pdf([[[*TITULAR_HEADER, _person("Ana Exemplo*")], NOTES, SESSOES]])
    assert parse_report(raw, ano=2026, mes=3).notas == []


def test_parse_report_rejects_an_absence_without_a_session() -> None:
    raw = _pdf([[[*TITULAR_HEADER, _person("Ana Exemplo", "", "", "", "03")], SESSOES]])
    with pytest.raises(EfetividadeParseError, match="absence on a day"):
        parse_report(raw, ano=2026, mes=3)


def test_parse_report_rejects_a_total_that_does_not_add_up() -> None:
    sessoes = [SESSOES[0], ["Sessões Ordinárias", "Quatro", "02, 04 e 09", ""]]
    raw = _pdf([[[*TITULAR_HEADER, _person("Ana Exemplo")], sessoes]])
    with pytest.raises(EfetividadeParseError, match="declares 4"):
        parse_report(raw, ano=2026, mes=3)


def test_parse_listing_keeps_reports_and_amendments() -> None:
    raw = _listing(
        "2026/efetividade_03_2026.pdf",
        "2026/efetividade_03_2026_adendo.pdf",
        "2024/efetividade_03_2024_adendo2.pdf",
        "2026/outro_documento.pdf",
    )
    assert [(link.ano, link.mes, link.adendo) for link in parse_listing(raw)] == [
        (2026, 3, False),
        (2026, 3, True),
        (2024, 3, True),
    ]


def _amendment_pdf() -> bytes:
    return _pdf([[[["Registra-se adendo."], ["Documento assinado eletronicamente por X"]]]])


def test_parse_amendment_drops_the_signatures() -> None:
    assert parse_amendment(_amendment_pdf()) == "Registra-se adendo."


def test_ingest_and_extract_end_to_end(tmp_path: Path) -> None:
    files = {
        "/vereadores/efetividade": _listing(
            "2026/efetividade_03_2026.pdf",
            "2026/efetividade_03_2026_adendo.pdf",
            "2026/efetividade_04_2026_adendo.pdf",  # same document, published for two months
            "2024/efetividade_03_2024.pdf",  # before the current legislature
        ),
        "/uploads/efetividade_vereadores/2026/efetividade_03_2026.pdf": REPORT,
        "/uploads/efetividade_vereadores/2026/efetividade_03_2026_adendo.pdf": _amendment_pdf(),
        "/uploads/efetividade_vereadores/2026/efetividade_04_2026_adendo.pdf": _amendment_pdf(),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\n")
        return httpx.Response(200, content=files[request.url.path])

    storage = LocalStorage(tmp_path / "data")
    with (
        Manifest(tmp_path / "manifest.duckdb") as manifest,
        HttpClient(
            user_agent="cmpa-test/0.1",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=httpx.MockTransport(handler),
            retry_wait=wait_none(),
        ) as client,
    ):
        first = ingest_efetividade(client, storage, manifest)
        assert (first.reports_discovered, first.downloaded, first.errors) == (3, 3, 0)
        second = ingest_efetividade(client, storage, manifest)
        assert (second.downloaded, second.unchanged) == (0, 3)

        extracted = extract_efetividade(storage, manifest)
        assert (extracted.extracted, extracted.adendos, extracted.errors) == (3, 2, 0)
        assert manifest.list_pending_extraction(SOURCE_NAME, PARSER_VERSION) == []

    root = tmp_path / "data/extracted/efetividade"
    assert len(list((root / "adendo").glob("*.parquet"))) == 2
    notas = pq.read_table(root / "nota").to_pylist()
    assert [(n["mes"], n["marcador"]) for n in notas] == [(3, "*"), (3, "**")]
    registros = pq.read_table(root / "registro").to_pylist()
    assert {r["data"].month for r in registros} == {3}
    assert registros[0]["data"] >= date(2026, 3, 1)
