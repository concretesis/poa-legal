with

import_gasto as (
    select
        vereador_sk,
        competencia,
        categoria,
        valor,
        regime_contabil
    from {{ ref('fct_gasto') }}
),

import_stg_gasto as (
    select
        g.nome_normalizado,
        g.competencia,
        coalesce(g.categoria_raiz_nome, g.categoria_nome, 'Sem categoria') as categoria,
        g.tipo_lancamento,
        g.valor_lancamento,
        g.quota_mes,
        g.gastos_mes_api
    from {{ ref('stg_gasto') }} as g
),

import_nomes_resolvidos as (
    select
        nome_normalizado,
        vereador_sk
    from {{ ref('int_nomes_resolvidos') }}
),

import_data as (
    select
        data,
        ano,
        mes as mes_numero
    from {{ ref('dim_data') }}
),

import_vereador as (
    select
        vereador_sk,
        vereador_id,
        nome_parlamentar,
        partido_sigla_atual
    from {{ ref('dim_vereador') }}
),

import_vereador_partido as (
    select
        vereador_sk,
        partido_sigla,
        valido_de,
        valido_ate
    from {{ ref('dim_vereador_partido') }}
),

import_partido as (
    select
        partido_sk,
        sigla
    from {{ ref('dim_partido') }}
),

stg_resolvido as (
    select
        r.vereador_sk,
        g.competencia,
        g.categoria,
        g.tipo_lancamento,
        g.valor_lancamento,
        g.quota_mes,
        g.gastos_mes_api
    from import_stg_gasto as g
    inner join import_nomes_resolvidos as r
        on g.nome_normalizado = r.nome_normalizado
),

quotas_e_portal_mes as (
    select
        vereador_sk,
        competencia,
        cast(max(quota_mes) as decimal(12, 2)) as quota_mes,
        cast(max(gastos_mes_api) as decimal(12, 2)) as gastos_mes_portal
    from stg_resolvido
    group by vereador_sk, competencia
),

estornos_categoria as (
    select
        vereador_sk,
        competencia,
        categoria,
        cast(sum(valor_lancamento) as decimal(12, 2)) as valor_estornos
    from stg_resolvido
    where tipo_lancamento = 'estorno_ou_ajuste'
    group by vereador_sk, competencia, categoria
),

agregado as (
    select
        g.vereador_sk,
        d.ano,
        g.competencia,
        d.mes_numero,
        last_day(g.competencia) as data_referencia_partido,
        g.categoria,
        g.regime_contabil,
        cast(count(*) as integer) as qtd_lancamentos,
        cast(sum(g.valor) as decimal(12, 2)) as valor_bruto
    from import_gasto as g
    inner join import_data as d
        on g.competencia = d.data
    group by g.vereador_sk, d.ano, g.competencia, d.mes_numero, g.categoria, g.regime_contabil
),

com_partido as (
    select
        ag.vereador_sk,
        v.vereador_id,
        v.nome_parlamentar,
        dp.partido_sk,
        coalesce(vp.partido_sigla, v.partido_sigla_atual) as partido_sigla,
        ag.ano,
        ag.competencia,
        ag.mes_numero,
        ag.categoria,
        ag.qtd_lancamentos,
        ag.valor_bruto,
        coalesce(est.valor_estornos, cast(0.00 as decimal(12, 2))) as valor_estornos,
        cast(
            ag.valor_bruto - coalesce(est.valor_estornos, cast(0.00 as decimal(12, 2)))
            as decimal(12, 2)
        ) as valor_total,
        ag.regime_contabil
    from agregado as ag
    inner join import_vereador as v
        on ag.vereador_sk = v.vereador_sk
    left join estornos_categoria as est
        on ag.vereador_sk = est.vereador_sk
        and ag.competencia = est.competencia
        and ag.categoria = est.categoria
    left join import_vereador_partido as vp
        on ag.vereador_sk = vp.vereador_sk
        and ag.data_referencia_partido between vp.valido_de and coalesce(vp.valido_ate, date '9999-12-31')
    left join import_partido as dp
        on coalesce(vp.partido_sigla, v.partido_sigla_atual) = dp.sigla
    qualify row_number() over (
        partition by ag.vereador_sk, ag.competencia, ag.categoria
        order by vp.valido_de desc nulls last
    ) = 1
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['cp.vereador_sk', 'cp.competencia', 'cp.categoria']) }} as gasto_vereador_mes_categoria_sk,
        cp.vereador_sk,
        cp.vereador_id,
        cp.nome_parlamentar,
        cp.partido_sk,
        cp.partido_sigla,
        cp.ano,
        cp.competencia,
        cp.mes_numero,
        cp.categoria,
        cp.qtd_lancamentos,
        cp.valor_bruto,
        cp.valor_estornos,
        cp.valor_total,
        cast(sum(cp.valor_total) over (partition by cp.vereador_sk, cp.competencia) as decimal(12, 2)) as total_mes_vereador,
        qm.gastos_mes_portal,
        qm.quota_mes,
        cp.regime_contabil
    from com_partido as cp
    left join quotas_e_portal_mes as qm
        on cp.vereador_sk = qm.vereador_sk
        and cp.competencia = qm.competencia
),

final as (
    select
        gasto_vereador_mes_categoria_sk,
        vereador_sk,
        vereador_id,
        nome_parlamentar,
        partido_sk,
        partido_sigla,
        ano,
        competencia,
        mes_numero,
        categoria,
        qtd_lancamentos,
        valor_bruto,
        valor_estornos,
        valor_total,
        total_mes_vereador,
        gastos_mes_portal,
        quota_mes,
        regime_contabil
    from logical
)

select
    gasto_vereador_mes_categoria_sk,
    vereador_sk,
    vereador_id,
    nome_parlamentar,
    partido_sk,
    partido_sigla,
    ano,
    competencia,
    mes_numero,
    categoria,
    qtd_lancamentos,
    valor_bruto,
    valor_estornos,
    valor_total,
    total_mes_vereador,
    gastos_mes_portal,
    quota_mes,
    regime_contabil
from final
