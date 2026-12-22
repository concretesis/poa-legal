-- Faltas por vereador no último ano com relatório publicado. Todas as páginas leem daqui.
with relatorios as (
  select * from read_parquet('../data/export/dim_relatorio_efetividade.parquet')
),
periodo as (
  select
    ano,
    sum(total_sessoes) as sessoes_ano,
    month(min(mes)) as mes_ini,
    month(max(mes)) as mes_fim
  from relatorios
  where ano = (select max(ano) from relatorios)
  group by ano
),
meses as (
  select ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto',
    'setembro', 'outubro', 'novembro', 'dezembro'] as nomes
)
select
  m.vereador_sk,
  m.vereador_id,
  m.nome_parlamentar,
  p.ano,
  case
    when p.mes_ini = p.mes_fim then meses.nomes[p.mes_ini]
    else meses.nomes[p.mes_ini] || ' a ' || meses.nomes[p.mes_fim]
  end || ' de ' || p.ano as periodo,
  cast(max(p.sessoes_ano) as integer) as sessoes_ano,
  cast(sum(m.sessoes_periodo) as integer) as sessoes_periodo,
  cast(sum(m.sessoes_devidas) as integer) as sessoes_devidas,
  cast(sum(m.sessoes_licenca) as integer) as sessoes_licenca,
  cast(sum(m.sessoes_justificadas) as integer) as sessoes_justificadas,
  cast(sum(m.faltas) as integer) as faltas,
  cast(sum(m.faltas_comissao) as integer) as faltas_comissao,
  cast(sum(m.faltas) as double) / nullif(sum(m.sessoes_devidas), 0) as taxa_faltas,
  -- Suplente de passagem não entra em comparação nem em destaque.
  sum(m.sessoes_periodo) >= ceil(max(p.sessoes_ano) * 0.5) and sum(m.sessoes_devidas) > 0 as comparavel
from read_parquet('../data/export/mart_efetividade_vereador.parquet') m
join periodo p on m.ano = p.ano
cross join meses
group by all
