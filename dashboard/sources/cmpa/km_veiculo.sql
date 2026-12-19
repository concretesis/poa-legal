-- Quilometros indenizados por vereador e mes. Todas as paginas leem daqui.
-- limite_km: art. 25, par. 2o, da Resolucao de Mesa e Liderancas 23/2013.
select
  v.vereador_id,
  v.nome_parlamentar,
  coalesce(v.partido_sigla_atual, '—') as partido,
  g.competencia,
  cast(sum(g.quantidade) as integer) as km,
  cast(sum(g.valor) as double) as valor,
  1900 as limite_km,
  sum(g.quantidade) >= 1900 as no_limite,
  min(g.url_origem) as url_fonte
from read_parquet('../data/export/fct_gasto.parquet') g
join read_parquet('../data/export/dim_vereador.parquet') v on g.vereador_sk = v.vereador_sk
where g.categoria = 'Indenização por Uso de Veículo Particular'
  and g.quantidade is not null
group by all
