"""Parser for CMPA plenary session minutes (atas) PDFs."""

from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from typing import Any

import pdfplumber
import pyarrow as pa

PARSER_VERSION = "1.0.0"

SESSAO_SCHEMA = pa.schema(
    [
        pa.field("sessao_id", pa.string(), nullable=False),
        pa.field("numero", pa.int32(), nullable=True),
        pa.field("tipo", pa.string(), nullable=False),
        pa.field("data", pa.date32(), nullable=False),
        pa.field("sessao_legislativa", pa.int32(), nullable=True),
        pa.field("sessao_legislativa_tipo", pa.string(), nullable=True),
        pa.field("legislatura", pa.int32(), nullable=False),
        pa.field("declaratoria", pa.bool_(), nullable=False),
        pa.field("url_relatorio_presenca", pa.string(), nullable=True),
        pa.field("_raw_sha256", pa.string(), nullable=False),
        pa.field("_source_url", pa.string(), nullable=False),
        pa.field("_parser_version", pa.string(), nullable=False),
        pa.field("_extracted_at", pa.timestamp("us", tz="UTC"), nullable=False),
    ]
)

PRESENCA_BRUTA_SCHEMA = pa.schema(
    [
        pa.field("sessao_id", pa.string(), nullable=False),
        pa.field("nome_encontrado", pa.string(), nullable=False),
        pa.field("ordem", pa.int32(), nullable=False),
        pa.field("momento", pa.string(), nullable=False),
        pa.field("_raw_sha256", pa.string(), nullable=False),
        pa.field("_source_url", pa.string(), nullable=False),
        pa.field("_parser_version", pa.string(), nullable=False),
        pa.field("_extracted_at", pa.timestamp("us", tz="UTC"), nullable=False),
    ]
)

_LIGATURES: dict[str, str] = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
}

_MOJIBAKE_MAP: dict[str, str] = {
    "Ã¡": "á",
    "Ã ": "à",
    "Ã¢": "â",
    "Ã£": "ã",
    "Ã©": "é",
    "Ãª": "ê",
    "Ã­": "í",
    "Ã³": "ó",
    "Ã´": "ô",
    "Ãµ": "õ",
    "Ãº": "ú",
    "Ã¼": "ü",
    "Ã§": "ç",
    "Ã\x81": "Á",
    "Ã\x80": "À",
    "Ã\x82": "Â",
    "Ã\x83": "Ã",
    "Ã\x89": "É",
    "Ã\x8a": "Ê",
    "Ã\x8d": "Í",
    "Ã\x93": "Ó",
    "Ã\x94": "Ô",
    "Ã\x95": "Õ",
    "Ã\x9a": "Ú",
    "Ã\x9c": "Ü",
    "Ã\x87": "Ç",
    "Âº": "º",
    "Âª": "ª",
    "Â°": "°",
}
_MOJIBAKE_DETECT_RE = re.compile(r"Ã[\x80-\xbf]|Â[ºª°]")

