with

import as (
    select
        sessao_id,
        numero,
        tipo,
        data,
        ordem,
        nome_encontrado,
        partido_sigla,
        situacao,
        presente,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'assiduidade_portal') }}
),

snapshot_mais_recente as (
    select
        cast(sessao_id as varchar) as sessao_id,
        cast(_raw_sha256 as varchar) as _raw_sha256
    from import
    qualify row_number() over (
        partition by cast(sessao_id as varchar)
        order by cast(_extracted_at as timestamptz) desc, cast(_raw_sha256 as varchar) desc
    ) = 1
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['i.sessao_id', 'i.ordem', 'i._raw_sha256']) }} as assiduidade_portal_sk,
        cast(i.sessao_id as varchar) as sessao_id,
        cast(i.numero as integer) as numero,
        lower(trim(cast(i.tipo as varchar))) as tipo,
        cast(i.data as date) as data,
        cast(date_trunc('month', cast(i.data as date)) as date) as ano_mes,
        cast(i.ordem as integer) as ordem,
        trim(cast(i.nome_encontrado as varchar)) as nome_encontrado,
        {{ normalizar_nome('i.nome_encontrado') }} as nome_normalizado,
        nullif(trim(cast(i.partido_sigla as varchar)), '') as partido_sigla_bruta,
        case
            when nullif(trim(cast(i.partido_sigla as varchar)), '') is null then null
            when lower({{ normalizar_nome('i.partido_sigla') }}) in ('nao identificado', 'sem partido', '-') then null
            else {{ padronizar_sigla_partido('i.partido_sigla') }}
        end as partido_sigla,
        trim(cast(i.situacao as varchar)) as situacao,
        cast(i.presente as boolean) as presente,
        cast(i._raw_sha256 as varchar) as _raw_sha256,
        cast(i._source_url as varchar) as _source_url,
        cast(i._parser_version as varchar) as _parser_version,
        cast(i._extracted_at as timestamptz) as _extracted_at
    from import as i
    inner join snapshot_mais_recente as smr
        on cast(i.sessao_id as varchar) = smr.sessao_id
        and cast(i._raw_sha256 as varchar) = smr._raw_sha256
),

final as (
    select
        assiduidade_portal_sk,
        sessao_id,
        numero,
        tipo,
        data,
        ano_mes,
        ordem,
        nome_encontrado,
        nome_normalizado,
        partido_sigla_bruta,
        partido_sigla,
        situacao,
        presente,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from logical
)

select
    assiduidade_portal_sk,
    sessao_id,
    numero,
    tipo,
    data,
    ano_mes,
    ordem,
    nome_encontrado,
    nome_normalizado,
    partido_sigla_bruta,
    partido_sigla,
    situacao,
    presente,
    _raw_sha256,
    _source_url,
    _parser_version,
    _extracted_at
from final
