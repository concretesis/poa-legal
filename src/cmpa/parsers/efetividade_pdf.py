"""Parser for the monthly attendance reports ("Relatório Mensal de Efetividade dos Vereadores")."""

from __future__ import annotations

import calendar
import io
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pdfplumber
import pyarrow as pa
from selectolax.lexbor import LexborHTMLParser

PARSER_VERSION = "1.1.0"

_LINEAGE_FIELDS = [
    ("_raw_sha256", pa.string()),
    ("_source_url", pa.string()),
    ("_parser_version", pa.string()),
    ("_extracted_at", pa.timestamp("us", tz="UTC")),
]

# One row per person listed in a month, including those with a clean record.
VEREADOR_SCHEMA = pa.schema(
    [
        ("ano", pa.int32()),
        ("mes", pa.int32()),
        ("ordem", pa.int32()),
        ("nome_encontrado", pa.string()),
        ("suplente", pa.bool_()),
        ("substituido_encontrado", pa.string()),
        *_LINEAGE_FIELDS,
    ]
)

# One row per person, day and kind of record (leave, justification, absence, substitution).
REGISTRO_SCHEMA = pa.schema(
    [
        ("ano", pa.int32()),
        ("mes", pa.int32()),
        ("ordem", pa.int32()),
        ("nome_encontrado", pa.string()),
        ("registro", pa.string()),
        ("data", pa.date32()),
        ("quantidade", pa.int32()),
        *_LINEAGE_FIELDS,
    ]
)

SESSAO_SCHEMA = pa.schema(
    [
        ("ano", pa.int32()),
        ("mes", pa.int32()),
        ("tipo", pa.string()),
        ("data", pa.date32()),
        ("quantidade", pa.int32()),
        *_LINEAGE_FIELDS,
    ]
)

ADENDO_SCHEMA = pa.schema(
    [
        ("ano", pa.int32()),
        ("mes", pa.int32()),
        ("texto", pa.string()),
        *_LINEAGE_FIELDS,
    ]
)

# One row per note printed below table I, the only place that tells why a seat changed hands.
NOTA_SCHEMA = pa.schema(
    [
        ("ano", pa.int32()),
        ("mes", pa.int32()),
        ("ordem", pa.int32()),
        ("marcador", pa.string()),
        ("texto", pa.string()),
        *_LINEAGE_FIELDS,
    ]
)

_REPORT_HREF_RE = re.compile(
    r"/uploads/efetividade_vereadores/\d{4}/efetividade_(\d{2})_(\d{4})(_adendo\d*)?\.pdf$"
)

_NOTES_END = "Efetividade dos Suplentes"
_NOTE_RE = re.compile(r"\s*(\*+)\s*([^\W\d_].*)")

_ABSENCE_COLUMNS = (
    "falta_ordinaria",
    "falta_extraordinaria",
    "falta_comissao_ordinaria",
    "falta_comissao_extraordinaria",
)
_TITULAR_COLUMNS = (
    "licenca_remunerada",
    "licenca_nao_remunerada",
    "justificativa",
    *_ABSENCE_COLUMNS,
)

_QUANTITY_WORDS = {
    "uma": 1,
    "um": 1,
    "duas": 2,
    "dois": 2,
    "tres": 3,
    "quatro": 4,
    "cinco": 5,
    "seis": 6,
    "sete": 7,
    "oito": 8,
    "nove": 9,
    "dez": 10,
    "onze": 11,
    "doze": 12,
    "treze": 13,
    "quatorze": 14,
    "catorze": 14,
    "quinze": 15,
}

# Days repeated on purpose: "08 (duas)" means two sessions were missed on the 8th.
_DAY_RE = re.compile(r"(\d{1,2})\s*o?(?:\s*\((\w+)\))?")
_DAY_RANGE_RE = re.compile(r"(\d{1,2})\s*o?\s*a\s*(\d{1,2})\s*o?")


class EfetividadeParseError(ValueError):
    """The report does not match the expected layout or contradicts itself."""


@dataclass(frozen=True, slots=True)
class ReportLink:
    """One PDF linked from the report index page."""

    ano: int
    mes: int
    adendo: bool
    path: str


@dataclass(slots=True)
class EfetividadeReport:
    """Structured contents of one monthly report."""

    vereadores: list[dict[str, Any]] = field(default_factory=list)
    registros: list[dict[str, Any]] = field(default_factory=list)
    sessoes: list[dict[str, Any]] = field(default_factory=list)
    notas: list[dict[str, Any]] = field(default_factory=list)


def parse_report_path(path: str) -> ReportLink | None:
    """Read year, month and kind from a report URL or path; ``None`` for any other file."""
    match = _REPORT_HREF_RE.search(path)
    if match is None:
        return None
    return ReportLink(
        ano=int(match.group(2)), mes=int(match.group(1)), adendo=bool(match.group(3)), path=path
    )


