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
        'presenca' as origem
    from {{ ref('stg_presenca_bruta') }}

    union all

    select
        ap.nome_encontrado,
        ap.nome_normalizado,
        ap.sessao_id,
        cast(null as varchar) as processo_id,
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
        'fala' as origem
    from {{ ref('stg_fala_partido') }}

    union all

    select
        autor_encontrado as nome_encontrado,
        nome_normalizado,
        cast(null as varchar) as sessao_id,
        processo_id,
        'proposicao' as origem
    from {{ ref('int_proposicao_autores') }}
    where tipo_autor = 'vereador'

    union all

    select
        setor_nome as nome_encontrado,
        nome_normalizado,
        cast(null as varchar) as sessao_id,
        cast(null as varchar) as processo_id,
        'gasto' as origem
    from {{ ref('stg_gasto') }}

    union all

    select
        nome_encontrado,
        nome_normalizado,
        cast(null as varchar) as sessao_id,
        cast(null as varchar) as processo_id,
        'voto' as origem
    from {{ ref('stg_voto') }}

    union all

    select
        nome_encontrado,
        nome_normalizado,
        cast(null as varchar) as sessao_id,
        cast(null as varchar) as processo_id,
        'efetividade' as origem
    from {{ ref('stg_efetividade_vereador') }}
),

apelidos as (
    select
        {{ normalizar_nome('nome_encontrado') }} as nome_normalizado,
        vereador_id
    from {{ ref('seed_vereador_apelidos') }}
),

vereadores_snapshot as (
    select
        vereador_id,
        nome_normalizado
    from {{ ref('stg_vereador_snapshot') }}
    qualify row_number() over (
        partition by vereador_id
        order by coletado_em desc, _extracted_at desc
    ) = 1
),

nomes_agregados as (
    select
        nome_normalizado,
        min(nome_encontrado) as exemplo_nome_encontrado,
        count(*) as total_ocorrencias,
        sum(case when origem = 'presenca' then 1 else 0 end) as ocorrencias_presenca,
        sum(case when origem = 'fala' then 1 else 0 end) as ocorrencias_fala,
        sum(case when origem = 'proposicao' then 1 else 0 end) as ocorrencias_proposicao,
        sum(case when origem = 'gasto' then 1 else 0 end) as ocorrencias_gasto
    from import
    group by nome_normalizado
),

logical as (
    select
        nomes.nome_normalizado,
        coalesce(apelidos.vereador_id, snap.vereador_id) as vereador_id,
        {{ dbt_utils.generate_surrogate_key(["coalesce(apelidos.vereador_id, snap.vereador_id)"]) }} as vereador_sk,
        case
            when apelidos.vereador_id is not null then 'seed_apelidos'
            when snap.vereador_id is not null then 'match_exato'
        end as metodo_resolucao,
        nomes.total_ocorrencias,
        nomes.ocorrencias_presenca,
        nomes.ocorrencias_fala,
        nomes.ocorrencias_proposicao,
        nomes.ocorrencias_gasto
    from nomes_agregados as nomes
    left join apelidos
        on nomes.nome_normalizado = apelidos.nome_normalizado
    left join vereadores_snapshot as snap
        on nomes.nome_normalizado = snap.nome_normalizado
    where coalesce(apelidos.vereador_id, snap.vereador_id) is not null
),

final as (
    select
        nome_normalizado,
        vereador_id,
        vereador_sk,
        metodo_resolucao,
        total_ocorrencias,
        ocorrencias_presenca,
        ocorrencias_fala,
        ocorrencias_proposicao,
        ocorrencias_gasto
    from logical
)

select * from final