# Explicit substitution table for broken glyphs (\ufffd) observed in PDF text layers.
BROKEN_CHAR_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("SESS\ufffdO", "SESSÃO"),
    ("SESS\ufffdES", "SESSÕES"),
    ("sess\ufffdo", "sessão"),
    ("Sess\ufffdo", "Sessão"),
    ("sess\ufffdes", "sessões"),
    ("ORDIN\ufffdRIA", "ORDINÁRIA"),
    ("Ordin\ufffdria", "Ordinária"),
    ("ordin\ufffdria", "ordinária"),
    ("EXTRAORDIN\ufffdRIA", "EXTRAORDINÁRIA"),
    ("Extraordin\ufffdria", "Extraordinária"),
    ("extraordin\ufffdria", "extraordinária"),
    ("DECLARAT\ufffdRIA", "DECLARATÓRIA"),
    ("Declarat\ufffdria", "Declaratória"),
    ("declarat\ufffdria", "declaratória"),
    ("INSTALA\ufffd\ufffdO", "INSTALAÇÃO"),
    ("INSTALA\ufffdO", "INSTALAÇÃO"),
    ("D\ufffdCIMA", "DÉCIMA"),
    ("VIG\ufffdSIMA", "VIGÉSIMA"),
    ("TRIG\ufffdSIMA", "TRIGÉSIMA"),
    ("QUADRAG\ufffdSIMA", "QUADRAGÉSIMA"),
    ("QUINQUAG\ufffdSIMA", "QUINQUAGÉSIMA"),
    ("SEXAG\ufffdSIMA", "SEXAGÉSIMA"),
    ("SEPTUAG\ufffdSIMA", "SEPTUAGÉSIMA"),
    ("OCTOG\ufffdSIMA", "OCTOGÉSIMA"),
    ("NONAG\ufffdSIMA", "NONAGÉSIMA"),
    ("CENT\ufffdSIMA", "CENTÉSIMA"),
    ("S\ufffdTIMA", "SÉTIMA"),
    ("S\ufffdtima", "Sétima"),
    ("s\ufffdtima", "sétima"),
    ("PRESEN\ufffdA", "PRESENÇA"),
    ("presen\ufffda", "presença"),
    ("Vota\ufffd\ufffdo", "Votação"),
    ("Vota\ufffdo", "Votação"),
    ("qu\ufffdrum", "quórum"),
    ("m\ufffds", "mês"),
    ("mar\ufffdo", "março"),
    ("tr\ufffds", "três"),
    ("Tr\ufffds", "Três"),
    ("C\ufffdMARA", "CÂMARA"),
    ("C\ufffdmara", "Câmara"),
    ("Plen\ufffdrio", "Plenário"),
    ("Ot\ufffdvio", "Otávio"),
    ("Pal\ufffdcio", "Palácio"),
    ("Alo\ufffdsio", "Aloísio"),
    ("Cl\ufffdudia", "Cláudia"),
    ("Cl\ufffdudio", "Cláudio"),
    ("Ara\ufffdjo", "Araújo"),
    ("M\ufffdrcio", "Márcio"),
    ("M\ufffdnica", "Mônica"),
    ("N\ufffddia", "Nádia"),
    ("Cassi\ufffd", "Cassiá"),
    ("Jess\ufffd", "Jessé"),
    ("Jos\ufffd", "José"),
    ("Jo\ufffdo", "João"),
    ("Mois\ufffds", "Moisés"),
    ("Ros\ufffdrio", "Rosário"),
    ("Psic\ufffdloga", "Psicóloga"),
    ("D\ufffdnil", "Dênil"),
    ("Concei\ufffd\ufffdo", "Conceição"),
    ("Concei\ufffdo", "Conceição"),
    ("Eng\ufffd", "Engº"),
    ("B\ufffdrbara", "Bárbara"),
    ("L\ufffdcio", "Lúcio"),
    ("S\ufffdrgio", "Sérgio"),
    ("ALO\ufffdSIO", "ALOÍSIO"),
    ("CL\ufffdUDIA", "CLÁUDIA"),
    ("CL\ufffdUDIO", "CLÁUDIO"),
    ("ARA\ufffdJO", "ARAÚJO"),
    ("M\ufffdRCIO", "MÁRCIO"),
    ("M\ufffdNICA", "MÔNICA"),
    ("N\ufffdDIA", "NÁDIA"),
    ("CASSI\ufffd", "CASSIÁ"),
    ("JESS\ufffd", "JESSÉ"),
    ("JOS\ufffd", "JOSÉ"),
    ("JO\ufffdO", "JOÃO"),
    ("MOIS\ufffdS", "MOISÉS"),
    ("ROS\ufffdRIO", "ROSÁRIO"),
    ("PSIC\ufffdLOGA", "PSICÓLOGA"),
    ("D\ufffdNIL", "DÊNIL"),
    ("CONCEI\ufffd\ufffdO", "CONCEIÇÃO"),
    ("CONCEI\ufffdO", "CONCEIÇÃO"),
    ("ENG\ufffd", "ENGº"),
    ("B\ufffdRBARA", "BÁRBARA"),
    ("L\ufffdCIO", "LÚCIO"),
    ("S\ufffdRGIO", "SÉRGIO"),
)

_SEI_FOOTER_RE = re.compile(
    r"^(?:Anexo à ata|Ata de Sessão Plenária).*?\bSEI\b.*?/\s*pg\.\s*\d+\s*$",
    re.MULTILINE,
)
_SEI_REF_FOOTER_RE = re.compile(
    r"^Refer[êe]ncia:\s*Processo\s+n[º°].*?\bSEI\s+n[º°].*$",
    re.MULTILINE,
)

_ENCLITICS = frozenset(
    {"se", "lhe", "lhes", "me", "te", "nos", "vos", "o", "a", "os", "as", "lo", "la", "los", "las"}
)
_HYPHEN_WRAP_RE = re.compile(r"([a-zà-ÿ]+)-\n([a-zà-ÿ]+)")