def parse_listing(raw: bytes) -> list[ReportLink]:
    """Return every monthly report and amendment linked from the index page."""
    tree = LexborHTMLParser(raw.decode("utf-8", errors="replace"))
    links: dict[str, ReportLink] = {}
    for anchor in tree.css("a[href]"):
        link = parse_report_path(anchor.attributes.get("href") or "")
        if link is not None:
            links[link.path] = link
    return list(links.values())


def _fold(text: str) -> str:
    """Lowercase without accents; ordinal markers become a plain ``o``."""
    folded = unicodedata.normalize("NFKD", text.replace("°", "º"))
    return folded.encode("ascii", "ignore").decode().lower()


def _clean(cell: str | None) -> str:
    return re.sub(r"\s+", " ", cell or "").strip()


def parse_days(text: str) -> Counter[int]:
    """Expand ``"03 a 06, 12 (duas) e 25"`` into a day -> number of sessions counter."""
    folded = _fold(text).replace("*", "")
    # Times and shifts, as in "24 (18h56) a 28" or "17 (tarde)", do not change the day.
    folded = re.sub(
        r"\((\w[^)]*)\)", lambda m: m.group(0) if m.group(1) in _QUANTITY_WORDS else "", folded
    )
    days: Counter[int] = Counter()
    for raw_part in re.split(r"[,;]|\be\b", folded):
        part = raw_part.strip(" .")
        if not part or set(part) <= {"-"}:
            continue
        if span := _DAY_RANGE_RE.fullmatch(part):
            first, last = int(span.group(1)), int(span.group(2))
            if first > last:
                raise EfetividadeParseError(f"inverted day range in {text!r}")
            days.update(range(first, last + 1))
        elif day := _DAY_RE.fullmatch(part):
            days[int(day.group(1))] += _QUANTITY_WORDS[day.group(2)] if day.group(2) else 1
        else:
            raise EfetividadeParseError(f"unexpected day list {text!r}")
    return days


def _without_footer(page: pdfplumber.page.Page) -> pdfplumber.page.Page:
    """Drop the SEI footer (Helvetica), printed over the last table row of the page."""
    return page.filter(
        lambda obj: obj.get("object_type") != "char" or "Helvetica" not in obj.get("fontname", "")
    )


def _header_columns(cells: list[str]) -> list[int] | None:
    """Positions of the eight real columns, or ``None`` when ``cells`` is not a header row."""
    joined = " ".join(cells)
    if "Licenças Remuneradas" not in joined and "Vereador substitu" not in joined:
        return None
    columns = [index for index, cell in enumerate(cells) if cell]
    if len(columns) != 8:
        raise EfetividadeParseError(f"expected 8 columns in the header, found {len(columns)}")
    return columns


def _report_rows(raw: bytes) -> list[tuple[str, bool, list[str]]]:
    """Return ``(table, first_row_of_page, cells)`` for tables I to III, in reading order."""
    rows: list[tuple[str, bool, list[str]]] = []
    table = ""
    width = 0
    columns: list[int] = []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for page in pdf.pages:
            for grid in _without_footer(page).extract_tables():
                continues_page = True
                for raw_cells in grid:
                    # A stray frame around the page yields one cell with the whole page text.
                    cells = [cell if len(cell) < 300 else "" for cell in map(_clean, raw_cells)]
                    joined = " ".join(cell for cell in cells if cell)
                    if title := re.search(r"\bTabela (IV|I{1,3})\b", joined):
                        table = title.group(1)
                        continues_page = False
                        continue
                    if not joined or table not in ("I", "II", "III"):
                        continue
                    if table != "III":
                        if (header := _header_columns(cells)) is not None:
                            width, columns = len(cells), header
                            continues_page = False
                            continue
                        if len(cells) != width:
                            raise EfetividadeParseError(f"table {table} changed width: {cells}")
                        cells = [cells[index] for index in columns]
                    rows.append((table, continues_page, cells))
                    continues_page = False
    return rows


def _report_notes(raw: bytes) -> list[tuple[str, str]]:
    """Return ``(marker, text)`` for the notes between table I and the title of table II.

    Without that title there is no telling where the notes end, so none is returned; the dbt
    test ``assert_efetividade_notas_revisadas`` warns about a report without notes.
    """
    notes: list[tuple[str, str]] = []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for page in pdf.pages:
            for line in (_without_footer(page).extract_text() or "").splitlines():
                if _NOTES_END in line:
                    return [(marker, _clean(text)) for marker, text in notes]
                if start := _NOTE_RE.match(line):
                    notes.append((start.group(1), start.group(2)))
                elif notes:
                    marker, text = notes[-1]
                    notes[-1] = (marker, f"{text} {line}")
    return []


