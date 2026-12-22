-- Meses de cota dos vereadores que passaram o ano inteiro sem debito e com gasto 0,00
-- informado pela Camara. As paginas somam estas linhas a mart_gastos_vereador para
-- mostrar zero; quem nao esta em nenhuma das duas fica "Sem registro".
select
  c.vereador_sk,
  c.vereador_id,
  v.partido_sigla_atual as partido_sigla,
  c.ano,
  c.competencia,
  c.gastos_mes_portal as gasto_mes,
  c.quota_mes as cota_mes
from read_parquet('../data/export/mart_cota_vereador.parquet') c
join read_parquet('../data/export/dim_vereador.parquet') v on c.vereador_sk = v.vereador_sk
qualify sum(c.qtd_debitos) over (partition by c.vereador_sk, c.ano) = 0
  and max(c.gastos_mes_portal) over (partition by c.vereador_sk, c.ano) = 0