_SESSAO_URL_ID_RE = re.compile(r"/sessoes_plenarias/(\d+)")
_SESSAO_FILE_ID_RE = re.compile(r"(?:ata|anais|sessao)[_-](\d+)", re.IGNORECASE)

_HEADER_CLASSIC_RE = re.compile(
    r"ATA\s+(?P<decl>DECLARAT[ÓO]RIA\s+)?DA\s+"
    r"(?P<numero>.+?)\s+SESS[ÃA]O\s+"
    r"(?P<tipo>ORDIN[ÁA]RIA|EXTRAORDIN[ÁA]RIA|SOLENE|ESPECIAL)"
    r"(?:\s+(?:H[ÍI]BRIDA|VIRTUAL|PRESENCIAL))?\s+"
    r"DA\s+(?P<sl>.+?)\s+SESS[ÃA]O\s+LEGISLATIVA\s+"
    r"(?P<sl_tipo>ORDIN[ÁA]RIA|EXTRAORDIN[ÁA]RIA)\s+"
    r"DA\s+(?P<leg>.+?)\s+LEGISLATURA,\s*EM\s+"
    r"(?P<dia>\d{1,2})[º°o]?-+(?P<mes>\d{1,2})-+(?P<ano>\d{4})\b",
    re.DOTALL,
)

_HEADER_INSTALACAO_RE = re.compile(
    r"ATA\s+DA\s+SESS[ÃA]O\s+DE\s+INSTALA[ÇC][ÃA]O\s+"
    r"DA\s+(?P<leg>.+?)\s+LEGISLATURA,\s*EM\s+"
    r"(?P<dia>\d{1,2})[º°o]?-(?P<mes>\d{1,2})-(?P<ano>\d{4})\.",
    re.DOTALL,
)

_HEADER_SEI_2026_RE = re.compile(
    r"Ata\s+(?P<decl>Declarat[óo]ria\s+)?da\s+"
    r"(?P<numero>\d+)[ªº°]?\s+Sess[ãa]o\s+"
    r"(?P<tipo>Ordin[áa]ria|Extraordin[áa]ria|Solene|Especial)\s+"
    r"da\s+(?P<sl>\d+)[ªº°]?\s+Sess[ãa]o\s+Legislativa\s+"
    r"(?P<sl_tipo>Ordin[áa]ria|Extraordin[áa]ria)\s+"
    r"da\s+(?P<leg>[IVXLCDM]+|\d+[ªº°]?)\s+Legislatura\.\s+"
    r"No\s+dia\s+(?P<dia>\d{1,2})[º°o]?\s+de\s+(?P<mes>[A-Za-zÀ-ÿ]+)\s+de\s+(?P<ano>\d{4})",
    re.DOTALL | re.IGNORECASE,
)

_RELATORIO_PRESENCA_RE = re.compile(
    r"https?://votacoes\.camarapoa\.rs\.gov\.br/assiduidades\?sessao_plenaria_id=\d+"
)

_CHAMADA_PREFIX_RE = re.compile(
    r"\bna\s+qual\s+registrar(?:am|ou)\s+presen[çc]a\s+",
    re.IGNORECASE,
)
_DURANTE_SESSAO_PREFIX_RE = re.compile(
    r"\bAinda,?\s+durante\s+a\s+[Ss]ess[ãa]o,?\s+registrar(?:am|ou)\s+presen[çc]a\s+",
)
_OPENING_END_RE = re.compile(
    r"\b(?:À\s+MESA|ORDEM\s+DO\s+DIA|Em\s+Vota[çc][ãa]o|Em\s+Discuss[ãa]o)\b"
)

_ABBREVIATIONS = frozenset(
    {
        "prof",
        "profa",
        "dr",
        "dra",
        "eng",
        "ver",
        "sr",
        "sra",
        "jr",
        "pe",
        "pr",
        "cap",
        "cel",
        "ten",
        "maj",
        "sgt",
        "del",
    }
)
_TRAILING_WORD_RE = re.compile(r"([A-Za-zÀ-ÿ]+)$")

_COLETIVO_CONJ_RE = re.compile(
    r"\be\s+(?=(?:mandato\s+)?coletiv[oa]\b)",
    re.IGNORECASE,
)
_COLETIVO_SENTINEL = "\x00E\x00"

