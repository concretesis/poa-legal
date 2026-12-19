"""Parser for CMPA councilor (vereadores) HTML pages."""

from __future__ import annotations

import re
import unicodedata
from typing import Any
from urllib.parse import urljoin, urlparse

import pyarrow as pa
from selectolax.lexbor import LexborHTMLParser, LexborNode

PARSER_VERSION = "1.0.0"
BASE_URL = "https://www.camarapoa.rs.gov.br"

_UUID_SUFFIX_RE = re.compile(
    r"-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)
_NAME_PARTY_RE = re.compile(r"^(?P<nome>.+?)\s*\((?P<partido>[^)]+)\)\s*$")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

VEREADOR_SNAPSHOT_SCHEMA = pa.schema(
    [
        pa.field("vereador_id", pa.string(), nullable=False),
        pa.field("nome_parlamentar", pa.string(), nullable=False),
        pa.field("nome_civil", pa.string(), nullable=True),
        pa.field("partido_sigla", pa.string(), nullable=False),
        pa.field("partido_nome", pa.string(), nullable=True),
        pa.field("situacao", pa.string(), nullable=True),
        pa.field("substituindo", pa.string(), nullable=True),
        pa.field("mandato_coletivo", pa.bool_(), nullable=False),
        pa.field("url_perfil", pa.string(), nullable=True),
        pa.field("url_foto", pa.string(), nullable=True),
        pa.field("email", pa.string(), nullable=True),
        pa.field("telefones", pa.string(), nullable=True),
        pa.field("origem_html", pa.string(), nullable=False),
        pa.field("coletado_em", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("_raw_sha256", pa.string(), nullable=False),
        pa.field("_source_url", pa.string(), nullable=False),
        pa.field("_parser_version", pa.string(), nullable=False),
        pa.field("_extracted_at", pa.timestamp("us", tz="UTC"), nullable=False),
    ]
)


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())


def _slugify(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text)
    ascii_only = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    slug = _NON_ALNUM_RE.sub("-", ascii_only.lower()).strip("-")
    return slug


def extract_vereador_id(url_or_href: str | None, fallback_name: str) -> str:
    """Derive a stable ``vereador_id`` slug from a profile URL or fallback name."""
    if url_or_href:
        trimmed = url_or_href.strip()
        if trimmed and trimmed != "#":
            path = urlparse(trimmed).path.rstrip("/")
            if path:
                segment = path.rsplit("/", 1)[-1]
                clean = _UUID_SUFFIX_RE.sub("", segment)
                if clean:
                    return clean
    return _slugify(fallback_name)


def _parse_name_and_party(text: str) -> tuple[str, str]:
    cleaned = _collapse_ws(text)
    match = _NAME_PARTY_RE.match(cleaned)
    if not match:
        raise ValueError(f"Expected 'Name (PARTY)' format, got: {cleaned!r}")
    return _collapse_ws(match.group("nome")), _collapse_ws(match.group("partido"))


def _resolve_url(href_or_src: str | None, *, base_url: str = BASE_URL) -> str | None:
    if not href_or_src:
        return None
    cleaned = href_or_src.strip()
    if not cleaned or cleaned == "#":
        return None
    return urljoin(base_url, cleaned)


def extract_profile_urls(raw: bytes, *, base_url: str = BASE_URL) -> list[str]:
    """Extract deduplicated profile URLs from the councilors listing HTML."""
    tree = LexborHTMLParser(raw.decode("utf-8", errors="replace"))
    urls: list[str] = []
    seen: set[str] = set()
    selector = "ul#titulares > li.column.vereador > a, ul#suplentes > li.column.vereador > a"
    for anchor in tree.css(selector):
        resolved = _resolve_url(anchor.attributes.get("href"), base_url=base_url)
        if resolved and resolved not in seen:
            seen.add(resolved)
            urls.append(resolved)
    return urls


def extract_og_url(raw: bytes) -> str | None:
    """Extract ``meta[property='og:url']`` from an HTML document when present."""
    tree = LexborHTMLParser(raw.decode("utf-8", errors="replace"))
    meta = tree.css_first('meta[property="og:url"]')
    if meta is None:
        return None
    content = meta.attributes.get("content")
    return content.strip() if content and content.strip() else None


def _parse_listing_item(
    item: LexborNode,
    *,
    default_situacao: str,
    base_url: str,
) -> dict[str, Any]:
    anchor = item.css_first("a")
    if anchor is None:
        raise ValueError("Missing anchor element inside councilor card")

    heading = anchor.css_first("h2")
    if heading is None:
        raise ValueError("Missing <h2> inside councilor card")

    nome_parlamentar, partido_sigla = _parse_name_and_party(heading.text())
    url_perfil = _resolve_url(anchor.attributes.get("href"), base_url=base_url)
    img = anchor.css_first("img.ui.image")
    img_src = img.attributes.get("src") if img is not None else None
    url_foto = _resolve_url(img_src, base_url=base_url)

    badge = anchor.css_first("span.ui.basic.red.label")
    situacao = default_situacao
    substituindo: str | None = None
    if badge is not None:
        badge_text = _collapse_ws(badge.text())
        if default_situacao == "titular":
            situacao = "suplente_em_exercicio"
        if badge_text.lower().startswith("substituindo "):
            substituindo = badge_text[len("Substituindo ") :].strip() or None
        else:
            substituindo = badge_text or None

    return {
        "vereador_id": extract_vereador_id(url_perfil, nome_parlamentar),
        "nome_parlamentar": nome_parlamentar,
        "nome_civil": None,
        "partido_sigla": partido_sigla,
        "partido_nome": None,
        "situacao": situacao,
        "substituindo": substituindo,
        "mandato_coletivo": "coletivo" in nome_parlamentar.lower(),
        "url_perfil": url_perfil,
        "url_foto": url_foto,
        "email": None,
        "telefones": None,
        "origem_html": "listagem",
    }


def _parse_listing(tree: LexborHTMLParser, *, base_url: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for item in tree.css("ul#titulares > li.column.vereador"):
        records.append(_parse_listing_item(item, default_situacao="titular", base_url=base_url))
    for item in tree.css("ul#suplentes > li.column.vereador"):
        records.append(_parse_listing_item(item, default_situacao="licenciado", base_url=base_url))
    return records


def _parse_profile(
    tree: LexborHTMLParser,
    *,
    source_url: str,
    base_url: str,
) -> list[dict[str, Any]]:
    heading = tree.css_first("article header h1.ui.header")
    if heading is None:
        raise ValueError(f"Missing profile <h1> header for {source_url}")

    nome_parlamentar, partido_sigla = _parse_name_and_party(heading.text())

    dl = tree.css_first("article dl.dados")
    if dl is None:
        raise ValueError(f"Missing profile <dl class='dados'> for {source_url}")

    fields: dict[str, LexborNode] = {}
    current_key: str | None = None
    for child in dl.iter():
        if child.tag == "dt":
            current_key = _collapse_ws(child.text()).rstrip(":").lower()
        elif child.tag == "dd" and current_key is not None:
            fields[current_key] = child
            current_key = None

    nome_civil: str | None = None
    if "nome" in fields:
        nome_civil = _collapse_ws(fields["nome"].text()) or None

    partido_nome: str | None = None
    if "partido" in fields:
        partido_nome = _collapse_ws(fields["partido"].text()) or None

    email: str | None = None
    if "email" in fields:
        mailto = fields["email"].css_first('a[href^="mailto:"]')
        email_text = mailto.text() if mailto is not None else fields["email"].text()
        email = _collapse_ws(email_text) or None

    telefones: str | None = None
    if "telefones" in fields:
        telefones = _collapse_ws(fields["telefones"].text()) or None

    profile_tab = tree.css_first('div[data-tab="aba-perfil"]')
    img = profile_tab.css_first("img.ui.left.floated.image") if profile_tab is not None else None
    img_src = img.attributes.get("src") if img is not None else None
    url_foto = _resolve_url(img_src, base_url=base_url)

    bio_text = _collapse_ws(profile_tab.text()).lower() if profile_tab is not None else ""
    mandato_coletivo = "coletivo" in nome_parlamentar.lower() or "mandato coletivo" in bio_text

    return [
        {
            "vereador_id": extract_vereador_id(source_url, nome_parlamentar),
            "nome_parlamentar": nome_parlamentar,
            "nome_civil": nome_civil,
            "partido_sigla": partido_sigla,
            "partido_nome": partido_nome,
            "situacao": None,
            "substituindo": None,
            "mandato_coletivo": mandato_coletivo,
            "url_perfil": source_url,
            "url_foto": url_foto,
            "email": email,
            "telefones": telefones,
            "origem_html": "perfil",
        }
    ]


def parse(raw: bytes, *, source_url: str) -> list[dict[str, Any]]:
    """Parse raw councilor HTML (listing or individual profile) into structured records."""
    tree = LexborHTMLParser(raw.decode("utf-8", errors="replace"))
    parsed_source = urlparse(source_url)
    base_url = (
        f"{parsed_source.scheme}://{parsed_source.netloc}"
        if parsed_source.scheme and parsed_source.netloc
        else BASE_URL
    )

    if tree.css_first("ul#titulares") is not None:
        return _parse_listing(tree, base_url=base_url)

    if tree.css_first("article dl.dados") is not None:
        return _parse_profile(tree, source_url=source_url, base_url=base_url)

    raise ValueError(f"Unrecognized vereadores HTML format for {source_url}")
