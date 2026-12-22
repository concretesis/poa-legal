-- Inclui os meses em que o gabinete só recebeu o crédito da cota. Neles a portal-api informa
-- gasto 0,00, e mart_gastos_vereador, que parte dos débitos, não tem linha.
with

lancamentos as (
    select
        n.vereador_id,
        g.competencia,
        g.tipo_lancamento,
        g.quota_mes,
        g.gastos_mes_api,
        g._source_url
    from {{ ref('stg_gasto') }} as g
    inner join {{ ref('int_nomes_resolvidos') }} as n
        on g.nome_normalizado = n.nome_normalizado
),

por_mes as (
    select
        vereador_id,
        competencia,
        cast(max(quota_mes) as decimal(12, 2)) as quota_mes,
        cast(max(gastos_mes_api) as decimal(12, 2)) as gastos_mes_portal,
        cast(count(*) filter (where tipo_lancamento = 'despesa') as integer) as qtd_debitos,
        min(_source_url) as url_origem
    from lancamentos
    group by vereador_id, competencia
),

final as (
    select
        {{ dbt_utils.generate_surrogate_key(['m.vereador_id', 'm.competencia']) }} as cota_mes_sk,
        v.vereador_sk,
        m.vereador_id,
        v.nome_parlamentar,
        cast(extract(year from m.competencia) as integer) as ano,
        m.competencia,
        m.quota_mes,
        m.gastos_mes_portal,
        m.qtd_debitos,
        m.url_origem
    from por_mes as m
    inner join {{ ref('dim_vereador') }} as v
        on m.vereador_id = v.vereador_id
)

select * from final