_MESES_PT: dict[str, int] = {
    "janeiro": 1,
    "fevereiro": 2,
    "marco": 3,
    "abril": 4,
    "maio": 5,
    "junho": 6,
    "julho": 7,
    "agosto": 8,
    "setembro": 9,
    "outubro": 10,
    "novembro": 11,
    "dezembro": 12,
}

_ORDINAL_WORDS: dict[str, int] = {
    "primeiro": 1,
    "primeira": 1,
    "segundo": 2,
    "segunda": 2,
    "terceiro": 3,
    "terceira": 3,
    "quarto": 4,
    "quarta": 4,
    "quinto": 5,
    "quinta": 5,
    "sexto": 6,
    "sexta": 6,
    "setimo": 7,
    "setima": 7,
    "oitavo": 8,
    "oitava": 8,
    "nono": 9,
    "nona": 9,
    "decimo": 10,
    "decima": 10,
    "vigesimo": 20,
    "vigesima": 20,
    "trigesimo": 30,
    "trigesima": 30,
    "quadragesimo": 40,
    "quadragesima": 40,
    "quinquagesimo": 50,
    "quinquagesima": 50,
    "sexagesimo": 60,
    "sexagesima": 60,
    "septuagesimo": 70,
    "septuagesima": 70,
    "setuagesimo": 70,
    "setuagesima": 70,
    "octogesimo": 80,
    "octogesima": 80,
    "nonagesimo": 90,
    "nonagesima": 90,
    "centesimo": 100,
    "centesima": 100,
    "ducentesimo": 200,
    "ducentesima": 200,
    "trecentesimo": 300,
    "trecentesima": 300,
}

_ROMAN_VALUES: dict[str, int] = {
    "I": 1,
    "V": 5,
    "X": 10,
    "L": 50,
    "C": 100,
    "D": 500,
    "M": 1000,
}


@dataclass(frozen=True, slots=True)
class AtaParseResult:
    """Structured session metadata and attendance list extracted from a minutes PDF."""

    sessao: dict[str, Any]
    presencas: list[dict[str, Any]]


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())


def _normalize_tipo(raw_tipo: str) -> str:
    cleaned = _strip_accents(raw_tipo).lower().strip()
    if cleaned in {"ordinaria", "extraordinaria", "solene", "especial", "instalacao"}:
        return cleaned
    raise ValueError(f"Unknown session type: {raw_tipo!r}")


def extract_pdf_text(raw: bytes) -> str:
    """Extract concatenated page text from PDF bytes using ``pdfplumber``."""
    pages_text: list[str] = []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for page in pdf.pages:
            pages_text.append(page.extract_text() or "")
    combined = "\n".join(pages_text)
    if not combined.strip():
        raise ValueError("PDF has no extractable text layer")
    return combined


def normalize_text(text: str) -> str:
    """Normalize extracted PDF text, repairing ligatures, broken chars, and line breaks."""
    cleaned = unicodedata.normalize("NFC", text)
    cleaned = (
        cleaned.replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\u00a0", " ")
        .replace("\u2011", "-")
        .replace("\u00ad", "")
        .replace("\u200b", "")
        .replace("\ufeff", "")
    )
    for lig, replacement in _LIGATURES.items():
        if lig in cleaned:
            cleaned = cleaned.replace(lig, replacement)

    if _MOJIBAKE_DETECT_RE.search(cleaned):
        for broken, fixed in _MOJIBAKE_MAP.items():
            if broken in cleaned:
                cleaned = cleaned.replace(broken, fixed)

    if "\ufffd" in cleaned:
        for broken, fixed in BROKEN_CHAR_REPLACEMENTS:
            if broken in cleaned:
                cleaned = cleaned.replace(broken, fixed)
        cleaned = re.sub(r"(\d+)\ufffd-", r"\1º-", cleaned)
        cleaned = re.sub(r"(\d+)\ufffd\s+(?=[Ss]ess)", r"\1ª ", cleaned)

    cleaned = _SEI_FOOTER_RE.sub("", cleaned)
    cleaned = _SEI_REF_FOOTER_RE.sub("", cleaned)

    def _join_hyphen(match: re.Match[str]) -> str:
        left, right = match.group(1), match.group(2)
        if right in _ENCLITICS:
            return f"{left}-{right}"
        return f"{left}{right}"

    cleaned = _HYPHEN_WRAP_RE.sub(_join_hyphen, cleaned)
    return cleaned


