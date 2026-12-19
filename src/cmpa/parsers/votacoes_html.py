"""Parser for the roll-call vote listing at votacoes.camarapoa.rs.gov.br/votacoes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

from selectolax.lexbor import LexborHTMLParser

_VOTACAO_HREF_RE = re.compile(r"/votacoes/(\d+)")
# Votes on a bill carry its process number; quorum checks and the like do not.
_PROPOSICAO_RE = re.compile(r"\bPROC\.\s*\d+/\d+", re.IGNORECASE)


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
