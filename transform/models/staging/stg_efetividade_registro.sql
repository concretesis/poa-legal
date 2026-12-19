with

relatorios_vigentes as (
    select distinct _source_url, _raw_sha256
    from {{ ref('stg_efetividade_vereador') }}
),

import as (
    select
        ordem,
        nome_encontrado,
        registro,
        data,
        quantidade,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'efetividade_registro') }}
),

logical as (
    select
        cast(i.ordem as integer) as ordem,
        {{ normalizar_nome('i.nome_encontrado') }} as nome_normalizado,
        cast(i.registro as varchar) as registro,
        cast(i.data as date) as data,
        cast(i.quantidade as integer) as quantidade,
        cast(i._raw_sha256 as varchar) as _raw_sha256,
        cast(i._source_url as varchar) as _source_url,
        cast(i._parser_version as varchar) as _parser_version,
        cast(i._extracted_at as timestamptz) as _extracted_at
    from import as i
    inner join relatorios_vigentes as r
        on i._source_url = r._source_url
        and i._raw_sha256 = r._raw_sha256
),

final as (
    select * from logical
)

select * from final