def _is_name_tail(previous: str, current: str) -> bool:
    """True when a page break split one name in two, as in "Juliana de" / "Souza"."""
    return len(current.split()) == 1 or len(previous.split()) == 1


def _join_split_rows(rows: list[tuple[str, bool, list[str]]]) -> list[tuple[str, list[str]]]:
    """Put back together the rows that a page break cut in two."""
    joined: list[tuple[str, list[str]]] = []
    for table, continues_page, cells in rows:
        if joined and continues_page and table != "III" and joined[-1][0] == table:
            previous = joined[-1][1]
            if not cells[0] or _is_name_tail(previous[0], cells[0]):
                pairs = zip(previous, cells, strict=True)
                joined[-1] = (table, [f"{a} {b}".strip() for a, b in pairs])
                continue
        joined.append((table, cells))
    return joined


def _check_consistency(report: EfetividadeReport, declared: dict[str, int]) -> None:
    """Fail on totals or dates that contradict each other, which means a misread table."""
    held: dict[tuple[str, date], int] = {}
    for sessao in report.sessoes:
        held[sessao["tipo"], sessao["data"]] = sessao["quantidade"]
    for tipo, expected in declared.items():
        found = sum(count for (kind, _), count in held.items() if kind == tipo)
        if found != expected:
            raise EfetividadeParseError(f"{tipo}: report declares {expected}, days add to {found}")
    for registro in report.registros:
        tipo = {"falta_ordinaria": "ordinaria", "falta_extraordinaria": "extraordinaria"}.get(
            registro["registro"]
        )
        if tipo and registro["quantidade"] > held.get((tipo, registro["data"]), 0):
            raise EfetividadeParseError(
                f"absence on a day without that many {tipo} sessions: {registro['data']}"
            )


def parse_report(raw: bytes, *, ano: int, mes: int) -> EfetividadeReport:
    """Parse one monthly report into people, their records, the sessions held and the notes."""
    report = EfetividadeReport()
    declared: dict[str, int] = {}
    last_day = calendar.monthrange(ano, mes)[1]
    suplente = ""

    def add_days(target: list[dict[str, Any]], base: dict[str, Any], text: str) -> None:
        for day, count in sorted(parse_days(text).items()):
            if not 1 <= day <= last_day:
                raise EfetividadeParseError(f"day {day} does not exist in {mes:02d}/{ano}")
            target.append(
                {
                    "ano": ano,
                    "mes": mes,
                    **base,
                    "data": date(ano, mes, day),
                    "quantidade": count,
                }
            )

    for table, cells in _join_split_rows(_report_rows(raw)):
        if table == "III":
            label = _fold(cells[0])
            tipo = "extraordinaria" if "extraordinaria" in label else "ordinaria"
            if "ordinaria" not in label:
                continue  # solemn sessions do not count towards attendance
            declared[tipo] = _QUANTITY_WORDS.get(_fold(cells[1]), 0)
            add_days(report.sessoes, {"tipo": tipo}, cells[2])
            continue

        ordem = len(report.vereadores) + 1
        nome = cells[0].replace("*", "").strip()
        if table == "I":
            substituido = None
            columns = dict(zip(_TITULAR_COLUMNS, cells[1:], strict=True))
        else:
            # A blank name means the same substitute, now standing in for someone else.
            suplente = nome = nome or suplente
            substituido = cells[1].replace("*", "").strip()
            columns = {
                "substituicao": cells[2],
                **dict(zip(_ABSENCE_COLUMNS, cells[4:], strict=True)),
            }
        report.vereadores.append(
            {
                "ano": ano,
                "mes": mes,
                "ordem": ordem,
                "nome_encontrado": nome,
                "suplente": table == "II",
                "substituido_encontrado": substituido,
            }
        )
        for registro, text in columns.items():
            base = {"ordem": ordem, "nome_encontrado": nome, "registro": registro}
            add_days(report.registros, base, text)

    if not report.vereadores or "ordinaria" not in declared:
        raise EfetividadeParseError("report tables not found")
    _check_consistency(report, declared)
    report.notas.extend(
        {"ano": ano, "mes": mes, "ordem": ordem, "marcador": marcador, "texto": texto}
        for ordem, (marcador, texto) in enumerate(_report_notes(raw), start=1)
    )
    return report


def parse_amendment(raw: bytes) -> str:
    """Return the text of an amendment, without the signature block."""
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        text = _clean(" ".join(page.extract_text() or "" for page in pdf.pages))
    body = text.split("Documento assinado eletronicamente")[0].strip()
    if not body:
        raise EfetividadeParseError("amendment without text")
    return body
