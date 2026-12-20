---
hide_toc: true
sidebar_link: false
---

```sql vereador_info
select
  v.vereador_sk,
  v.vereador_id,
  v.nome_parlamentar,
  coalesce(v.nome_civil, v.nome_parlamentar) as nome_civil,
  coalesce(v.partido_sigla_atual, 'Não informado') as partido_atual,
  case v.situacao_atual
    when 'titular' then 'Titular'
    when 'suplente_em_exercicio' then 'Suplente em exercício'
    when 'licenciado' then 'Licenciado'
    else 'Registro histórico / coautoria'
  end as situacao_label,
  v.substituindo,
  v.mandato_coletivo,
  v.url_foto,
  v.situacao_atual is not null as em_atividade,
  coalesce(v.url_perfil, 'https://www.camarapoa.rs.gov.br/vereadores') as url_perfil_fonte,
  strftime(v.primeira_aparicao, '%d/%m/%Y') as primeira_aparicao,
  strftime(v.ultima_aparicao, '%d/%m/%Y') as ultima_aparicao
from cmpa.dim_vereador v
where v.vereador_id = '${params.vereador_id}'
```

```sql vereador_kpis
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
),
falt as (
  select
    sum(e.faltas) as faltas,
    sum(e.sessoes_devidas) as sessoes_devidas,
    sum(e.faltas_comissao) as faltas_comissao,
    cast(sum(e.faltas) as double) / nullif(sum(e.sessoes_devidas), 0) as taxa_faltas,
    strftime(min(e.mes), '%m/%Y') as falt_ini,
    strftime(max(e.mes), '%m/%Y') as falt_fim
  from cmpa.mart_efetividade_vereador e
  where e.vereador_id = '${params.vereador_id}'
),
prop as (
  select
    coalesce(sum(pr.total_proposicoes), 0) as total_proposicoes,
    coalesce(sum(pr.proposicoes_virou_lei), 0) as total_leis,
    min(pr.ano) as prop_ano_ini,
    max(pr.ano) as prop_ano_fim
  from cmpa.mart_producao_legislativa pr
  where pr.vereador_id = '${params.vereador_id}'
),
gasto_total_hist as (
  select
    coalesce(sum(g.valor_total), 0.0) as total_gasto,
    strftime(min(g.competencia), '%m/%Y') as gasto_ini,
    strftime(max(g.competencia), '%m/%Y') as gasto_fim
  from cmpa.mart_gastos_vereador g
  where g.vereador_id = '${params.vereador_id}'
),
gasto_ano_mensal as (
  select
    g.competencia,
    sum(g.valor_total) as gasto_mes,
    max(g.quota_mes) as cota_mes
  from cmpa.mart_gastos_vereador g, ano_ref
  where g.vereador_id = '${params.vereador_id}'
    and g.ano = ano_ref.ano
  group by 1
),
gasto_ano_resumo as (
  select
    coalesce(sum(gasto_mes), 0.0) as gasto_ano,
    coalesce(sum(cota_mes), 0.0) as cota_ano,
    round((coalesce(sum(gasto_mes), 0.0) / nullif(sum(cota_mes), 0)) * 100.0, 1) as uso_cota_pct
  from gasto_ano_mensal
)
select
  printf('%d', cast(ano_ref.ano as bigint)) as ano_referencia,
  falt.faltas,
  coalesce(round(falt.taxa_faltas * 100.0, 1), 0.0) as faltas_pct,
  case when falt.taxa_faltas is null then 'Sem registro' else replace(printf('%.1f%%', falt.taxa_faltas * 100.0), '.', ',') end as faltas_txt,
  case
    when falt.sessoes_devidas > 0 then printf('%d de %d sessões, sem contar licenças', cast(falt.faltas as bigint), cast(falt.sessoes_devidas as bigint))
    else 'Sem sessões nos relatórios de efetividade'
  end as faltas_subtext,
  printf('%d', cast(coalesce(falt.faltas_comissao, 0) as bigint)) as faltas_comissao,
  coalesce(falt.falt_ini || ' a ' || falt.falt_fim, 'sem relatório de efetividade') as periodo_faltas,
  prop.total_proposicoes,
  prop.total_leis,
  coalesce(round((cast(prop.total_leis as double) / nullif(prop.total_proposicoes, 0)) * 100.0, 1), 0.0) as lei_pct,
  case when prop.total_proposicoes > 0 then replace(printf('%.1f%%', (cast(prop.total_leis as double) / prop.total_proposicoes) * 100.0), '.', ',') else '0,0%' end as lei_txt,
  printf('%d de %d proposições viraram lei', cast(prop.total_leis as bigint), cast(prop.total_proposicoes as bigint)) as lei_subtext,
  case
    when prop.prop_ano_ini is null then 'Sem proposições registradas'
    when prop.prop_ano_ini = prop.prop_ano_fim then printf('%d', cast(prop.prop_ano_ini as bigint))
    else printf('%d', cast(prop.prop_ano_ini as bigint)) || '–' || printf('%d', cast(prop.prop_ano_fim as bigint))
  end as periodo_proposicoes,
  gasto_total_hist.total_gasto,
  coalesce(gasto_total_hist.gasto_ini || ' a ' || gasto_total_hist.gasto_fim, 'Sem lançamentos QBM') as periodo_gastos,
  coalesce(gasto_ano_resumo.uso_cota_pct, 0.0) as uso_cota_pct,
  case when gasto_ano_resumo.cota_ano > 0 then replace(printf('%.1f%%', gasto_ano_resumo.uso_cota_pct), '.', ',') else '0,0%' end as uso_cota_txt,
  case
    when gasto_ano_resumo.cota_ano > 0 then translate(format('R$ {:,.2f} de R$ {:,.2f}', cast(gasto_ano_resumo.gasto_ano as double), cast(gasto_ano_resumo.cota_ano as double)), ',.', '.,') || ' de cota nos meses com débito'
    else 'Sem débitos QBM registrados no ano'
  end as uso_cota_subtext
from ano_ref, falt, prop, gasto_total_hist, gasto_ano_resumo
```

