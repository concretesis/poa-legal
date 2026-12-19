-- Nenhuma falta oficial pode sumir do mart (por exemplo, por cair fora do período em exercício).
with

oficial as (
    select
        vereador_id,
        sum(quantidade) as faltas
    from {{ ref('int_efetividade_registro') }}
    where registro in ('falta_ordinaria', 'falta_extraordinaria')
    group by vereador_id
),

publicado as (
    select
        vereador_id,
        sum(faltas) as faltas
    from {{ ref('mart_efetividade_vereador') }}
    group by vereador_id
)

select
    o.vereador_id,
    o.faltas as faltas_oficiais,
    p.faltas as faltas_publicadas
from oficial as o
left join publicado as p
    on o.vereador_id = p.vereador_id
where o.faltas != coalesce(p.faltas, 0)
