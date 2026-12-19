{{ config(severity = 'error') }}

select
    vereador_sk,
    count(*) filter (where atual) as qtd_atual
from {{ ref('dim_vereador_partido') }}
group by vereador_sk
having count(*) filter (where atual) <> 1
