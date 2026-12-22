"""Roda o SQL das páginas do painel com dados fictícios."""

import re
from pathlib import Path

import duckdb
import pytest

PAGES = Path(__file__).parents[1] / "dashboard" / "pages"
SCHEMA = """
create schema cmpa;
create table cmpa.dim_proposicao (ano int);
insert into cmpa.dim_proposicao values (2026);
create table cmpa.mart_efetividade_vereador (
    vereador_id text, mes date, sessoes_periodo int, sessoes_devidas int, sessoes_licenca int,
    sessoes_justificadas int, faltas int, faltas_comissao int
);
create table cmpa.mart_producao_legislativa (
    vereador_sk text, vereador_id text, ano int, total_proposicoes int, proposicoes_virou_lei int
);
create table cmpa.mart_gastos_vereador (
    vereador_sk text, vereador_id text, ano int, competencia date, valor_total double,
    quota_mes double
);
create table cmpa.gasto_zero (
    vereador_sk text, vereador_id text, ano int, competencia date, gasto_mes double, cota_mes double
);
create table cmpa.coleta (fonte text, data_coleta date);
insert into cmpa.coleta values ('gastos', '2026-12-17'), ('efetividade', '2026-12-19');
create table cmpa.dim_vereador (
    vereador_sk text, vereador_id text, nome_parlamentar text, partido_sigla_atual text,
    situacao_atual text, url_foto text, url_perfil text
);
create table cmpa.dim_vereador_partido (vereador_sk text, partido_sigla text);
create table cmpa.efetividade_ano (
    vereador_sk text, faltas int, taxa_faltas double, sessoes_devidas int, comparavel boolean
);
"""


def page_query(page: str, name: str, **values: str) -> str:
    text = (PAGES / page).read_text(encoding="utf-8")
    match = re.search(rf"```sql {name}\n(.*?)\n```", text, re.S)
    assert match, f"consulta {name} não encontrada em {page}"
    sql = match[1]
    for key, value in values.items():
        sql = sql.replace("${" + key.replace("__", ".") + "}", value)
    assert "${" not in sql
    return sql


def rows(conn: duckdb.DuckDBPyConnection, sql: str) -> list[dict]:
    cursor = conn.execute(sql)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


@pytest.fixture
def conn():
    with duckdb.connect() as connection:
        connection.execute(SCHEMA)
        yield connection


def kpis(conn: duckdb.DuckDBPyConnection) -> dict:
    sql = page_query("vereadores/[vereador_id].md", "vereador_kpis", params__vereador_id="a")
    (row,) = rows(conn, sql)
    return row


def test_profile_period_ignores_months_without_sessions(conn):
    conn.execute("""
        insert into cmpa.mart_efetividade_vereador values
            ('a', '2025-01-01', 0, 0, 0, 0, 0, 0),
            ('a', '2025-02-01', 3, 3, 0, 0, 1, 0),
            ('a', '2025-12-01', 2, 0, 2, 0, 0, 0),
            ('a', '2026-11-01', 0, 0, 0, 0, 0, 0)
    """)
    row = kpis(conn)
    assert (row["falt_ini"], row["falt_fim"]) == ("02/2025", "12/2025")
    assert row["periodo_faltas"] == "02/2025 a 12/2025"
    assert (row["faltas"], row["sessoes_devidas"], row["sessoes_licenca"]) == (1, 3, 2)


def test_profile_period_with_a_single_month_is_not_a_range(conn):
    conn.execute("""
        insert into cmpa.mart_efetividade_vereador values
            ('a', '2025-04-01', 3, 3, 0, 0, 0, 0), ('a', '2025-05-01', 0, 0, 0, 0, 0, 0)
    """)
    assert kpis(conn)["periodo_faltas"] == "04/2025"


def test_profile_with_only_empty_months_has_no_period(conn):
    conn.execute(
        "insert into cmpa.mart_efetividade_vereador values ('a', '2026-11-01', 0, 0, 0, 0, 0, 0)"
    )
    row = kpis(conn)
    assert (row["falt_ini"], row["falt_fim"]) == (None, None)
    assert row["faltas_txt"] == "Sem registro"


def test_profile_metrics_carry_id_and_collection_dates(conn):
    row = kpis(conn)
    assert row["vereador_id"] == "a"
    assert (row["coleta_ini"], row["coleta_fim"]) == ("17/12/2026", "19/12/2026")


def test_list_has_no_absences_without_sessions_due(conn):
    conn.execute("""
        insert into cmpa.dim_vereador
            select id, id, id, 'X', 'titular', null, null
            from (values ('com'), ('sem_falta'), ('zerado'), ('nulo'), ('ausente')) as t(id);
        insert into cmpa.efetividade_ano values
            ('com', 2, 0.5, 4, true), ('sem_falta', 0, 0.0, 4, true),
            ('zerado', 0, null, 0, false), ('nulo', 0, null, null, false)
    """)
    sql = page_query(
        "vereadores/index.md", "lista_vereadores", inputs__filtro_situacao__value="todos"
    )
    found = {row["vereador_id"]: (row["faltas"], row["taxa_faltas"]) for row in rows(conn, sql)}
    assert found == {
        "com": (2, 0.5),
        "sem_falta": (0, 0.0),
        "zerado": (None, None),
        "nulo": (None, None),
        "ausente": (None, None),
    }
