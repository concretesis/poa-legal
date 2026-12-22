{{ config(severity = 'error') }}

-- Todo mês com débito em mart_gastos_vereador aparece em mart_cota_vereador com débitos, e vice-versa.
with gastos as (
    select distinct vereador_sk, competencia
    from {{ ref('mart_gastos_vereador') }}
),

cota as (
    select vereador_sk, competencia
    from {{ ref('mart_cota_vereador') }}
    where qtd_debitos > 0
)

select
    coalesce(g.vereador_sk, c.vereador_sk) as vereador_sk,
    coalesce(g.competencia, c.competencia) as competencia
from gastos as g
full outer join cota as c
    on g.vereador_sk = c.vereador_sk
    and g.competencia = c.competencia
where g.vereador_sk is null or c.vereador_sk is null
