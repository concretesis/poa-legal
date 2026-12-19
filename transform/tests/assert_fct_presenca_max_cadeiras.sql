{{ config(severity = 'error') }}

select
    sessao_sk,
    count(*) filter (where presente) as qtd_presentes
from {{ ref('fct_presenca') }}
group by sessao_sk
having count(*) filter (where presente) > 36
