"""Tests for fuzzy councilor name normalization and suggestion buckets."""

from cmpa.name_resolution import VereadorCandidate, normalize_name, suggest_matches


def test_normalize_name_matches_dbt_macro_edge_cases() -> None:
    """normalize_name strips accents, parenthetical party, and prefixes without touching Vera."""
    assert normalize_name("  Ver. Pedro Ruas  ") == "pedro ruas"
    assert normalize_name("Ver.ª Cláudia Araújo (PSD)") == "claudia araujo"
    assert normalize_name("VER.A MÔNICA LEAL") == "monica leal"
    assert normalize_name("VEREADOR GIOVANI CULAU E COLETIVO (PCdoB)") == "giovani culau e coletivo"
    assert normalize_name("PRESIDENTE MÁRCIO BINS ELY (PDT)") == "marcio bins ely"
    assert normalize_name("Vera Armando") == "vera armando"
    assert normalize_name("Psicóloga Tanise Sabino") == "psicologa tanise sabino"
    assert normalize_name("Vers. Pedro Ruas") == "pedro ruas"
    assert normalize_name("Veras Vera Armando") == "vera armando"
    assert normalize_name("Ver. ª Grazi Oliveira") == "grazi oliveira"
    assert normalize_name("Verº Ramiro Rosário") == "ramiro rosario"
    assert normalize_name("Gab. Ver(a). Aldacir Oliboni") == "aldacir oliboni"
    assert normalize_name("Gab. Ver(a). Giovani e Coletivo") == "giovani e coletivo"
    assert normalize_name("Gabinete Pedro Ruas") == "pedro ruas"


def test_suggest_matches_classifies_auto_review_and_unmatched_buckets() -> None:
    """suggest_matches routes >92 to auto, 85..92 to review, and <85 to unmatched."""
    candidates = [
        VereadorCandidate(
            vereador_id="atena-roveda",
            nome_parlamentar="Atena",
            nome_normalizado="atena",
            nome_civil="Atena Beauvoir Roveda",
        ),
        VereadorCandidate(
            vereador_id="claudia-araujo",
            nome_parlamentar="Cláudia Araújo",
            nome_normalizado="claudia araujo",
            nome_civil="Claudia Lucia Soares de Araujo",
        ),
        VereadorCandidate(
            vereador_id="giovani-culau-e-coletivo",
            nome_parlamentar="Giovani Culau e Coletivo",
            nome_normalizado="giovani culau e coletivo",
            nome_civil="Giovani Culau Oliveira",
        ),
    ]
    unresolved = [
        {
            "nome_normalizado": "claudia araujo.",
            "exemplo_nome_encontrado": "Cláudia Araújo.",
            "total_ocorrencias": 3,
        },
        {
            "nome_normalizado": "atena roveda",
            "exemplo_nome_encontrado": "Atena Roveda",
            "total_ocorrencias": 5,
        },
        {
            "nome_normalizado": "gilvani o gringo",
            "exemplo_nome_encontrado": "Gilvani o Gringo",
            "total_ocorrencias": 2,
        },
    ]

    results = suggest_matches(unresolved, candidates)
    by_name = {r.nome_normalizado: r for r in results}

    assert by_name["claudia araujo."].bucket == "auto"
    assert by_name["claudia araujo."].suggested_vereador_id == "claudia-araujo"
    assert by_name["claudia araujo."].score > 92.0

    assert by_name["atena roveda"].bucket == "review"
    assert by_name["atena roveda"].suggested_vereador_id == "atena-roveda"
    assert 85.0 <= by_name["atena roveda"].score <= 92.0

    assert by_name["gilvani o gringo"].bucket == "unmatched"
    assert by_name["gilvani o gringo"].score < 85.0
