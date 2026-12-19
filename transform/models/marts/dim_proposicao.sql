with

import_proposicao as (
    select
        proposicao_sk,
        processo_id,
        numero_processo,
        tipo_sigla,
        numero,
        ano,
        ementa,
        data_protocolo,
        situacao,
        situacao_plenaria,
        localizacao_atual,
        data_ultima_tramitacao,
        autores,
        coautoria_resumida,
        norma_gerada,
        virou_lei,
        url_processo
    from {{ ref('stg_proposicao') }}
),

import_tipos as (
    select
        sigla,
        nome
    from {{ ref('seed_tipos_proposicao') }}
),

import_data as (
    select
        data_sk,
        data
    from {{ ref('dim_data') }}
),

logical as (
    select
        p.proposicao_sk,
        p.processo_id,
        p.numero_processo,
        p.tipo_sigla,
        t.nome as tipo_nome,
        p.numero,
        p.ano,
        p.ementa,
        p.data_protocolo,
        d.data_sk,
        p.situacao,
        p.situacao_plenaria,
        p.localizacao_atual,
        p.data_ultima_tramitacao,
        p.virou_lei,
        p.norma_gerada,
        p.coautoria_resumida,
        cast(len(p.autores) as integer) as qtd_autores,
        p.url_processo
    from import_proposicao as p
    inner join import_tipos as t
        on p.tipo_sigla = t.sigla
    inner join import_data as d
        on p.data_protocolo = d.data
),

final as (
    select
        proposicao_sk,
        processo_id,
        numero_processo,
        tipo_sigla,
        tipo_nome,
        numero,
        ano,
        ementa,
        data_protocolo,
        data_sk,
        situacao,
        situacao_plenaria,
        localizacao_atual,
        data_ultima_tramitacao,
        virou_lei,
        norma_gerada,
        coautoria_resumida,
        qtd_autores,
        url_processo
    from logical
)

select
    proposicao_sk,
    processo_id,
    numero_processo,
    tipo_sigla,
    tipo_nome,
    numero,
    ano,
    ementa,
    data_protocolo,
    data_sk,
    situacao,
    situacao_plenaria,
    localizacao_atual,
    data_ultima_tramitacao,
    virou_lei,
    norma_gerada,
    coautoria_resumida,
    qtd_autores,
    url_processo
from final
