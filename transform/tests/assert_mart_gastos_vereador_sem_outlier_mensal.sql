{{ config(severity = 'warn') }}

with gastos_mensais as (
    select
        vereador_sk,
        vereador_id,
        nome_parlamentar,
        competencia,
        max(total_mes_vereador) as gasto_mensal
    from {{ ref('mart_gastos_vereador') }}
    group by vereador_sk, vereador_id, nome_parlamentar, competencia
),

estatisticas as (
    select
        vereador_sk,
        count(*) as meses_com_gasto,
        median(gasto_mensal) as mediana_mensal
    from gastos_mensais
    where gasto_mensal > 0
    group by vereador_sk
    having count(*) >= 3 and median(gasto_mensal) > 0
)

select
    gm.vereador_sk,
    gm.vereador_id,
    gm.nome_parlamentar,
    gm.competencia,
    gm.gasto_mensal,
    es.mediana_mensal,
    round(cast(gm.gasto_mensal as double) / cast(es.mediana_mensal as double), 2) as razao_mediana
from gastos_mensais as gm
inner join estatisticas as es
    on gm.vereador_sk = es.vereador_sk
where gm.gasto_mensal >= 5 * es.mediana_mensal
