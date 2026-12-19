---
title: Partidos
description: Faltas, propostas e gastos por partido na Câmara de Porto Alegre. Site independente, com link para a fonte oficial.
og:
  title: "Partidos na Câmara de Porto Alegre | POA Legal"
full_width: true
hide_toc: true
sidebar_position: 2
---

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

**Períodos considerados:** Faltas de **{periodos_partidos[0]?.periodo_faltas}** ({periodos_partidos[0]?.sessoes_ano} sessões) · Produção legislativa de **{periodos_partidos[0]?.ano_referencia}** · Gastos QBM de **{periodos_partidos[0]?.periodo_gastos}**.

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
  select
    g.partido_sigla,
    sum(g.valor_total) as gasto_ano
  from cmpa.mart_gastos_vereador g, ano_ref
  where g.ano = ano_ref.ano
    and g.partido_sigla is not null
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
  coalesce(gp.gasto_ano, 0.0) as gasto_ano,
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
  <BarChart
    data={faltas_por_partido}
    x=sigla
    y=taxa_faltas
    yFmt="pct1"
    yMin=0
    swapXY=true
    fillColor="info"
    title="Faltas em sessões por partido"
    subtitle="Parcela das sessões, sem contar licenças, {periodos_partidos[0]?.periodo_faltas}"
  />
  <BarChart
    data={producao_por_partido}
    x=sigla
    y=proposicoes_ano
    yFmt="#,##0"
    swapXY=true
    fillColor="info"
    title="Proposições por partido ({periodos_partidos[0]?.ano_referencia})"
    subtitle="Autoria e coautoria no ano"
  />
</Grid>

<BarChart
  data={gastos_por_partido}
  x=sigla
  y=gasto_ano
  yFmt="brl0k"
  swapXY=true
  fillColor="info"
  title="Gasto líquido QBM por partido ({periodos_partidos[0]?.ano_referencia})"
  subtitle="Período: {periodos_partidos[0]?.periodo_gastos} (cor uniforme neutra)"
/>

## Consolidado por partido

<DataTable data={resumo_partidos} sortable=true rows=30>
  <Column id=sigla title="Sigla" />
  <Column id=nome_partido title="Partido" />
  <Column id=vereadores_em_exercicio title="Em exercício" fmt="#,##0" />
  <Column id=taxa_faltas title="% de faltas" fmt="pct1" description="Faltas em sessões ordinárias e extraordinárias sobre as sessões a que os vereadores do partido deviam ir, sem contar licenças. Fica vazio para siglas que só tiveram suplentes de passagem." />
  <Column id=proposicoes_ano title="Proposições ({periodos_partidos[0]?.ano_referencia})" contentType=bar fmt="#,##0" barColor="var(--cs-bar-info)" backgroundColor="var(--cs-bar-track)" />
  <Column id=leis_ano title="Viraram lei ({periodos_partidos[0]?.ano_referencia})" fmt="#,##0" />
  <Column id=gasto_ano title="Gasto QBM ({periodos_partidos[0]?.ano_referencia})" fmt="brl2" description="Soma líquida de débitos na Quota Básica Mensal (QBM) dos parlamentares do partido no ano, descontados estornos." />
  <Column id=url_fonte title="Fonte" contentType=link linkLabel="CMPA ↗" openInNewTab=true />
</DataTable>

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
  evidencia,
  url_fonte
from seq
where partido_anterior is not null
  and partido_anterior <> partido_novo
order by data_observada desc, nome_parlamentar asc
```

<DataTable data={trocas_partido} emptySet=pass emptyMessage="Nenhuma troca de partido registrada no período coletado.">
  <Column id=link_perfil title="Vereador" contentType=link linkLabel=nome_parlamentar />
  <Column id=partido_anterior title="Partido anterior" />
  <Column id=partido_novo title="Partido novo" />
  <Column id=data_observada_fmt title="Data observada" />
  <Column id=evidencia title="Evidência" />
  <Column id=url_fonte title="Fonte" contentType=link linkLabel="CMPA ↗" openInNewTab=true />
</DataTable>