```sql vereador_badges
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
),
prop_all as (
  select
    mp.vereador_sk,
    sum(mp.total_proposicoes) as props,
    sum(mp.proposicoes_virou_lei) as leis,
    cast(sum(mp.proposicoes_virou_lei) as double) / nullif(sum(mp.total_proposicoes), 0) as taxa_lei
  from cmpa.mart_producao_legislativa mp, ano_ref
  where mp.ano = ano_ref.ano
  group by 1
),
gasto_mensal as (
  select
    mg.vereador_sk,
    mg.competencia,
    sum(mg.valor_total) as gasto_mes
  from cmpa.mart_gastos_vereador mg, ano_ref
  where mg.ano = ano_ref.ano
  group by 1, 2
),
gasto_all as (
  select
    v.vereador_sk,
    v.situacao_atual,
    coalesce(sum(gm.gasto_mes), 0.0) as gasto_ano
  from cmpa.dim_vereador v
  left join gasto_mensal gm on v.vereador_sk = gm.vereador_sk
  group by 1, 2
),
troca_all as (
  select vereador_sk, count(distinct partido_sigla) as qtd_partidos
  from cmpa.dim_vereador_partido
  group by 1
),
alvo as (
  select
    v.vereador_sk,
    v.situacao_atual,
    e.faltas,
    e.sessoes_devidas,
    e.comparavel,
    pr.props,
    pr.leis,
    pr.taxa_lei,
    g.gasto_ano,
    coalesce(t.qtd_partidos, 0) as qtd_partidos,
    ano_ref.ano as ano_ref
  from cmpa.dim_vereador v
  cross join ano_ref
  left join cmpa.efetividade_ano e on v.vereador_sk = e.vereador_sk
  left join prop_all pr on v.vereador_sk = pr.vereador_sk
  left join gasto_all g on v.vereador_sk = g.vereador_sk
  left join troca_all t on v.vereador_sk = t.vereador_sk
  where v.vereador_id = '${params.vereador_id}'
),
ext as (
  select
    (select max(faltas) from cmpa.efetividade_ano where comparavel) as max_faltas,
    (select max(props) from prop_all) as max_props,
    (select max(leis) from prop_all) as max_leis,
    (select max(taxa_lei) from prop_all where props >= 5) as max_taxa_lei,
    (select max(gasto_ano) from gasto_all where situacao_atual in ('titular', 'suplente_em_exercicio')) as max_gasto,
    (select min(gasto_ano) from gasto_all where situacao_atual in ('titular', 'suplente_em_exercicio') and gasto_ano > 0) as min_gasto_pos
)
select badge_label, badge_detail, badge_tone, badge_icon, ordem from (
  select
    'Nenhuma falta' as badge_label,
    printf('%d sessões em %d', cast(sessoes_devidas as bigint), cast(ano_ref as bigint)) as badge_detail,
    'positive' as badge_tone,
    'check' as badge_icon,
    1 as ordem
  from alvo where comparavel and faltas = 0
  union all
  select
    'Mais faltas',
    printf('%d em %d', cast(faltas as bigint), cast(ano_ref as bigint)),
    'danger',
    'alert',
    2
  from alvo, ext where comparavel and faltas > 0 and faltas = ext.max_faltas
  union all
  select
    'Mais leis sancionadas',
    printf('%d em %d', cast(leis as bigint), cast(ano_ref as bigint)),
    'positive',
    'law',
    3
  from alvo, ext where leis is not null and leis > 0 and leis = ext.max_leis
  union all
  select
    'Mais proposições',
    printf('%d em %d', cast(props as bigint), cast(ano_ref as bigint)),
    'info',
    'doc',
    4
  from alvo, ext where props is not null and props > 0 and props = ext.max_props
  union all
  select
    'Maior taxa de conversão',
    replace(printf('%.1f%% em %d', taxa_lei * 100.0, cast(ano_ref as bigint)), '.', ','),
    'positive',
    'law',
    5
  from alvo, ext where props >= 5 and taxa_lei >= ext.max_taxa_lei - 0.0001
  union all
  select
    'Maior gasto QBM',
    printf('%d', cast(ano_ref as bigint)),
    'danger',
    'coin',
    6
  from alvo, ext where situacao_atual in ('titular', 'suplente_em_exercicio') and gasto_ano > 0 and gasto_ano >= ext.max_gasto - 0.01
  union all
  select
    'Menor gasto QBM',
    printf('%d', cast(ano_ref as bigint)),
    'positive',
    'coin',
    7
  from alvo, ext where situacao_atual in ('titular', 'suplente_em_exercicio') and gasto_ano > 0 and gasto_ano <= ext.min_gasto_pos + 0.01
  union all
  select
    'Sem gasto QBM',
    printf('R$ 0 em %d', cast(ano_ref as bigint)),
    'neutral',
    'zero',
    8
  from alvo where situacao_atual in ('titular', 'suplente_em_exercicio') and coalesce(gasto_ano, 0) <= 0
  union all
  select
    'Troca de partido',
    printf('%d siglas registradas', cast(qtd_partidos as bigint)),
    'info',
    'swap',
    9
  from alvo where qtd_partidos > 1
)
order by ordem asc
```

