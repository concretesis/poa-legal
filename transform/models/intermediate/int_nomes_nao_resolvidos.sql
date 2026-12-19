with

sessoes_portal_validas as (
    select sessao_id
    from {{ ref('stg_assiduidade_portal') }}
    group by sessao_id
    having count(*) filter (where presente) >= 1
),

import as (
    select
        nome_encontrado,
        nome_normalizado,
        sessao_id,
        cast(null as varchar) as processo_id,
        cast(null as bigint) as setor_id,
        'presenca' as origem
    from {{ ref('stg_presenca_bruta') }}

    union all

    select
        ap.nome_encontrado,
        ap.nome_normalizado,
        ap.sessao_id,
        cast(null as varchar) as processo_id,
        cast(null as bigint) as setor_id,
        'presenca' as origem
    from {{ ref('stg_assiduidade_portal') }} as ap
    inner join sessoes_portal_validas as spv
        on ap.sessao_id = spv.sessao_id

    union all

    select
        nome_encontrado,
        nome_normalizado,
        sessao_id,
        cast(null as varchar) as processo_id,
        cast(null as bigint) as setor_id,
        'fala' as origem
    from {{ ref('stg_fala_partido') }}

    union all

    select
        autor_encontrado as nome_encontrado,
        nome_normalizado,
        cast(null as varchar) as sessao_id,
        processo_id,
        cast(null as bigint) as setor_id,
        'proposicao' as origem
    from {{ ref('int_proposicao_autores') }}
    where tipo_autor = 'vereador'

    union all

    select
        setor_nome as nome_encontrado,
        nome_normalizado,
        cast(null as varchar) as sessao_id,
        cast(null as varchar) as processo_id,
        setor_id,
        'gasto' as origem
    from {{ ref('stg_gasto') }}

    union all

    select
        nome_encontrado,
        nome_normalizado,
        cast(null as varchar) as sessao_id,
        cast(null as varchar) as processo_id,
        cast(null as bigint) as setor_id,
        'voto' as origem
    from {{ ref('stg_voto') }}
),

resolvidos as (
    select nome_normalizado
    from {{ ref('int_nomes_resolvidos') }}
),

nomes_agregados as (
    select
        nome_normalizado,
        min(nome_encontrado) as exemplo_nome_encontrado,
        count(*) as total_ocorrencias,
        sum(case when origem = 'presenca' then 1 else 0 end) as ocorrencias_presenca,
        sum(case when origem = 'fala' then 1 else 0 end) as ocorrencias_fala,
        sum(case when origem = 'proposicao' then 1 else 0 end) as ocorrencias_proposicao,
        sum(case when origem = 'gasto' then 1 else 0 end) as ocorrencias_gasto,
        min(sessao_id) as primeira_sessao_id,
        min(processo_id) as primeiro_processo_id,
        min(setor_id) as primeiro_setor_id
    from import
    group by nome_normalizado
),

logical as (
    select
        nomes.nome_normalizado,
        nomes.exemplo_nome_encontrado,
        nomes.total_ocorrencias,
        nomes.ocorrencias_presenca,
        nomes.ocorrencias_fala,
        nomes.ocorrencias_proposicao,
        nomes.ocorrencias_gasto,
        nomes.primeira_sessao_id,
        nomes.primeiro_processo_id,
        nomes.primeiro_setor_id
    from nomes_agregados as nomes
    left join resolvidos
        on nomes.nome_normalizado = resolvidos.nome_normalizado
    where resolvidos.nome_normalizado is null
),

final as (
    select
        nome_normalizado,
        exemplo_nome_encontrado,
        total_ocorrencias,
        ocorrencias_presenca,
        ocorrencias_fala,
        ocorrencias_proposicao,
        ocorrencias_gasto,
        primeira_sessao_id,
        primeiro_processo_id,
        primeiro_setor_id
    from logical
)

select * from final
