with

import as (
    select
        ano,
        mes,
        texto,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'efetividade_adendo') }}
),

logical as (
    select
        cast(ano as integer) as ano,
        cast(mes as integer) as mes,
        regexp_extract(_source_url, '[^/]+$') as arquivo,
        cast(texto as varchar) as texto,
        cast(_raw_sha256 as varchar) as _raw_sha256,
        cast(_source_url as varchar) as _source_url,
        cast(_parser_version as varchar) as _parser_version,
        cast(_extracted_at as timestamptz) as _extracted_at
    from import
    qualify row_number() over (
        partition by _source_url
        order by _extracted_at desc, _raw_sha256 desc
    ) = 1
),

final as (
    select * from logical
)

select * from final
