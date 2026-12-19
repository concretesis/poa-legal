with

import_ata as (
    select
        sessao_id,
        numero,
        tipo,
        data,
        sessao_legislativa,
        sessao_legislativa_tipo,
        legislatura,
        declaratoria,
        url_relatorio_presenca,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'sessao') }}
),

ata_dedup as (
    select
        cast(sessao_id as varchar) as sessao_id,
        cast(numero as integer) as numero,
        lower(trim(cast(tipo as varchar))) as tipo,
        cast(data as date) as data,
        cast(date_trunc('month', cast(data as date)) as date) as ano_mes,
        cast(sessao_legislativa as integer) as sessao_legislativa,
        nullif(lower(trim(cast(sessao_legislativa_tipo as varchar))), '') as sessao_legislativa_tipo,
        cast(legislatura as integer) as legislatura,
        cast(declaratoria as boolean) as declaratoria,
        nullif(trim(cast(url_relatorio_presenca as varchar)), '') as url_relatorio_presenca,
        cast(_source_url as varchar) as url_ata,
        cast(_raw_sha256 as varchar) as _raw_sha256,
        cast(_source_url as varchar) as _source_url,
        cast(_parser_version as varchar) as _parser_version,
        cast(_extracted_at as timestamptz) as _extracted_at
    from import_ata
    qualify row_number() over (
        partition by cast(sessao_id as varchar)
        order by cast(_extracted_at as timestamptz) desc, cast(_raw_sha256 as varchar) desc
    ) = 1
),

assiduidade_urls as (
    select
        sessao_id,
        min(_source_url) as url_assiduidade_portal
    from {{ ref('stg_assiduidade_portal') }}
    group by sessao_id
),

sessoes_ata_enriquecidas as (
    select
        a.sessao_id,
        a.numero,
        a.tipo,
        a.data,
        a.ano_mes,
        a.sessao_legislativa,
        a.sessao_legislativa_tipo,
        a.legislatura,
        a.declaratoria,
        coalesce(au.url_assiduidade_portal, a.url_relatorio_presenca) as url_relatorio_presenca,
        a.url_ata,
        a._raw_sha256,
        a._source_url,
        a._parser_version,
        a._extracted_at
    from ata_dedup as a
    left join assiduidade_urls as au
        on a.sessao_id = au.sessao_id
),

sessoes_portal_sem_ata as (
    select
        ap.sessao_id,
        min(ap.numero) as numero,
        min(ap.tipo) as tipo,
        min(ap.data) as data,
        min(ap.ano_mes) as ano_mes,
        min(ap._raw_sha256) as _raw_sha256,
        min(ap._source_url) as _source_url,
        min(ap._parser_version) as _parser_version,
        max(ap._extracted_at) as _extracted_at
    from {{ ref('stg_assiduidade_portal') }} as ap
    left join ata_dedup as a
        on ap.sessao_id = a.sessao_id
    where a.sessao_id is null
    group by ap.sessao_id
    having count(*) filter (where ap.presente) >= 1
),

sessoes_portal_tipadas as (
    select
        sp.sessao_id,
        sp.numero,
        sp.tipo,
        sp.data,
        sp.ano_mes,
        cast(
            extract(year from sp.data) - extract(year from leg.data_inicio) + 1
            as integer
        ) as sessao_legislativa,
        'ordinaria' as sessao_legislativa_tipo,
        cast(leg.legislatura as integer) as legislatura,
        false as declaratoria,
        sp._source_url as url_relatorio_presenca,
        cast(null as varchar) as url_ata,
        sp._raw_sha256,
        sp._source_url,
        sp._parser_version,
        sp._extracted_at
    from sessoes_portal_sem_ata as sp
    inner join {{ ref('seed_legislaturas') }} as leg
        on sp.data between leg.data_inicio and leg.data_fim
),

uniao as (
    select * from sessoes_ata_enriquecidas
    union all
    select * from sessoes_portal_tipadas
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['sessao_id']) }} as sessao_sk,
        sessao_id,
        numero,
        tipo,
        data,
        ano_mes,
        sessao_legislativa,
        sessao_legislativa_tipo,
        legislatura,
        declaratoria,
        url_relatorio_presenca,
        url_ata,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from uniao
),

final as (
    select
        sessao_sk,
        sessao_id,
        numero,
        tipo,
        data,
        ano_mes,
        sessao_legislativa,
        sessao_legislativa_tipo,
        legislatura,
        declaratoria,
        url_relatorio_presenca,
        url_ata,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from logical
)

select * from final
