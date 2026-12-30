with

import as (
    select
        votacao_id,
        titulo,
        tipo_sigla,
        numero,
        numero_processo,
        emenda,
        data,
        autoria,
        resultado,
        hora_inicio,
        hora_fim,
        processo_id,
        url_processo,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'votacao') }}
),

-- O CSV de uma votação recente pode ser baixado de novo com correções: fica a versão mais nova.
latest as (
    select *
    from import
    qualify row_number() over (
        partition by votacao_id
        order by _extracted_at desc, _raw_sha256 desc
    ) = 1
),

logical as (
    select
        cast(votacao_id as bigint) as votacao_id,
        trim(cast(titulo as varchar)) as titulo,
        upper(trim(cast(tipo_sigla as varchar))) as tipo_sigla,
        cast(numero as varchar) as numero,
        cast(numero_processo as varchar) as numero_processo,
        nullif(trim(cast(emenda as varchar)), '') as emenda,
        -- O portal usa o mesmo lugar do título para veto e mensagem retificativa.
        coalesce(regexp_matches(upper(trim(cast(emenda as varchar))), '^(SUBEMENDA|EMENDA|BLOCO)\b'), false) as e_emenda,
        cast(data as date) as data,
        nullif(trim(cast(autoria as varchar)), '') as autoria,
        nullif(trim(cast(resultado as varchar)), '') as resultado,
        cast(hora_inicio as time) as hora_inicio,
        cast(hora_fim as time) as hora_fim,
        cast(processo_id as varchar) as processo_id,
        cast(url_processo as varchar) as url_processo,
        'https://votacoes.camarapoa.rs.gov.br/votacoes/' || cast(votacao_id as varchar) as url_votacao,
        cast(_raw_sha256 as varchar) as _raw_sha256,
        cast(_source_url as varchar) as _source_url,
        cast(_parser_version as varchar) as _parser_version,
        cast(_extracted_at as timestamptz) as _extracted_at
    from latest
),

final as (
    select * from logical
)

select * from final
