with

import as (
    select
        processo_id,
        numero_processo,
        tipo,
        numero,
        ano,
        ementa,
        data_protocolo,
        situacao,
        situacao_plenaria,
        localizacao_atual,
        data_ultima_tramitacao,
        autores_bruto,
        autores,
        coautoria_resumida,
        norma_gerada,
        virou_lei,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'proposicao') }}
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['processo_id']) }} as proposicao_sk,
        cast(processo_id as varchar) as processo_id,
        trim(cast(numero_processo as varchar)) as numero_processo,
        upper(trim(cast(tipo as varchar))) as tipo_sigla,
        cast(numero as integer) as numero,
        cast(ano as integer) as ano,
        trim(cast(ementa as varchar)) as ementa,
        cast(data_protocolo as date) as data_protocolo,
        trim(cast(situacao as varchar)) as situacao,
        nullif(trim(cast(situacao_plenaria as varchar)), '') as situacao_plenaria,
        nullif(trim(cast(localizacao_atual as varchar)), '') as localizacao_atual,
        cast(data_ultima_tramitacao as date) as data_ultima_tramitacao,
        trim(cast(autores_bruto as varchar)) as autores_bruto,
        autores,
        cast(coautoria_resumida as boolean) as coautoria_resumida,
        nullif(trim(cast(norma_gerada as varchar)), '') as norma_gerada,
        cast(virou_lei as boolean) as virou_lei,
        cast(_source_url as varchar) as url_processo,
        cast(_raw_sha256 as varchar) as _raw_sha256,
        cast(_source_url as varchar) as _source_url,
        cast(_parser_version as varchar) as _parser_version,
        cast(_extracted_at as timestamptz) as _extracted_at
    from import
    qualify row_number() over (
        partition by cast(processo_id as varchar)
        order by cast(_extracted_at as timestamptz) desc, cast(_raw_sha256 as varchar) desc
    ) = 1
),

final as (
    select
        proposicao_sk,
        processo_id,
        numero_processo,
        tipo_sigla,
        numero,
        ano,
        ementa,
        data_protocolo,
        situacao,
        situacao_plenaria,
        localizacao_atual,
        data_ultima_tramitacao,
        autores_bruto,
        autores,
        coautoria_resumida,
        norma_gerada,
        virou_lei,
        url_processo,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from logical
)

select * from final
