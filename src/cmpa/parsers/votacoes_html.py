"""Parsers for the roll-call vote listing and vote pages at votacoes.camarapoa.rs.gov.br."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

from selectolax.lexbor import LexborHTMLParser

_VOTACAO_HREF_RE = re.compile(r"/votacoes/(\d+)")
# Votes on a bill carry its process number; quorum checks and the like do not.
_PROPOSICAO_RE = re.compile(r"\bPROC\.\s*\d+/\d+", re.IGNORECASE)
_DATE_RE = re.compile(r"\d{2}/\d{2}/\d{4}")


@dataclass(frozen=True, slots=True)
class ListingRow:
    """One row of the roll-call vote listing."""

    votacao_id: int
    data: date
    titulo: str
    sim: int
    nao: int
    abstencoes: int
    resultado: str

    @property
    def e_proposicao(self) -> bool:
        """True when the vote is on a bill or amendment (only those have a CSV export)."""
        return bool(_PROPOSICAO_RE.search(self.titulo))


@dataclass(frozen=True, slots=True)
class VoteDetail:
    """What the page of a single vote says about it."""

    data: date
    titulo: str
    nominal: bool

    @property
    def e_proposicao(self) -> bool:
        """True when the vote is on a bill or amendment."""
        return bool(_PROPOSICAO_RE.search(self.titulo))


def _to_int(text: str) -> int:
    digits = re.sub(r"\D", "", text)
    return int(digits) if digits else 0


def parse_listing(raw: bytes) -> list[ListingRow]:
    """Return the vote rows of one listing page, in page order (newest first)."""
    tree = LexborHTMLParser(raw.decode("utf-8", errors="replace"))
    rows: list[ListingRow] = []
    for tr in tree.css("tr.votacao"):
        cells = [td.text(strip=True) for td in tr.css("td")]
        link = tr.css_first("a[href]")
        match = _VOTACAO_HREF_RE.search(link.attributes.get("href") or "") if link else None
        if match is None or len(cells) < 6:
            continue
        rows.append(
            ListingRow(
                votacao_id=int(match.group(1)),
                data=datetime.strptime(cells[0], "%d/%m/%Y").date(),
                titulo=re.sub(r"\s+", " ", cells[1]).strip(),
                sim=_to_int(cells[2]),
                nao=_to_int(cells[3]),
                abstencoes=_to_int(cells[4]),
                resultado=cells[5],
            )
        )
    return rows


def has_next_page(raw: bytes) -> bool:
    """True when the pagination has an enabled "next page" link."""
    tree = LexborHTMLParser(raw.decode("utf-8", errors="replace"))
    node = tree.css_first("a.next_page")
    if node is None:
        return False
    classes = (node.attributes.get("class") or "").split()
    return "disabled" not in classes and (node.attributes.get("href") or "#") != "#"


def parse_detail(raw: bytes) -> VoteDetail:
    """Return the date, title and type of a vote from its own page."""
    tree = LexborHTMLParser(raw.decode("utf-8", errors="replace"))
    fields = {
        dt.text(strip=True): re.sub(r"\s+", " ", dd.text()).strip()
        for dt, dd in zip(tree.css("dl.dados dt"), tree.css("dl.dados dd"), strict=False)
    }
    date_match = _DATE_RE.search(fields.get("Sessão", ""))
    titulo = fields.get("Proposição")
    tipo = fields.get("Tipo de votação")
    if date_match is None or not titulo or not tipo:
        raise ValueError("Page has no vote detail")
    return VoteDetail(
        data=datetime.strptime(date_match.group(), "%d/%m/%Y").date(),
        titulo=titulo,
        nominal=tipo.lower().startswith("nominal"),
    )
