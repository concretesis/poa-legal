with

import_gasto as (
    select
        gasto_lancamento_sk,
        lancamento_id,
        setor_id,
        nome_normalizado,
        competencia,
        categoria_codigo,
        categoria_nome,
        categoria_raiz_nome,
        descricao,
        quantidade,
        valor_despesa,
        created_at,
        _source_url,
        _raw_sha256
    from {{ ref('stg_gasto') }}
    where tipo_lancamento = 'despesa'
),

import_nomes_resolvidos as (
    select
        nome_normalizado,
        vereador_sk
    from {{ ref('int_nomes_resolvidos') }}
),

import_vereador as (
    select
        vereador_sk
    from {{ ref('dim_vereador') }}
),

import_data as (
    select
        data,
        data_sk
    from {{ ref('dim_data') }}
),

logical as (
    select
        g.gasto_lancamento_sk as gasto_sk,
        g.lancamento_id,
        v.vereador_sk,
        d.data_sk,
        g.competencia,
        g.setor_id,
        coalesce(g.categoria_raiz_nome, g.categoria_nome, 'Sem categoria') as categoria,
        g.categoria_nome as subcategoria,
        g.categoria_codigo,
        cast(null as varchar) as fornecedor,
        g.descricao,
        g.quantidade,
        cast(g.valor_despesa as decimal(12, 2)) as valor,
        'debito_qbm' as regime_contabil,
        g.created_at,
        g._source_url as url_origem,
        g._raw_sha256
    from import_gasto as g
    inner join import_nomes_resolvidos as r
        on g.nome_normalizado = r.nome_normalizado
    inner join import_vereador as v
        on r.vereador_sk = v.vereador_sk
    inner join import_data as d
        on g.competencia = d.data
),

final as (
    select
        gasto_sk,
        lancamento_id,
        vereador_sk,
        data_sk,
        competencia,
        setor_id,
        categoria,
        subcategoria,
        categoria_codigo,
        fornecedor,
        descricao,
        quantidade,
        valor,
        regime_contabil,
        created_at,
        url_origem,
        _raw_sha256
    from logical
)

select
    gasto_sk,
    lancamento_id,
    vereador_sk,
    data_sk,
    competencia,
    setor_id,
    categoria,
    subcategoria,
    categoria_codigo,
    fornecedor,
    descricao,
    quantidade,
    valor,
    regime_contabil,
    created_at,
    url_origem,
    _raw_sha256
from final
