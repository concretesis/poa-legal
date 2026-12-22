-- Só tem situação atual quem está na listagem mais recente, e quem é substituído não está em exercício.
with

ultima_listagem as (
    select vereador_id, nome_normalizado, substituindo
    from {{ ref('stg_vereador_snapshot') }}
    where origem_html = 'listagem'
    qualify coletado_em = max(coletado_em) over ()
)

select v.vereador_id, v.situacao_atual
from {{ ref('dim_vereador') }} as v
where v.situacao_atual is not null
    and v.vereador_id not in (select vereador_id from ultima_listagem)

union all

select v.vereador_id, v.situacao_atual
from {{ ref('dim_vereador') }} as v
inner join ultima_listagem as s
    on v.nome_normalizado = {{ normalizar_nome('s.substituindo') }}
where v.situacao_atual in ('titular', 'suplente_em_exercicio')
