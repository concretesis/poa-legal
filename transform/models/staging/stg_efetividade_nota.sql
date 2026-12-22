with

relatorios_vigentes as (
    select distinct _source_url, _raw_sha256
    from {{ ref('stg_efetividade_vereador') }}
),

import as (
    select
        ano,
        mes,
        ordem,
        marcador,
        texto,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'efetividade_nota') }}
),

logical as (
    select
        cast(i.ano as integer) as ano,
        cast(i.mes as integer) as mes,
        cast(i.ordem as integer) as ordem,
        cast(i.marcador as varchar) as marcador,
        cast(i.texto as varchar) as texto,
        md5(cast(i.texto as varchar)) as nota_hash,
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
