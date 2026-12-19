"""Fuzzy name matching helpers to populate ``seed_vereador_apelidos.csv``."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import duckdb
from rapidfuzz import fuzz

_PARENS_RE = re.compile(r"\([^)]*\)")
_PREFIX_RE = re.compile(
    r"^\s*(?:(?:gabinete|gab\.?)\s+(?:(?:vereadores|vereadoras|vereadora|vereador|presidente|"
    r"vers\.?|veras\.?|ver\.?\s*[ªº]\.?|ver\.\s*a\.?|ver\.)\s+)?|"
    r"(?:vereadores|vereadoras|vereadora|vereador|presidente|"
    r"vers\.?|veras\.?|ver\.?\s*[ªº]\.?|ver\.\s*a\.?|ver\.)\s+)",
)
_WS_RE = re.compile(r"\s+")

MatchBucket = Literal["auto", "review", "unmatched"]


@dataclass(frozen=True, slots=True)
class VereadorCandidate:
    """Canonical councilor record from ``dim_vereador`` used for fuzzy name matching."""

    vereador_id: str
    nome_parlamentar: str
    nome_normalizado: str
    nome_civil: str | None = None


@dataclass(frozen=True, slots=True)
class NameMatchSuggestion:
    """Best candidate match for an unresolved normalized name."""

    nome_normalizado: str
    exemplo_nome_encontrado: str
    total_ocorrencias: int
    suggested_vereador_id: str | None
    suggested_nome_parlamentar: str | None
    score: float
    bucket: MatchBucket


def normalize_name(text: str) -> str:
    """Normalize a councilor name identically to the dbt ``normalizar_nome`` macro."""
    decomposed = unicodedata.normalize("NFD", text)
    ascii_only = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    lowered = ascii_only.lower()
    without_parens = _PARENS_RE.sub("", lowered)
    without_prefix = _PREFIX_RE.sub("", without_parens)
    return _WS_RE.sub(" ", without_prefix).strip()


def suggest_matches(
    unresolved: Sequence[Mapping[str, Any]],
    candidates: Sequence[VereadorCandidate],
    *,
    auto_threshold: float = 92.0,
    review_threshold: float = 85.0,
) -> list[NameMatchSuggestion]:
    """Rank fuzzy candidate matches for each unresolved name using ``rapidfuzz.fuzz.WRatio``."""
    if not candidates:
        return [
            NameMatchSuggestion(
                nome_normalizado=str(row["nome_normalizado"]),
                exemplo_nome_encontrado=str(row.get("exemplo_nome_encontrado") or ""),
                total_ocorrencias=int(row.get("total_ocorrencias") or 0),
                suggested_vereador_id=None,
                suggested_nome_parlamentar=None,
                score=0.0,
                bucket="unmatched",
            )
            for row in unresolved
        ]

    candidate_norms: list[tuple[VereadorCandidate, str, str | None]] = [
        (
            cand,
            normalize_name(cand.nome_normalizado),
            normalize_name(cand.nome_civil) if cand.nome_civil else None,
        )
        for cand in candidates
    ]

    suggestions: list[NameMatchSuggestion] = []
    for row in unresolved:
        norm_name = str(row["nome_normalizado"])
        best_cand: VereadorCandidate | None = None
        best_score = -1.0

        for cand, cand_norm, cand_civil_norm in candidate_norms:
            score = float(fuzz.WRatio(norm_name, cand_norm))
            if cand_civil_norm:
                score = max(score, float(fuzz.WRatio(norm_name, cand_civil_norm)))
            if score > best_score:
                best_score = score
                best_cand = cand

        rounded = round(best_score, 2)
        if best_score > auto_threshold:
            bucket: MatchBucket = "auto"
        elif best_score >= review_threshold:
            bucket = "review"
        else:
            bucket = "unmatched"

        suggestions.append(
            NameMatchSuggestion(
                nome_normalizado=norm_name,
                exemplo_nome_encontrado=str(row.get("exemplo_nome_encontrado") or norm_name),
                total_ocorrencias=int(row.get("total_ocorrencias") or 0),
                suggested_vereador_id=best_cand.vereador_id if best_cand is not None else None,
                suggested_nome_parlamentar=(
                    best_cand.nome_parlamentar if best_cand is not None else None
                ),
                score=rounded,
                bucket=bucket,
            )
        )

    return suggestions


def suggest_from_warehouse(
    warehouse_path: Path,
    *,
    auto_threshold: float = 92.0,
    review_threshold: float = 85.0,
) -> list[NameMatchSuggestion]:
    """Query ``int_nomes_nao_resolvidos`` and ``dim_vereador`` to suggest fuzzy matches."""
    with duckdb.connect(str(warehouse_path), read_only=True) as con:
        unresolved_rows = con.execute(
            """
            select
                nome_normalizado,
                exemplo_nome_encontrado,
                total_ocorrencias
            from main_intermediate.int_nomes_nao_resolvidos
            order by total_ocorrencias desc, nome_normalizado
            """
        ).fetchall()
        candidate_rows = con.execute(
            """
            select
                vereador_id,
                nome_parlamentar,
                nome_normalizado,
                nome_civil
            from main_marts.dim_vereador
            order by vereador_id
            """
        ).fetchall()

    unresolved = [
        {
            "nome_normalizado": row[0],
            "exemplo_nome_encontrado": row[1],
            "total_ocorrencias": row[2],
        }
        for row in unresolved_rows
    ]
    candidates = [
        VereadorCandidate(
            vereador_id=row[0],
            nome_parlamentar=row[1],
            nome_normalizado=row[2],
            nome_civil=row[3],
        )
        for row in candidate_rows
    ]
    return suggest_matches(
        unresolved,
        candidates,
        auto_threshold=auto_threshold,
        review_threshold=review_threshold,
    )
