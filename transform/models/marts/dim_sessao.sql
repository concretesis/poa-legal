with

import_sessao as (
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
        url_ata,
        url_relatorio_presenca
    from {{ ref('stg_sessao') }}
),

anais_por_sessao as (
    select
        sessao_id,
        _source_url as url_anais
    from {{ ref('stg_fala_partido') }}
    qualify row_number() over (
        partition by sessao_id
        order by _extracted_at desc, _raw_sha256 desc
    ) = 1
),

presenca_por_sessao as (
    select distinct sessao_id
    from {{ ref('stg_presenca_bruta') }}
),

assiduidade_portal_por_sessao as (
    select sessao_id
    from {{ ref('stg_assiduidade_portal') }}
    group by sessao_id
    having count(*) filter (where presente) >= 1
),

logical as (
    select
        s.sessao_sk,
        s.sessao_id,
        s.numero,
        s.tipo,
        s.data,
        {{ dbt_utils.generate_surrogate_key(['s.data']) }} as data_sk,
        s.ano_mes,
        s.sessao_legislativa,
        s.sessao_legislativa_tipo,
        s.legislatura,
        s.declaratoria,
        cast(p.sessao_id is not null as boolean) as tem_chamada_nominal_ata,
        cast(ap.sessao_id is not null as boolean) as tem_assiduidade_portal,
        cast((p.sessao_id is not null or ap.sessao_id is not null) as boolean) as tem_presenca_disponivel,
        s.url_ata,
        a.url_anais,
        s.url_relatorio_presenca
    from import_sessao as s
    left join anais_por_sessao as a
        on s.sessao_id = a.sessao_id
    left join presenca_por_sessao as p
        on s.sessao_id = p.sessao_id
    left join assiduidade_portal_por_sessao as ap
        on s.sessao_id = ap.sessao_id
),

final as (
    select
        sessao_sk,
        sessao_id,
        numero,
        tipo,
        data,
        data_sk,
        ano_mes,
        sessao_legislativa,
        sessao_legislativa_tipo,
        legislatura,
        declaratoria,
        tem_chamada_nominal_ata,
        tem_assiduidade_portal,
        tem_presenca_disponivel,
        url_ata,
        url_anais,
        url_relatorio_presenca
    from logical
)

select
    sessao_sk,
    sessao_id,
    numero,
    tipo,
    data,
    data_sk,
    ano_mes,
    sessao_legislativa,
    sessao_legislativa_tipo,
    legislatura,
    declaratoria,
    tem_chamada_nominal_ata,
    tem_assiduidade_portal,
    tem_presenca_disponivel,
    url_ata,
    url_anais,
    url_relatorio_presenca
from final
