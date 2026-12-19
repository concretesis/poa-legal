with

votacoes_vigentes as (
    select votacao_id, _raw_sha256
    from {{ ref('stg_votacao') }}
),

import as (
    select
        votacao_id,
        ordem,
        nome_encontrado,
        partido_sigla,
        voto_original,
        voto,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'voto') }}
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['i.votacao_id', 'i.ordem']) }} as voto_sk,
        cast(i.votacao_id as bigint) as votacao_id,
        cast(i.ordem as integer) as ordem,
        trim(cast(i.nome_encontrado as varchar)) as nome_encontrado,
        {{ normalizar_nome('i.nome_encontrado') }} as nome_normalizado,
        {{ padronizar_sigla_partido('i.partido_sigla') }} as partido_sigla,
        trim(cast(i.voto_original as varchar)) as voto_original,
        lower(trim(cast(i.voto as varchar))) as voto,
        cast(i._raw_sha256 as varchar) as _raw_sha256,
        cast(i._source_url as varchar) as _source_url,
        cast(i._parser_version as varchar) as _parser_version,
        cast(i._extracted_at as timestamptz) as _extracted_at
    from import as i
    -- Só os votos da versão vigente do CSV de cada votação.
    inner join votacoes_vigentes as v
        on cast(i.votacao_id as bigint) = v.votacao_id
        and cast(i._raw_sha256 as varchar) = v._raw_sha256
),

final as (
    select * from logical
)

select * from final
