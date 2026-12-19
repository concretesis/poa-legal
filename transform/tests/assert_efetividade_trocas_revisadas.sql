{{ config(severity = 'warn') }}

-- Mais de 35 nomes na tabela I significa troca no meio do mês: as datas vão para o seed.
with

meses as (
    select
        ano,
        mes,
        count(*) as nomes
    from {{ ref('stg_efetividade_vereador') }}
    where not suplente
    group by ano, mes
    having count(*) > 35
)

select m.*
from meses as m
left join {{ ref('seed_efetividade_exercicio') }} as s
    on m.ano = s.ano
    and m.mes = s.mes
where s.vereador_id is null
