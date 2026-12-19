with

import as (
    select
        lancamento_id,
        setor_id,
        setor_nome,
        competencia,
        categoria_id,
        categoria_codigo,
        categoria_nome,
        categoria_raiz_id,
        categoria_raiz_codigo,
        categoria_raiz_nome,
        servico_id,
        descricao,
        quantidade,
        valor,
        valor_formatado,
        quota_mes,
        gastos_mes,
        economia_mes,
        created_at,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'gasto_lancamento') }}
),

normalizado as (
    select
        {{ dbt_utils.generate_surrogate_key(['lancamento_id']) }} as gasto_lancamento_sk,
        cast(lancamento_id as bigint) as lancamento_id,
        cast(setor_id as bigint) as setor_id,
        trim(cast(setor_nome as varchar)) as setor_nome,
        {{ normalizar_nome('setor_nome') }} as nome_normalizado,
        cast(competencia as date) as competencia,
        cast(categoria_id as bigint) as categoria_id,
        nullif(trim(cast(categoria_codigo as varchar)), '') as categoria_codigo,
        nullif(trim(cast(categoria_nome as varchar)), '') as categoria_nome,
        cast(categoria_raiz_id as bigint) as categoria_raiz_id,
        nullif(trim(cast(categoria_raiz_codigo as varchar)), '') as categoria_raiz_codigo,
        nullif(trim(cast(categoria_raiz_nome as varchar)), '') as categoria_raiz_nome,
        cast(servico_id as bigint) as servico_id,
        nullif(trim(cast(descricao as varchar)), '') as descricao,
        cast(quantidade as bigint) as quantidade,
        coalesce(
            cast(valor as decimal(12, 2)),
            {{ converter_valor_br('valor_formatado') }}
        ) as valor_lancamento,
        nullif(trim(cast(valor_formatado as varchar)), '') as valor_formatado,
        cast(quota_mes as decimal(12, 2)) as quota_mes,
        cast(gastos_mes as decimal(12, 2)) as gastos_mes_api,
        cast(economia_mes as decimal(12, 2)) as economia_mes_api,
        cast(created_at as timestamptz) as created_at,
        cast(_raw_sha256 as varchar) as _raw_sha256,
        cast(_source_url as varchar) as _source_url,
        cast(_parser_version as varchar) as _parser_version,
        cast(_extracted_at as timestamptz) as _extracted_at
    from import
    qualify row_number() over (
        partition by cast(lancamento_id as bigint)
        order by cast(_extracted_at as timestamptz) desc, cast(_raw_sha256 as varchar) desc
    ) = 1
),

logical as (
    select
        gasto_lancamento_sk,
        lancamento_id,
        setor_id,
        setor_nome,
        nome_normalizado,
        competencia,
        categoria_id,
        categoria_codigo,
        categoria_nome,
        categoria_raiz_id,
        categoria_raiz_codigo,
        categoria_raiz_nome,
        servico_id,
        descricao,
        quantidade,
        valor_lancamento,
        case
            when coalesce(categoria_raiz_codigo, '') = '1' or coalesce(categoria_raiz_id, -1) = 1 then 'credito_qbm'
            when valor_lancamento < 0 then 'despesa'
            when valor_lancamento > 0 then 'estorno_ou_ajuste'
            else 'zerado'
        end as tipo_lancamento,
        case
            when coalesce(categoria_raiz_codigo, '') = '1' or coalesce(categoria_raiz_id, -1) = 1 then null
            when valor_lancamento < 0 then abs(valor_lancamento)
            else null
        end as valor_despesa,
        valor_formatado,
        quota_mes,
        gastos_mes_api,
        economia_mes_api,
        created_at,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from normalizado
),

final as (
    select
        gasto_lancamento_sk,
        lancamento_id,
        setor_id,
        setor_nome,
        nome_normalizado,
        competencia,
        categoria_id,
        categoria_codigo,
        categoria_nome,
        categoria_raiz_id,
        categoria_raiz_codigo,
        categoria_raiz_nome,
        servico_id,
        descricao,
        quantidade,
        valor_lancamento,
        tipo_lancamento,
        valor_despesa,
        valor_formatado,
        quota_mes,
        gastos_mes_api,
        economia_mes_api,
        created_at,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from logical
)

select * from final
