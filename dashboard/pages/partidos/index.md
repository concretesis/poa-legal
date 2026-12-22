---
title: Partidos
description: Faltas, propostas e gastos por partido na Câmara de Porto Alegre. Site independente, com link para a fonte oficial.
og:
  title: "Partidos na Câmara de Porto Alegre | POA Legal"
hide_toc: true
sidebar_position: 2
---

<script>
	import { axisBRL } from '../../components/ptBRNumbers.js';
	import { fill } from '../../components/queryState.js';
</script>

```sql periodos_partidos
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
),
faltas_per as (
  select distinct periodo, sessoes_ano from cmpa.efetividade_ano
),
gasto_per as (
  select
    strftime(min(mg.competencia), '%m/%Y') as comp_ini,
    strftime(max(mg.competencia), '%m/%Y') as comp_fim
  from cmpa.mart_gastos_vereador mg, ano_ref
  where mg.ano = ano_ref.ano
)
select
  printf('%d', cast(ano_ref.ano as bigint)) as ano_referencia,
  faltas_per.periodo as periodo_faltas,
  faltas_per.sessoes_ano as sessoes_ano,
  gasto_per.comp_ini || ' a ' || gasto_per.comp_fim as periodo_gastos
from ano_ref, faltas_per, gasto_per
```

<span class="cs-kicker">CS // CMPA · BANCADAS E FILIAÇÕES</span>

Indicadores agregados por bancada partidária e histórico de trocas de filiação observadas na legislatura. Todos os gráficos usam a mesma cor para evitar associação visual partidária.

<DataNotice queries={[periodos_partidos, resumo_partidos, faltas_por_partido, producao_por_partido, gastos_por_partido, trocas_partido]} />

<WhenLoaded queries={[periodos_partidos]}>

**Períodos considerados:** Faltas de **{periodos_partidos[0]?.periodo_faltas}** ({periodos_partidos[0]?.sessoes_ano} sessões) · Produção legislativa de **{periodos_partidos[0]?.ano_referencia}** · Gastos QBM de **{periodos_partidos[0]?.periodo_gastos}**.

</WhenLoaded>

```sql resumo_partidos
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
),
bancada as (
  select
    partido_sigla_atual as partido_sigla,
    count(*) filter (where situacao_atual in ('titular', 'suplente_em_exercicio')) as vereadores_ativos,
    count(*) filter (where situacao_atual = 'licenciado') as vereadores_licenciados
  from cmpa.dim_vereador
  where partido_sigla_atual is not null
  group by 1
),
faltas_partido as (
  select
    partido_sigla,
    cast(sum(faltas) as double) / nullif(sum(sessoes_devidas), 0) as taxa_faltas
  from cmpa.mart_efetividade_vereador
  where partido_sigla is not null
    and ano = (select max(ano) from cmpa.efetividade_ano)
  group by 1
  -- Sigla que só teve suplente de passagem fica sem percentual.
  having sum(sessoes_periodo) >= (select ceil(max(sessoes_ano) * 0.5) from cmpa.efetividade_ano)
),
prop_partido as (
  select
    p.partido_sigla,
    sum(p.total_proposicoes) as proposicoes_ano,
    sum(p.proposicoes_autor_principal) as autor_principal_ano,
    sum(p.proposicoes_virou_lei) as leis_ano
  from cmpa.mart_producao_legislativa p, ano_ref
  where p.ano = ano_ref.ano
    and p.partido_sigla is not null
  group by 1
),
gasto_partido as (
  select partido_sigla, sum(valor) as gasto_ano
  from (
    select partido_sigla, ano, valor_total as valor from cmpa.mart_gastos_vereador
    union all
    select partido_sigla, ano, gasto_mes from cmpa.gasto_zero
  ) g, ano_ref
  where g.ano = ano_ref.ano
    and partido_sigla is not null
  group by 1
),
partidos_com_dados as (
  select partido_sigla from bancada where vereadores_ativos > 0 or vereadores_licenciados > 0
  union
  select partido_sigla from faltas_partido
  union
  select partido_sigla from prop_partido
  union
  select partido_sigla from gasto_partido
)
select
  d.partido_sigla as sigla,
  coalesce(dp.nome, d.partido_sigla) as nome_partido,
  coalesce(b.vereadores_ativos, 0) as vereadores_em_exercicio,
  coalesce(b.vereadores_licenciados, 0) as licenciados,
  pr.taxa_faltas,
  coalesce(pp.proposicoes_ano, 0) as proposicoes_ano,
  coalesce(pp.autor_principal_ano, 0) as autor_principal_ano,
  coalesce(pp.leis_ano, 0) as leis_ano,
  gp.gasto_ano,
  'https://www.camarapoa.rs.gov.br/vereadores' as url_fonte
from partidos_com_dados d
left join cmpa.dim_partido dp on d.partido_sigla = dp.sigla
left join bancada b on d.partido_sigla = b.partido_sigla
left join faltas_partido pr on d.partido_sigla = pr.partido_sigla
left join prop_partido pp on d.partido_sigla = pp.partido_sigla
left join gasto_partido gp on d.partido_sigla = gp.partido_sigla
order by vereadores_em_exercicio desc, proposicoes_ano desc, d.partido_sigla asc
```

```sql faltas_por_partido
select
  sigla,
  taxa_faltas
from ${resumo_partidos}
where taxa_faltas is not null
order by taxa_faltas desc, sigla asc
```

```sql producao_por_partido
select
  sigla,
  proposicoes_ano
from ${resumo_partidos}
where proposicoes_ano > 0
order by proposicoes_ano desc, sigla asc
```

