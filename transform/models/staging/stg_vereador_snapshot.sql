with

import as (
    select
        vereador_id,
        nome_parlamentar,
        nome_civil,
        partido_sigla,
        partido_nome,
        situacao,
        substituindo,
        mandato_coletivo,
        url_perfil,
        url_foto,
        email,
        telefones,
        origem_html,
        coletado_em,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'vereador_snapshot') }}
),

-- A listagem pode manter o titular licenciado entre os titulares, ao lado do suplente que o substitui.
substituidos as (
    select distinct
        _raw_sha256,
        {{ normalizar_nome('substituindo') }} as nome_normalizado
    from import
    where origem_html = 'listagem'
        and nullif(trim(cast(substituindo as varchar)), '') is not null
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['vereador_id', '_raw_sha256', 'origem_html']) }} as snapshot_sk,
        cast(vereador_id as varchar) as vereador_id,
        trim(cast(nome_parlamentar as varchar)) as nome_parlamentar,
        {{ normalizar_nome('nome_parlamentar') }} as nome_normalizado,
        nullif(trim(cast(nome_civil as varchar)), '') as nome_civil,
        {{ padronizar_sigla_partido('partido_sigla') }} as partido_sigla,
        nullif(trim(cast(partido_nome as varchar)), '') as partido_nome,
        case
            when situacao = 'titular'
                and exists (
                    select 1
                    from substituidos as s
                    where s._raw_sha256 = import._raw_sha256
                        and s.nome_normalizado = {{ normalizar_nome('import.nome_parlamentar') }}
                ) then 'licenciado'
            else nullif(trim(cast(situacao as varchar)), '')
        end as situacao,
        nullif(trim(cast(substituindo as varchar)), '') as substituindo,
        cast(mandato_coletivo as boolean) as mandato_coletivo,
        nullif(trim(cast(url_perfil as varchar)), '') as url_perfil,
        nullif(trim(cast(url_foto as varchar)), '') as url_foto,
        nullif(trim(cast(email as varchar)), '') as email,
        nullif(trim(cast(telefones as varchar)), '') as telefones,
        cast(origem_html as varchar) as origem_html,
        cast(coletado_em as timestamptz) as coletado_em,
        cast(coletado_em as date) as data_coleta,
        cast(_raw_sha256 as varchar) as _raw_sha256,
        cast(_source_url as varchar) as _source_url,
        cast(_parser_version as varchar) as _parser_version,
        cast(_extracted_at as timestamptz) as _extracted_at
    from import
),

final as (
    select
        snapshot_sk,
        vereador_id,
        nome_parlamentar,
        nome_normalizado,
        nome_civil,
        partido_sigla,
        partido_nome,
        situacao,
        substituindo,
        mandato_coletivo,
        url_perfil,
        url_foto,
        email,
        telefones,
        origem_html,
        coletado_em,
        data_coleta,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from logical
)

select * from final
