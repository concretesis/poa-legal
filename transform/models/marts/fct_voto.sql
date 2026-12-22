with

votos as (
    select * from {{ ref('stg_voto') }}
),

votacoes as (
    select votacao_id, votacao_sk, data, resultado_categoria
    from {{ ref('dim_votacao') }}
    where resultado_categoria <> 'invalida'
),

nomes_resolvidos as (
    select nome_normalizado, vereador_sk
    from {{ ref('int_nomes_resolvidos') }}
),

logical as (
    select
        vt.voto_sk,
        v.votacao_sk,
        n.vereador_sk,
        vt.votacao_id,
        v.data,
        vt.nome_encontrado,
        vt.partido_sigla,
        vt.voto,
        vt.voto_original,
        -- Votou do lado que venceu: "sim" em aprovada ou "não" em rejeitada.
        case
            when v.resultado_categoria = 'aprovado' and vt.voto = 'sim' then true
            when v.resultado_categoria = 'rejeitado' and vt.voto = 'nao' then true
            when vt.voto in ('sim', 'nao') and v.resultado_categoria in ('aprovado', 'rejeitado') then false
        end as votou_com_resultado,
        vt._source_url
    from votos as vt
    inner join votacoes as v
        on vt.votacao_id = v.votacao_id
    left join nomes_resolvidos as n
        on vt.nome_normalizado = n.nome_normalizado
),

final as (
    select * from logical
)

select * from final
