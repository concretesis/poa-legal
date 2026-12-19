{{ config(severity = 'error') }}

select
    sessao_sk,
    sessao_id,
    data
from {{ ref('dim_sessao') }}
where data < date '2017-01-01'
    or data > current_date
