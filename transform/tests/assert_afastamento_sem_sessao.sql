{{ config(severity = 'warn') }}

-- Quem está em licença para cargo público, ou perdeu o mandato, não tem sessão a cumprir. Linha
-- aqui indica retorno ainda não lançado em seed_afastamentos ou troca que falta em
-- seed_efetividade_exercicio. Só olha meses inteiros dentro do afastamento.
select
    a.vereador_id,
    a.tipo,
    a.data_inicio,
    a.data_fim,
    e.mes,
    e.sessoes_periodo
from {{ ref('dim_vereador_afastamento') }} as a
inner join {{ ref('mart_efetividade_vereador') }} as e
    on a.vereador_sk = e.vereador_sk
where a.tipo in ('licenca_cargo_publico', 'mandato_encerrado')
    and e.mes >= a.data_inicio
    and last_day(e.mes) <= coalesce(a.data_fim, date '9999-12-31')
    and e.sessoes_periodo > 0
