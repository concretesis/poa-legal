with

import as (
    select
        sessao_id,
        data,
        ordem,
        nome_encontrado,
        partido_sigla,
        cargo,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'fala_partido') }}
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['sessao_id', 'ordem', '_raw_sha256']) }} as fala_partido_sk,
        cast(sessao_id as varchar) as sessao_id,
        cast(data as date) as data,
        cast(ordem as integer) as ordem,
        trim(cast(nome_encontrado as varchar)) as nome_encontrado,
        {{ normalizar_nome('nome_encontrado') }} as nome_normalizado,
        trim(cast(partido_sigla as varchar)) as partido_sigla_bruta,
        {{ padronizar_sigla_partido('partido_sigla') }} as partido_sigla,
        lower(trim(cast(cargo as varchar))) as cargo,
        cast(_raw_sha256 as varchar) as _raw_sha256,
        cast(_source_url as varchar) as _source_url,
        cast(_parser_version as varchar) as _parser_version,
        cast(_extracted_at as timestamptz) as _extracted_at
    from import
),

final as (
    select
        fala_partido_sk,
        sessao_id,
        data,
        ordem,
        nome_encontrado,
        nome_normalizado,
        partido_sigla_bruta,
        partido_sigla,
        cargo,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from logical
    -- Parenteses que nao trazem partido, como "(Requerimento)", viram nulo na macro.
    where partido_sigla is not null
)

select * from final