```sql gastos_por_partido
select
  sigla,
  gasto_ano
from ${resumo_partidos}
where gasto_ano > 0
order by gasto_ano desc, sigla asc
```

<Grid cols=2>
  <div>
  <WhenLoaded queries={[faltas_por_partido]}>

  <BarChart
    data={faltas_por_partido}
    x=sigla
    y=taxa_faltas
    yFmt="pct1"
    yMin=0
    swapXY=true
    fillColor="info"
    title="Faltas em sessões por partido"
    subtitle="Parcela das sessões, sem contar licenças{fill`, ${periodos_partidos[0]?.periodo_faltas}`}"
  />

  </WhenLoaded>
  <ChartNote data={faltas_por_partido} source={resumo_partidos} table="resumo_partidos" label="tabela consolidada por partido" />
  </div>
  <div>
  <WhenLoaded queries={[producao_por_partido]}>

  <BarChart
    data={producao_por_partido}
    x=sigla
    y=proposicoes_ano
    yFmt="#,##0"
    swapXY=true
    fillColor="info"
    title="Proposições por partido{fill` (${periodos_partidos[0]?.ano_referencia})`}"
    subtitle="Autoria e coautoria no ano"
  />

  </WhenLoaded>
  <ChartNote data={producao_por_partido} source={resumo_partidos} table="resumo_partidos" label="tabela consolidada por partido" />
  </div>
</Grid>

<WhenLoaded queries={[gastos_por_partido]}>

<BarChart
  data={gastos_por_partido}
  x=sigla
  y=gasto_ano
  yFmt="brl2"
  echartsOptions={{ xAxis: { axisLabel: { formatter: axisBRL } } }}
  swapXY=true
  rightPadding=36
  fillColor="info"
  title="Gasto líquido QBM por partido{fill` (${periodos_partidos[0]?.ano_referencia})`}"
  subtitle="{fill`Período: ${periodos_partidos[0]?.periodo_gastos} `}(cor uniforme neutra)"
/>

</WhenLoaded>

<ChartNote data={gastos_por_partido} source={resumo_partidos} table="resumo_partidos" label="tabela consolidada por partido" />

## Consolidado por partido

<CsTable
  data={resumo_partidos}
  name="resumo_partidos"
  caption="Faltas{fill` (${periodos_partidos[0]?.periodo_faltas})`}, proposições{fill` (${periodos_partidos[0]?.ano_referencia})`} e gastos{fill` (${periodos_partidos[0]?.periodo_gastos})`} por partido"
  columns={[
    { id: 'sigla', title: 'Sigla', rowHeader: true },
    { id: 'nome_partido', title: 'Partido', wrap: true },
    { id: 'vereadores_em_exercicio', title: 'Em exercício', format: 'int' },
    { id: 'taxa_faltas', title: '% de faltas', format: 'pct1', description: 'Faltas em sessões ordinárias e extraordinárias sobre as sessões a que os vereadores do partido deviam ir, sem contar licenças. Fica vazio para siglas que só tiveram suplentes de passagem.' },
    { id: 'proposicoes_ano', title: 'Proposições', format: 'int', bar: true },
    { id: 'leis_ano', title: 'Viraram lei', format: 'int' },
    { id: 'gasto_ano', title: 'Gasto QBM', format: 'brl', empty: 'Sem registro', description: 'Soma líquida de débitos na Quota Básica Mensal (QBM) dos parlamentares do partido no ano, descontados estornos. Vereadores sem registro na cota não entram na soma.' },
    { id: 'url_fonte', title: 'Fonte', type: 'link', text: 'CMPA ↗' }
  ]}
/>

---

## Trocas de partido observadas na legislatura

Registros de mudança de sigla detectados entre snapshots da listagem de vereadores e falas nominais nos anais das sessões plenárias.

```sql trocas_partido
with seq as (
  select
    vp.vereador_id,
    v.nome_parlamentar,
    lag(vp.partido_sigla) over (partition by vp.vereador_sk order by vp.valido_de) as partido_anterior,
    vp.partido_sigla as partido_novo,
    vp.valido_de as data_observada,
    strftime(vp.valido_de, '%d/%m/%Y') as data_observada_fmt,
    case vp.fonte_evidencia
      when 'snapshot_site' then 'Site da CMPA'
      when 'anais' then 'Anais (PDF)'
      else vp.fonte_evidencia
    end as evidencia,
    coalesce(v.url_perfil, 'https://www.camarapoa.rs.gov.br/vereadores') as url_fonte
  from cmpa.dim_vereador_partido vp
  join cmpa.dim_vereador v on vp.vereador_sk = v.vereador_sk
)
select
  nome_parlamentar,
  '/vereadores/' || vereador_id as link_perfil,
  partido_anterior,
  partido_novo,
  data_observada_fmt,
  strftime(data_observada, '%Y-%m-%d') as data_ordem,
  evidencia,
  url_fonte
from seq
where partido_anterior is not null
  and partido_anterior <> partido_novo
order by data_observada desc, nome_parlamentar asc
```

<CsTable
  data={trocas_partido}
  name="trocas_partido"
  caption="Trocas de partido observadas na legislatura"
  emptyMessage="Nenhuma troca de partido registrada no período coletado."
  columns={[
    { id: 'link_perfil', title: 'Vereador', type: 'link', label: 'nome_parlamentar', rowHeader: true },
    { id: 'partido_anterior', title: 'Partido anterior' },
    { id: 'partido_novo', title: 'Partido novo' },
    { id: 'data_observada_fmt', title: 'Data observada', sortBy: 'data_ordem' },
    { id: 'evidencia', title: 'Evidência' },
    { id: 'url_fonte', title: 'Fonte', type: 'link', text: 'CMPA ↗' }
  ]}
/>