def extract_sessao_id(source_url: str) -> str:
    """Extract the numeric ``sessao_id`` from a CMPA session URL or fixture filename."""
    match = _SESSAO_URL_ID_RE.search(source_url)
    if match:
        return match.group(1)
    file_match = _SESSAO_FILE_ID_RE.search(source_url)
    if file_match:
        return file_match.group(1)
    raise ValueError(f"Could not extract sessao_id from source_url: {source_url!r}")


def parse_pt_ordinal(text: str) -> int:
    """Parse a Portuguese ordinal (digits or words up to 399) into an integer."""
    cleaned = _collapse_ws(_strip_accents(text).lower())
    digit_match = re.fullmatch(r"(\d+)[ªº°o]?", cleaned)
    if digit_match:
        return int(digit_match.group(1))

    total = 0
    matched_any = False
    for token in cleaned.split():
        if token in {"e", "da", "de", "do"}:
            continue
        if token not in _ORDINAL_WORDS:
            raise ValueError(f"Unsupported Portuguese ordinal token {token!r} in {text!r}")
        total += _ORDINAL_WORDS[token]
        matched_any = True

    if not matched_any:
        raise ValueError(f"Empty ordinal text: {text!r}")
    return total


def parse_roman_numeral(text: str) -> int:
    """Parse an uppercase/lowercase Roman numeral string into an integer."""
    roman = text.strip().upper()
    if not roman or any(ch not in _ROMAN_VALUES for ch in roman):
        raise ValueError(f"Invalid Roman numeral: {text!r}")

    total = 0
    prev = 0
    for ch in reversed(roman):
        val = _ROMAN_VALUES[ch]
        if val < prev:
            total -= val
        else:
            total += val
            prev = val
    return total


def parse_legislatura(text: str) -> int:
    """Parse a legislature identifier in Roman numerals or Portuguese ordinals."""
    cleaned = _collapse_ws(text)
    if re.fullmatch(r"[IVXLCDM]+", cleaned, re.IGNORECASE):
        return parse_roman_numeral(cleaned)
    return parse_pt_ordinal(cleaned)


def split_name_list(raw_names: str) -> list[str]:
    """Split a Portuguese comma-and-``e`` list of names without splitting collective mandates."""
    collapsed = _collapse_ws(raw_names).strip(" .;:")
    if not collapsed:
        return []

    protected = _COLETIVO_CONJ_RE.sub(f"{_COLETIVO_SENTINEL} ", collapsed)
    segments = [seg.strip() for seg in re.split(r"\s*[,;]\s*", protected) if seg.strip()]
    if not segments:
        return []

    last_parts = [part.strip() for part in re.split(r"\s+e\s+", segments[-1]) if part.strip()]
    raw_items = [*segments[:-1], *last_parts]

    names: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        restored = item.replace(_COLETIVO_SENTINEL, "e").strip(" .,:;")
        if restored and restored not in seen:
            seen.add(restored)
            names.append(restored)
    return names


