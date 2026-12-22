{{ config(severity = 'warn') }}

-- O texto das notas é livre: cada nota nova precisa ser lida, lançada nos seeds se mudar o
-- exercício do mandato e marcada como conferida pelo hash. A mesma nota se repete por meses e só
-- avisa uma vez. Relatório sem nenhuma nota também avisa: o layout do PDF pode ter mudado.
select
    n.nota_hash,
    min(make_date(n.ano, n.mes, 1)) as primeiro_mes,
    n.texto
from {{ ref('stg_efetividade_nota') }} as n
left join {{ ref('seed_efetividade_notas_revisadas') }} as s
    on n.nota_hash = s.nota_hash
where s.nota_hash is null
group by n.nota_hash, n.texto

union all

select
    null as nota_hash,
    r.mes as primeiro_mes,
    'relatório sem nota lida' as texto
from {{ ref('dim_relatorio_efetividade') }} as r
left join {{ ref('stg_efetividade_nota') }} as n
    on r.ano = n.ano
    and r.mes_numero = n.mes
where n.nota_hash is null
