with

import_autoria as (
    select
        proposicao_sk,
        vereador_sk,
        autor_principal
    from {{ ref('fct_proposicao_autoria') }}
),

import_proposicao as (
    select
        proposicao_sk,
        ano,
        tipo_sigla,
        tipo_nome,
        data_protocolo,
        virou_lei
    from {{ ref('dim_proposicao') }}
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

agregado as (
    select
        a.vereador_sk,
        p.ano,
        p.tipo_sigla,
        p.tipo_nome,
        max(p.data_protocolo) as ultima_data_no_ano,
        cast(count(*) as integer) as total_proposicoes,
        cast(sum(case when a.autor_principal then 1 else 0 end) as integer) as proposicoes_autor_principal,
        cast(sum(case when not a.autor_principal then 1 else 0 end) as integer) as proposicoes_coautoria,
        cast(sum(case when p.virou_lei then 1 else 0 end) as integer) as proposicoes_virou_lei
    from import_autoria as a
    inner join import_proposicao as p
        on a.proposicao_sk = p.proposicao_sk
    group by a.vereador_sk, p.ano, p.tipo_sigla, p.tipo_nome
),

com_partido as (
    select
        ag.vereador_sk,
        v.vereador_id,
        v.nome_parlamentar,
        dp.partido_sk,
        coalesce(vp.partido_sigla, v.partido_sigla_atual) as partido_sigla,
        ag.ano,
        ag.tipo_sigla,
        ag.tipo_nome,
        ag.total_proposicoes,
        ag.proposicoes_autor_principal,
        ag.proposicoes_coautoria,
        ag.proposicoes_virou_lei
    from agregado as ag
    inner join import_vereador as v
        on ag.vereador_sk = v.vereador_sk
    left join import_vereador_partido as vp
        on ag.vereador_sk = vp.vereador_sk
        and ag.ultima_data_no_ano between vp.valido_de and coalesce(vp.valido_ate, date '9999-12-31')
    left join import_partido as dp
        on coalesce(vp.partido_sigla, v.partido_sigla_atual) = dp.sigla
    qualify row_number() over (
        partition by ag.vereador_sk, ag.ano, ag.tipo_sigla
        order by vp.valido_de desc nulls last
    ) = 1
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['vereador_sk', 'ano', 'tipo_sigla']) }} as producao_legislativa_sk,
        vereador_sk,
        vereador_id,
        nome_parlamentar,
        partido_sk,
        partido_sigla,
        ano,
        tipo_sigla,
        tipo_nome,
        total_proposicoes,
        proposicoes_autor_principal,
        proposicoes_coautoria,
        proposicoes_virou_lei,
        cast(
            round(cast(proposicoes_virou_lei as double) / nullif(total_proposicoes, 0), 4)
            as decimal(5, 4)
        ) as taxa_virou_lei
    from com_partido
),

final as (
    select
        producao_legislativa_sk,
        vereador_sk,
        vereador_id,
        nome_parlamentar,
        partido_sk,
        partido_sigla,
        ano,
        tipo_sigla,
        tipo_nome,
        total_proposicoes,
        proposicoes_autor_principal,
        proposicoes_coautoria,
        proposicoes_virou_lei,
        taxa_virou_lei
    from logical
)

select
    producao_legislativa_sk,
    vereador_sk,
    vereador_id,
    nome_parlamentar,
    partido_sk,
    partido_sigla,
    ano,
    tipo_sigla,
    tipo_nome,
    total_proposicoes,
    proposicoes_autor_principal,
    proposicoes_coautoria,
    proposicoes_virou_lei,
    taxa_virou_lei
from final
