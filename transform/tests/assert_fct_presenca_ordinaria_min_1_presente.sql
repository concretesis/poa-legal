{{ config(severity = 'error') }}

with

sessoes_ordinarias_esperadas as (
    select
        sessao_sk,
        sessao_id,
        data
    from {{ ref('dim_sessao') }}
    where tipo = 'ordinaria'
        and not declaratoria
        and tem_presenca_disponivel
),

presentes_por_sessao as (
    select
        sessao_sk,
        count(*) filter (where presente) as qtd_presentes
    from {{ ref('fct_presenca') }}
    group by sessao_sk
)

select
    s.sessao_sk,
    s.sessao_id,
    s.data,
    coalesce(p.qtd_presentes, 0) as qtd_presentes
from sessoes_ordinarias_esperadas as s
left join presentes_por_sessao as p
    on s.sessao_sk = p.sessao_sk
where coalesce(p.qtd_presentes, 0) < 1