def _extract_sentence_after(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    if match is None:
        return None

    pos = match.end()
    length = len(text)
    while pos < length:
        dot_idx = text.find(".", pos)
        if dot_idx == -1:
            return text[match.end() :]

        prefix = text[match.end() : dot_idx]
        word_match = _TRAILING_WORD_RE.search(prefix)
        if word_match and word_match.group(1).lower() in _ABBREVIATIONS:
            pos = dot_idx + 1
            continue

        next_ch = text[dot_idx + 1] if dot_idx + 1 < length else ""
        if next_ch and not next_ch.isspace():
            pos = dot_idx + 1
            continue

        return prefix

    return text[match.end() :]


def parse_header(text: str) -> dict[str, Any]:
    match = _HEADER_CLASSIC_RE.search(text)
    if match:
        return {
            "numero": parse_pt_ordinal(match.group("numero")),
            "tipo": _normalize_tipo(match.group("tipo")),
            "data": date(
                int(match.group("ano")),
                int(match.group("mes")),
                int(match.group("dia")),
            ),
            "sessao_legislativa": parse_pt_ordinal(match.group("sl")),
            "sessao_legislativa_tipo": _normalize_tipo(match.group("sl_tipo")),
            "legislatura": parse_legislatura(match.group("leg")),
            "declaratoria": bool(match.group("decl")),
        }

    inst_match = _HEADER_INSTALACAO_RE.search(text)
    if inst_match:
        return {
            "numero": None,
            "tipo": "instalacao",
            "data": date(
                int(inst_match.group("ano")),
                int(inst_match.group("mes")),
                int(inst_match.group("dia")),
            ),
            "sessao_legislativa": None,
            "sessao_legislativa_tipo": None,
            "legislatura": parse_legislatura(inst_match.group("leg")),
            "declaratoria": False,
        }

    sei_match = _HEADER_SEI_2026_RE.search(text)
    if sei_match:
        mes_key = _strip_accents(sei_match.group("mes").lower())
        if mes_key not in _MESES_PT:
            raise ValueError(f"Unknown Portuguese month name: {sei_match.group('mes')!r}")
        return {
            "numero": parse_pt_ordinal(sei_match.group("numero")),
            "tipo": _normalize_tipo(sei_match.group("tipo")),
            "data": date(
                int(sei_match.group("ano")),
                _MESES_PT[mes_key],
                int(sei_match.group("dia")),
            ),
            "sessao_legislativa": parse_pt_ordinal(sei_match.group("sl")),
            "sessao_legislativa_tipo": _normalize_tipo(sei_match.group("sl_tipo")),
            "legislatura": parse_legislatura(sei_match.group("leg")),
            "declaratoria": bool(sei_match.group("decl")),
        }

    preview = _collapse_ws(text[:400])
    raise ValueError(f"Unrecognized ata header format: {preview!r}")


def parse_text(text: str, *, source_url: str) -> AtaParseResult:
    """Parse already-extracted PDF text into session metadata and attendance records."""
    normalized = normalize_text(text)
    sessao_id = extract_sessao_id(source_url)
    header = parse_header(normalized)

    declaratoria = bool(
        header["declaratoria"]
        or re.search(r"deixou\s+de\s+se\s+reunir\s+a\s+C[âa]mara\s+Municipal", normalized, re.I)
    )

    rel_match = _RELATORIO_PRESENCA_RE.search(normalized)
    url_relatorio_presenca = rel_match.group(0) if rel_match else None

    sessao = {
        "sessao_id": sessao_id,
        "numero": header["numero"],
        "tipo": header["tipo"],
        "data": header["data"].isoformat(),
        "sessao_legislativa": header["sessao_legislativa"],
        "sessao_legislativa_tipo": header["sessao_legislativa_tipo"],
        "legislatura": header["legislatura"],
        "declaratoria": declaratoria,
        "url_relatorio_presenca": url_relatorio_presenca,
    }

    presencas: list[dict[str, Any]] = []
    if not declaratoria:
        end_match = _OPENING_END_RE.search(normalized)
        opening_slice = normalized[: end_match.start()] if end_match else normalized

        chamada_raw = _extract_sentence_after(_CHAMADA_PREFIX_RE, opening_slice)
        if chamada_raw is None and end_match is not None:
            chamada_raw = _extract_sentence_after(_CHAMADA_PREFIX_RE, normalized)

        durante_raw = _extract_sentence_after(_DURANTE_SESSAO_PREFIX_RE, opening_slice)
        if durante_raw is None and end_match is not None:
            durante_raw = _extract_sentence_after(_DURANTE_SESSAO_PREFIX_RE, normalized)

        seen_names: set[str] = set()
        ordem = 1
        for momento, raw_block in (("chamada", chamada_raw), ("durante_sessao", durante_raw)):
            if not raw_block:
                continue
            for nome in split_name_list(raw_block):
                if nome in seen_names:
                    continue
                seen_names.add(nome)
                presencas.append(
                    {
                        "sessao_id": sessao_id,
                        "nome_encontrado": nome,
                        "ordem": ordem,
                        "momento": momento,
                    }
                )
                ordem += 1

    return AtaParseResult(sessao=sessao, presencas=presencas)


def parse_ata(raw: bytes, *, source_url: str) -> AtaParseResult:
    """Parse raw session minutes PDF bytes into structured header and attendance records."""
    text = extract_pdf_text(raw)
    return parse_text(text, source_url=source_url)


def parse(raw: bytes, *, source_url: str) -> list[dict[str, Any]]:
    """Parse raw session minutes PDF bytes into a flat list of tagged entity records."""
    result = parse_ata(raw, source_url=source_url)
    rows: list[dict[str, Any]] = [{"entity": "sessao", **result.sessao}]
    for presenca in result.presencas:
        rows.append({"entity": "presenca_bruta", **presenca})
    return rows
