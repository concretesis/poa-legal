with

votos as (
    select * from {{ ref('fct_voto') }}
    where vereador_sk is not null
),

logical as (
    select
        vereador_sk,
        count(*) as votacoes_registradas,
        count(*) filter (where voto = 'sim') as votos_sim,
        count(*) filter (where voto = 'nao') as votos_nao,
        count(*) filter (where voto = 'abstencao') as votos_abstencao,
        count(*) filter (where voto = 'nao_votou') as votos_nao_votou,
        count(*) filter (where voto = 'ausente') as votos_ausente,
        count(*) filter (where voto not in ('sim', 'nao', 'abstencao', 'nao_votou', 'ausente')) as votos_outros,
        count(*) filter (where voto in ('sim', 'nao')) as votos_sim_ou_nao,
        count(*) filter (where votou_com_resultado) as votos_com_resultado,
        cast(count(*) filter (where voto in ('sim', 'nao', 'abstencao')) as double)
            / nullif(count(*), 0) as taxa_participacao,
        cast(count(*) filter (where votou_com_resultado) as double)
            / nullif(count(*) filter (where votou_com_resultado is not null), 0) as taxa_alinhamento_resultado,
        min(data) as primeira_votacao,
        max(data) as ultima_votacao
    from votos
    group by vereador_sk
),

final as (
    select * from logical
)

select * from final
