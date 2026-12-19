with

import as (
    select
        sessao_id,
        nome_encontrado,
        ordem,
        momento,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'presenca_bruta') }}
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['sessao_id', 'ordem', '_raw_sha256']) }} as presenca_bruta_sk,
        cast(sessao_id as varchar) as sessao_id,
        trim(cast(nome_encontrado as varchar)) as nome_encontrado,
        {{ normalizar_nome('nome_encontrado') }} as nome_normalizado,
        cast(ordem as integer) as ordem,
        lower(trim(cast(momento as varchar))) as momento,
        cast(_raw_sha256 as varchar) as _raw_sha256,
        cast(_source_url as varchar) as _source_url,
        cast(_parser_version as varchar) as _parser_version,
        cast(_extracted_at as timestamptz) as _extracted_at
    from import
),

final as (
    select
        presenca_bruta_sk,
        sessao_id,
        nome_encontrado,
        nome_normalizado,
        ordem,
        momento,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from logical
)

select * from final
