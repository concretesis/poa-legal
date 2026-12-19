{{ config(severity = 'error') }}

select
    gasto_sk,
    lancamento_id,
    vereador_sk,
    competencia,
    valor
from {{ ref('fct_gasto') }}
where valor is null or valor <= 0
