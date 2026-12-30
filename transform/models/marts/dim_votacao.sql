with

votacoes as (
    select * from {{ ref('stg_votacao') }}
),

votos as (
    select votacao_id, voto
    from {{ ref('stg_voto') }}
),

proposicoes as (
    select proposicao_sk, processo_id, tipo_nome, ementa
    from {{ ref('dim_proposicao') }}
),

contagem as (
    select
        votacao_id,
        count(*) filter (where voto = 'sim') as votos_sim,
        count(*) filter (where voto = 'nao') as votos_nao,
        count(*) filter (where voto = 'abstencao') as votos_abstencao,
        count(*) filter (where voto = 'nao_votou') as votos_nao_votou,
        count(*) filter (where voto = 'ausente') as votos_ausente,
        count(*) filter (where voto not in ('sim', 'nao', 'abstencao', 'nao_votou', 'ausente')) as votos_outros,
        count(*) as total_registros
    from votos
    group by votacao_id
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['v.votacao_id']) }} as votacao_sk,
        v.votacao_id,
        v.data,
        v.titulo,
        v.tipo_sigla,
        p.tipo_nome,
        v.numero,
        v.numero_processo,
        v.emenda,
        v.e_emenda,
        p.ementa,
        v.autoria,
        v.resultado,
        case
            when regexp_matches(v.resultado, '\b(NULA|ANULADA)\b|^CHAM|PARA OD$', 'i') then 'invalida'
            when regexp_matches(v.titulo, '\bVETO\b', 'i') then 'veto'
            when lower(v.resultado) like 'aprovad%' then 'aprovado'
            when lower(v.resultado) like 'rejeitad%' then 'rejeitado'
            else 'outro'
        end as resultado_categoria,
        v.hora_inicio,
        v.hora_fim,
        v.processo_id,
        p.proposicao_sk,
        coalesce(c.votos_sim, 0) as votos_sim,
        coalesce(c.votos_nao, 0) as votos_nao,
        coalesce(c.votos_abstencao, 0) as votos_abstencao,
        coalesce(c.votos_nao_votou, 0) as votos_nao_votou,
        coalesce(c.votos_ausente, 0) as votos_ausente,
        coalesce(c.votos_outros, 0) as votos_outros,
        coalesce(c.total_registros, 0) as total_registros,
        v.url_votacao,
        v.url_processo
    from votacoes as v
    left join contagem as c
        on v.votacao_id = c.votacao_id
    left join proposicoes as p
        on v.processo_id = p.processo_id
),

final as (
    select * from logical
)

select * from final
