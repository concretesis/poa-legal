{{ config(severity = 'error') }}

select
    a.vereador_sk,
    a.vereador_partido_sk as periodo_a_sk,
    b.vereador_partido_sk as periodo_b_sk,
    a.valido_de as a_inicio,
    a.valido_ate as a_fim,
    b.valido_de as b_inicio,
    b.valido_ate as b_fim
from {{ ref('dim_vereador_partido') }} as a
inner join {{ ref('dim_vereador_partido') }} as b
    on a.vereador_sk = b.vereador_sk
    and a.vereador_partido_sk < b.vereador_partido_sk
    and a.valido_de <= coalesce(b.valido_ate, date '9999-12-31')
    and b.valido_de <= coalesce(a.valido_ate, date '9999-12-31')