<PageMeta
  title="{vereador_info[0]?.nome_parlamentar ?? 'Vereador'} | POA Legal"
  description="Faltas, propostas, gastos e quilometragem de {vereador_info[0]?.nome_parlamentar ?? 'cada vereador'} na Câmara de Porto Alegre. Site independente, com link para a fonte oficial."
/>

<span class="cs-kicker">CS // CMPA · PERFIL PARLAMENTAR</span>

# {vereador_info[0]?.nome_parlamentar ?? params.vereador_id}

{#if vereador_info.length > 0 && vereador_info[0].url_foto}
<Image url={vereador_info[0].url_foto} description="Foto oficial de {vereador_info[0].nome_parlamentar}" width="110px" align="left" border=true />
{/if}

- **Nome civil:** {vereador_info[0]?.nome_civil}
- **Partido atual:** {vereador_info[0]?.partido_atual}
- **Situação:** {vereador_info[0]?.situacao_label}{#if vereador_info.length > 0 && vereador_info[0].substituindo} (substituindo {vereador_info[0].substituindo}){/if}
- **Observado nas coletas:** {vereador_info[0]?.primeira_aparicao} a {vereador_info[0]?.ultima_aparicao}
- **Fontes oficiais:** <Link url={vereador_info[0]?.url_perfil_fonte} label="Perfil na CMPA ↗" newTab=true /> · <a href="https://transparencia.camarapoa.rs.gov.br/gastos/vereadores" target="_blank" rel="noopener noreferrer">Extrato QBM (Transparência CMPA) ↗</a> · [Voltar para vereadores](/vereadores)

{#if vereador_info[0]?.em_atividade}
<WriteLink topic="bairro" office={params.vereador_id} />
{/if}

{#if vereador_badges.length > 0}
<div class="cs-badge-row" aria-label="Badges factuais do parlamentar">
{#each vereador_badges as b}
  <BadgePill label={b.badge_label} detail={b.badge_detail} tone={b.badge_tone} icon={b.badge_icon} />
{/each}
</div>
{/if}

<Grid cols=4>
  <BigValue
    data={vereador_kpis}
    value=faltas
    title="Faltas em sessões"
    fmt="#,##0"
    description="Período: {vereador_kpis[0]?.periodo_faltas}. Em comissões permanentes: {vereador_kpis[0]?.faltas_comissao}."
    link="https://transparencia.camarapoa.rs.gov.br/vereadores/efetividade"
  />
  <BigValue
    data={vereador_kpis}
    value=total_proposicoes
    title="Proposições"
    fmt="#,##0"
    description="Período: {vereador_kpis[0]?.periodo_proposicoes} (autoria e coautoria)"
    link="https://www.camarapoa.rs.gov.br/processos"
  />
  <BigValue
    data={vereador_kpis}
    value=total_leis
    title="Convertidas em lei"
    fmt="#,##0"
    description="Período: {vereador_kpis[0]?.periodo_proposicoes}"
    link="https://www.camarapoa.rs.gov.br/processos"
  />
  <BigValue
    data={vereador_kpis}
    value=total_gasto
    title="Gasto QBM acumulado"
    fmt="brl2"
    description="Período: {vereador_kpis[0]?.periodo_gastos} (débito líquido)"
    link="https://transparencia.camarapoa.rs.gov.br/gastos/vereadores"
  />
</Grid>

<div class="cs-progress-grid">
  <ProgressBar
    label="Faltas nas sessões"
    value={vereador_kpis[0]?.faltas_pct}
    valueText={vereador_kpis[0]?.faltas_txt}
    subtext="{vereador_kpis[0]?.faltas_subtext} ({vereador_kpis[0]?.periodo_faltas})"
    tone="info"
  />
  <ProgressBar
    label="Conversão em lei"
    value={vereador_kpis[0]?.lei_pct}
    valueText={vereador_kpis[0]?.lei_txt}
    subtext={vereador_kpis[0]?.lei_subtext}
    tone="info"
  />
  <ProgressBar
    label="Uso da cota QBM ({vereador_kpis[0]?.ano_referencia})"
    value={vereador_kpis[0]?.uso_cota_pct}
    valueText={vereador_kpis[0]?.uso_cota_txt}
    subtext={vereador_kpis[0]?.uso_cota_subtext}
    tone="info"
  />
</div>

---

## Histórico de partidos

```sql historico_partidos
select
  vp.partido_sigla as sigla,
  coalesce(p.nome, vp.partido_sigla) as nome_partido,
  strftime(vp.valido_de, '%d/%m/%Y') as inicio_observado,
  case
    when vp.atual then 'Atual'
    when vp.valido_ate is not null then strftime(vp.valido_ate, '%d/%m/%Y')
    else '—'
  end as fim_observado,
  case vp.fonte_evidencia
    when 'snapshot_site' then 'Listagem/perfil do site CMPA'
    when 'anais' then 'Notas taquigráficas (anais)'
    else vp.fonte_evidencia
  end as evidencia,
  case vp.fonte_evidencia
    when 'anais' then 'https://www.camarapoa.rs.gov.br/sessoes_plenarias'
    else coalesce(v.url_perfil, 'https://www.camarapoa.rs.gov.br/vereadores')
  end as url_fonte
from cmpa.dim_vereador_partido vp
join cmpa.dim_vereador v on vp.vereador_sk = v.vereador_sk
left join cmpa.dim_partido p on vp.partido_sk = p.partido_sk
where vp.vereador_id = '${params.vereador_id}'
order by vp.valido_de asc
```

<DataTable data={historico_partidos} emptySet=pass emptyMessage="Sem histórico de filiação partidária registrado para este parlamentar.">
  <Column id=sigla title="Partido" />
  <Column id=nome_partido title="Nome do partido" />
  <Column id=inicio_observado title="Início observado" />
  <Column id=fim_observado title="Fim observado" />
  <Column id=evidencia title="Evidência" />
  <Column id=url_fonte title="Fonte" contentType=link linkLabel="CMPA ↗" openInNewTab=true />
</DataTable>

---

## Faltas mês a mês

Período considerado: **{vereador_kpis[0]?.periodo_faltas}**, segundo os relatórios mensais de efetividade da Câmara. Sessão justificada ou em licença não é falta.

```sql faltas_mensal
with meses as (
  select mes, faltas, sessoes_justificadas, sessoes_licenca
  from cmpa.mart_efetividade_vereador
  where vereador_id = '${params.vereador_id}'
)
select mes, 'Faltas' as situacao, faltas as sessoes from meses
union all
select mes, 'Justificadas', sessoes_justificadas from meses
union all
select mes, 'Em licença', sessoes_licenca from meses
order by mes, situacao
```

```sql registros_efetividade
select
  e.data,
  strftime(e.data, '%d/%m/%Y') as data_fmt,
  case e.registro
    when 'falta_ordinaria' then 'Falta em sessão ordinária'
    when 'falta_extraordinaria' then 'Falta em sessão extraordinária'
    when 'falta_comissao_ordinaria' then 'Falta em reunião ordinária de comissão'
    when 'falta_comissao_extraordinaria' then 'Falta em reunião extraordinária de comissão'
    when 'justificativa' then 'Representação externa ou justificativa'
    when 'licenca_remunerada' then 'Licença remunerada'
    when 'licenca_nao_remunerada' then 'Licença não remunerada'
    else e.registro
  end || case when e.quantidade > 1 then printf(' (%d no dia)', cast(e.quantidade as bigint)) else '' end as registro,
  case when e.corrigido_por_adendo then 'Adendo' else 'Relatório mensal' end as documento,
  e.url_fonte
from cmpa.fct_efetividade e
join cmpa.dim_vereador v on e.vereador_sk = v.vereador_sk
where v.vereador_id = '${params.vereador_id}'
order by e.data desc, registro
```

<BarChart
  data={faltas_mensal}
  x=mes
  xFmt="mm/yyyy"
  sort=false
  y=sessoes
  yFmt="#,##0"
  series=situacao
  type=stacked
  seriesOrder={['Faltas', 'Justificadas', 'Em licença']}
  seriesColors={{ 'Faltas': 'accent', 'Justificadas': 'info', 'Em licença': 'base-300' }}
  title="Faltas, justificativas e licenças por mês"
  subtitle="Número de sessões ordinárias e extraordinárias"
  echartsOptions={{ xAxis: { axisLabel: { formatter: '{MM}/{yyyy}', hideOverlap: true } } }}
  emptySet=pass
  emptyMessage="Sem registros nos relatórios de efetividade para este parlamentar."
/>

<Details title="Todos os registros, dia a dia">

<DataTable data={registros_efetividade} rows=20 emptySet=pass emptyMessage="Nenhuma falta, licença ou justificativa registrada.">
  <Column id=data_fmt title="Data" />
  <Column id=registro title="Registro" wrap=true />
  <Column id=documento title="Documento" />
  <Column id=url_fonte title="Fonte oficial" contentType=link linkLabel="PDF ↗" openInNewTab=true />
</DataTable>

</Details>

```sql faltas_recentes
select faltas from cmpa.efetividade_ano where vereador_id = '${params.vereador_id}'
```

{#if vereador_info[0]?.em_atividade && faltas_recentes[0]?.faltas > 0}
<WriteLink topic="faltas" office={params.vereador_id} label="Perguntar sobre as faltas" />
{/if}

---

## Proposições por tipo e conversão em lei

Período considerado: **{vereador_kpis[0]?.periodo_proposicoes}**.

```sql proposicoes_por_tipo
select
  tipo_sigla,
  tipo_nome,
  sum(total_proposicoes) as total_proposicoes,
  sum(proposicoes_autor_principal) as autor_principal,
  sum(proposicoes_coautoria) as coautoria,
  sum(proposicoes_virou_lei) as viraram_lei,
  cast(sum(proposicoes_virou_lei) as double) / nullif(sum(total_proposicoes), 0) as taxa_lei,
  'https://www.camarapoa.rs.gov.br/processos?tipo=' || tipo_sigla as url_fonte
from cmpa.mart_producao_legislativa
where vereador_id = '${params.vereador_id}'
group by 1, 2
order by total_proposicoes desc, tipo_sigla asc
```

```sql proposicoes_por_tipo_chart
select
  tipo_sigla,
  'Autor principal' as papel,
  sum(proposicoes_autor_principal) as quantidade
from cmpa.mart_producao_legislativa
where vereador_id = '${params.vereador_id}'
group by 1
union all
select
  tipo_sigla,
  'Coautoria' as papel,
  sum(proposicoes_coautoria) as quantidade
from cmpa.mart_producao_legislativa
where vereador_id = '${params.vereador_id}'
group by 1
```

<BarChart
  data={proposicoes_por_tipo_chart}
  x=tipo_sigla
  y=quantidade
  series=papel
  seriesOrder={['Coautoria', 'Autor principal']}
  type=stacked
  seriesColors={{ 'Coautoria': 'info', 'Autor principal': 'primary' }}
  title="Proposições por tipo e papel na autoria"
  subtitle="Período: {vereador_kpis[0]?.periodo_proposicoes}"
  emptySet=pass
  emptyMessage="Sem proposições registradas para este parlamentar no período."
/>

<DataTable data={proposicoes_por_tipo} emptySet=pass emptyMessage="Sem proposições registradas para este parlamentar.">
  <Column id=tipo_sigla title="Sigla" />
  <Column id=tipo_nome title="Tipo de proposição" />
  <Column id=total_proposicoes title="Total" fmt="#,##0" />
  <Column id=autor_principal title="Autor principal" fmt="#,##0" />
  <Column id=coautoria title="Coautoria" fmt="#,##0" />
  <Column id=viraram_lei title="Viraram lei" fmt="#,##0" />
  <Column id=taxa_lei title="Conversão %" contentType=bar fmt="pct1" barColor="var(--cs-bar-positive)" backgroundColor="var(--cs-bar-track)" />
  <Column id=url_fonte title="Fonte" contentType=link linkLabel="CMPA ↗" openInNewTab=true />
</DataTable>

---

## Gastos por categoria e evolução mensal (QBM)

Período considerado: **{vereador_kpis[0]?.periodo_gastos}**. Regime contábil: `debito_qbm` (débitos operacionais apropriados na Quota Básica Mensal do gabinete, descontados eventuais estornos da categoria).

```sql gastos_por_categoria
select
  categoria,
  case
    when categoria = 'Indenização por Uso de Veículo Particular' then 'Indenização Veículo'
    else categoria
  end as categoria_curta,
  sum(qtd_lancamentos) as lancamentos,
  sum(valor_bruto) as valor_bruto,
  sum(valor_estornos) as valor_estornos,
  sum(valor_total) as valor_liquido
from cmpa.mart_gastos_vereador
where vereador_id = '${params.vereador_id}'
group by 1, 2
order by valor_liquido desc
```

```sql gastos_evolucao_mensal
with urls_mes as (
  select
    fg.vereador_sk,
    fg.competencia,
    min(fg.url_origem) as url_origem
  from cmpa.fct_gasto fg
  join cmpa.dim_vereador v on fg.vereador_sk = v.vereador_sk
  where v.vereador_id = '${params.vereador_id}'
  group by 1, 2
)
select
  g.competencia,
  strftime(g.competencia, '%m/%Y') as competencia_label,
  sum(g.valor_bruto) as valor_bruto,
  sum(g.valor_estornos) as valor_estornos,
  sum(g.valor_total) as valor_liquido,
  max(g.gastos_mes_portal) as total_portal,
  max(g.quota_mes) as cota_mensal,
  coalesce(max(u.url_origem), 'https://transparencia.camarapoa.rs.gov.br/gastos/vereadores') as url_fonte
from cmpa.mart_gastos_vereador g
left join urls_mes u
  on g.vereador_sk = u.vereador_sk
  and g.competencia = u.competencia
where g.vereador_id = '${params.vereador_id}'
group by g.competencia
order by g.competencia asc
```

<BarChart
  data={gastos_por_categoria}
  x=categoria_curta
  y=valor_liquido
  yFmt="brl0k"
  swapXY=true
  leftPadding=20
  rightPadding=36
  fillColor="info"
  title="Gastos líquidos por categoria (QBM)"
  subtitle="Período: {vereador_kpis[0]?.periodo_gastos}"
  emptySet=pass
  emptyMessage="Sem gastos QBM registrados para este parlamentar."
/>

<GastosCategoriaList
  data={gastos_por_categoria}
  title="Lista de gastos por categoria (QBM)"
  period={vereador_kpis[0]?.periodo_gastos}
/>

<BarChart
  data={gastos_evolucao_mensal}
  x=competencia
  xFmt="mm/yyyy"
  sort=false
  y=valor_liquido
  yFmt="brl0k"
  fillColor="primary"
  title="Evolução mensal dos gastos (QBM)"
  subtitle="Período: {vereador_kpis[0]?.periodo_gastos}"
  emptySet=pass
  emptyMessage="Sem série mensal de gastos QBM para este parlamentar."
/>

<Details title="Detalhamento por categoria oficial e série mensal QBM">

<DataTable data={gastos_por_categoria} emptySet=pass emptyMessage="Sem gastos por categoria.">
  <Column id=categoria title="Categoria oficial" description="Classificação raiz da despesa na Quota Básica Mensal (QBM)." />
  <Column id=lancamentos title="Lançamentos" fmt="#,##0" />
  <Column id=valor_bruto title="Débitos brutos" fmt="brl2" description="Soma dos débitos positivos apropriados na cota QBM antes de estornos." />
  <Column id=valor_estornos title="Estornos" fmt="brl2" description="Ajustes e devoluções abatidos da categoria no período." />
  <Column id=valor_liquido title="Valor líquido" contentType=bar fmt="brl2" barColor="var(--cs-bar-info)" backgroundColor="var(--cs-bar-track)" description="Débitos brutos menos estornos (regime operacional QBM)." />
</DataTable>

<DataTable data={gastos_evolucao_mensal} rows=24 emptySet=pass emptyMessage="Sem lançamentos mensais para este parlamentar.">
  <Column id=competencia_label title="Competência" />
  <Column id=valor_bruto title="Débitos brutos" fmt="brl2" description="Soma dos débitos positivos apropriados no mês." />
  <Column id=valor_estornos title="Estornos" fmt="brl2" description="Ajustes positivos e estornos abatidos no mês." />
  <Column id=valor_liquido title="Valor líquido" fmt="brl2" description="Débitos brutos menos estornos calculados no modelo." />
  <Column id=total_portal title="Total no portal" fmt="brl2" description="Agregado mensal informado diretamente pela portal-api da CMPA." />
  <Column id=cota_mensal title="Cota mensal" fmt="brl2" description="Valor total da Quota Básica Mensal disponível ao gabinete no mês." />
  <Column id=url_fonte title="Fonte (API QBM)" contentType=link linkLabel="JSON CMPA ↗" openInNewTab=true />
</DataTable>

</Details>

{#if vereador_info[0]?.em_atividade && gastos_evolucao_mensal.length > 0}
<WriteLink topic="gastos" office={params.vereador_id} label="Perguntar sobre um gasto" />
{/if}

---

## Quilômetros no carro particular

A Câmara indeniza até 1.900 km por mês a quem usa o próprio carro no mandato. O portal publica o total declarado no mês, sem os trajetos. Quem roda mais do que o limite aparece com 1.900 km, porque o excedente não é pago.

```sql km_mensal
select
  competencia,
  strftime(competencia, '%m/%Y') as competencia_fmt,
  km,
  valor,
  url_fonte
from cmpa.km_veiculo
where vereador_id = '${params.vereador_id}'
order by competencia
```

<BarChart
  data={km_mensal}
  x=competencia
  xFmt="mm/yyyy"
  sort=false
  y=km
  yFmt="#,##0"
  yMin=0
  yMax=2000
  fillColor="info"
  title="Quilômetros indenizados por mês"
  subtitle="A linha marca o limite de 1.900 km"
  echartsOptions={{ xAxis: { axisLabel: { formatter: '{MM}/{yyyy}', hideOverlap: true } } }}
  emptySet=pass
  emptyMessage="Nenhuma indenização por uso de carro particular desde janeiro de 2025."
>
  <ReferenceLine y=1900 label="Limite" hideValue=true />
</BarChart>

<Details title="Quilometragem e valor de cada mês">

<DataTable data={km_mensal} rows=24 emptySet=pass emptyMessage="Nenhuma indenização por uso de carro particular.">
  <Column id=competencia_fmt title="Mês" />
  <Column id=km title="Quilômetros" fmt="#,##0" />
  <Column id=valor title="Valor" fmt="brl2" />
  <Column id=url_fonte title="Fonte oficial" contentType=link linkLabel="JSON CMPA ↗" openInNewTab=true />
</DataTable>

</Details>

{#if vereador_info[0]?.em_atividade && km_mensal.length > 0}
<WriteLink topic="gastos" office={params.vereador_id} expense="veiculo" label="Perguntar sobre a quilometragem" />
{/if}

---

## Últimas proposições

```sql ultimas_proposicoes
select
  p.data_protocolo,
  strftime(p.data_protocolo, '%d/%m/%Y') as data_protocolo_fmt,
  p.tipo_sigla || ' ' || printf('%d', cast(p.numero as bigint)) || '/' || printf('%d', cast(p.ano as bigint)) as proposicao,
  p.ementa,
  case when fa.autor_principal then 'Autor principal' else 'Coautor' end as papel,
  p.situacao,
  coalesce(p.norma_gerada, '—') as norma_gerada,
  case when v.situacao_atual is not null
    then '/escreva?assunto=proposicao&vereador=' || v.vereador_id || '&proposicao=' || p.proposicao_sk
  end as link_escrever,
  p.url_processo
from cmpa.fct_proposicao_autoria fa
join cmpa.dim_vereador v on fa.vereador_sk = v.vereador_sk
join cmpa.dim_proposicao p on fa.proposicao_sk = p.proposicao_sk
where v.vereador_id = '${params.vereador_id}'
order by p.data_protocolo desc, p.processo_id desc
limit 100
```

<DataTable data={ultimas_proposicoes} search=true rows=15 emptySet=pass emptyMessage="Sem proposições registradas para este parlamentar.">
  <Column id=data_protocolo_fmt title="Protocolo" />
  <Column id=proposicao title="Proposição" />
  <Column id=ementa title="Ementa" wrap=true />
  <Column id=papel title="Papel" />
  <Column id=situacao title="Situação" />
  <Column id=norma_gerada title="Norma" />
  <Column id=link_escrever title="Opinar" contentType=link linkLabel="Escrever" />
  <Column id=url_processo title="Processo" contentType=link linkLabel="CMPA ↗" openInNewTab=true />
</DataTable>
