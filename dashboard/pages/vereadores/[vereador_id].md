---
hide_toc: true
sidebar_link: false
---

<script>
	// No build, o Evidence move esta página para uma pasta própria: por isso três níveis.
	import { hasOpenLeave } from '../../../components/leaves.js';
	import { axisBRL } from '../../../components/ptBRNumbers.js';
	import { loadedRows } from '../../../components/queryState.js';
	import { profileData, profileDescription, profileTitle } from '../../../components/profileSummary.js';

	// Identificação e métricas do perfil, base do resumo, do título e da descrição.
	// Fica indefinido enquanto as duas consultas não estiverem completas.
	$: resumo = profileData(vereador_info, vereador_kpis);
</script>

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
  strftime(v.ultima_aparicao, '%d/%m/%Y') as ultima_aparicao,
  year(v.primeira_aparicao) as visto_ini,
  year(v.ultima_aparicao) as visto_fim,
  v.partido_sigla_atual as partido
from cmpa.dim_vereador v
where v.vereador_id = '${params.vereador_id}'
```

```sql afastamentos
select
  tipo,
  cargo,
  strftime(data_inicio, '%d/%m/%Y') as inicio,
  strftime(data_fim, '%d/%m/%Y') as fim,
  strftime(mes_relatorio_inicio, '%m/%Y') as relatorio_inicio,
  url_inicio,
  strftime(mes_relatorio_fim, '%m/%Y') as relatorio_fim,
  url_fim
from cmpa.dim_vereador_afastamento
where vereador_id = '${params.vereador_id}'
order by data_inicio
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
    sum(e.sessoes_licenca) as sessoes_licenca,
    sum(e.sessoes_justificadas) as sessoes_justificadas,
    cast(sum(e.faltas) as double) / nullif(sum(e.sessoes_devidas), 0) as taxa_faltas,
    -- O relatório pode listar o vereador em mês sem nenhuma sessão no mandato: esse mês não conta.
    strftime(min(e.mes) filter (where e.sessoes_periodo > 0), '%m/%Y') as falt_ini,
    strftime(max(e.mes) filter (where e.sessoes_periodo > 0), '%m/%Y') as falt_fim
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
    sum(g.valor) as total_gasto,
    strftime(min(g.competencia), '%m/%Y') as gasto_ini,
    strftime(max(g.competencia), '%m/%Y') as gasto_fim
  from (
    select competencia, valor_total as valor from cmpa.mart_gastos_vereador where vereador_id = '${params.vereador_id}'
    union all
    -- Gasto 0,00 informado pela Câmara no ano inteiro.
    select competencia, gasto_mes from cmpa.gasto_zero where vereador_id = '${params.vereador_id}'
  ) g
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
  union all
  select competencia, gasto_mes, cota_mes from cmpa.gasto_zero, ano_ref
  where vereador_id = '${params.vereador_id}' and gasto_zero.ano = ano_ref.ano
),
gasto_ano_resumo as (
  select
    coalesce(sum(gasto_mes), 0.0) as gasto_ano,
    coalesce(sum(cota_mes), 0.0) as cota_ano,
    round((coalesce(sum(gasto_mes), 0.0) / nullif(sum(cota_mes), 0)) * 100.0, 1) as uso_cota_pct
  from gasto_ano_mensal
),
coletas as (
  select
    strftime(min(data_coleta), '%d/%m/%Y') as coleta_ini,
    strftime(max(data_coleta), '%d/%m/%Y') as coleta_fim
  from cmpa.coleta
  where fonte in ('efetividade', 'proposicoes', 'gastos')
)
select
  '${params.vereador_id}' as vereador_id,
  printf('%d', cast(ano_ref.ano as bigint)) as ano_referencia,
  falt.faltas,
  falt.sessoes_devidas,
  falt.sessoes_licenca,
  falt.sessoes_justificadas,
  falt.falt_ini,
  falt.falt_fim,
  prop.prop_ano_ini,
  prop.prop_ano_fim,
  gasto_total_hist.gasto_ini,
  gasto_total_hist.gasto_fim,
  coletas.coleta_ini,
  coletas.coleta_fim,
  'Sem registro' as sem_registro,
  coalesce(round(falt.taxa_faltas * 100.0, 1), 0.0) as faltas_pct,
  case when falt.taxa_faltas is null then 'Sem registro' else replace(printf('%.1f%%', falt.taxa_faltas * 100.0), '.', ',') end as faltas_txt,
  case
    when falt.sessoes_devidas > 0 then printf('%d de %d sessões, sem contar licenças', cast(falt.faltas as bigint), cast(falt.sessoes_devidas as bigint))
    else 'Sem sessões nos relatórios de efetividade'
  end as faltas_subtext,
  printf('%d', cast(coalesce(falt.faltas_comissao, 0) as bigint)) as faltas_comissao,
  coalesce(case when falt.falt_ini = falt.falt_fim then falt.falt_ini else falt.falt_ini || ' a ' || falt.falt_fim end, 'sem relatório de efetividade') as periodo_faltas,
  prop.total_proposicoes,
  prop.total_leis,
  coalesce(round((cast(prop.total_leis as double) / nullif(prop.total_proposicoes, 0)) * 100.0, 1), 0.0) as lei_pct,
  case when prop.total_proposicoes > 0 then replace(printf('%.1f%%', (cast(prop.total_leis as double) / prop.total_proposicoes) * 100.0), '.', ',') else 'Sem registro' end as lei_txt,
  case when prop.total_proposicoes > 0 then printf('%d de %d proposições viraram lei', cast(prop.total_leis as bigint), cast(prop.total_proposicoes as bigint)) else 'Sem proposições registradas' end as lei_subtext,
  case
    when prop.prop_ano_ini is null then 'Sem proposições registradas'
    when prop.prop_ano_ini = prop.prop_ano_fim then printf('%d', cast(prop.prop_ano_ini as bigint))
    else printf('%d', cast(prop.prop_ano_ini as bigint)) || '–' || printf('%d', cast(prop.prop_ano_fim as bigint))
  end as periodo_proposicoes,
  gasto_total_hist.total_gasto,
  coalesce(case when gasto_total_hist.gasto_ini = gasto_total_hist.gasto_fim then gasto_total_hist.gasto_ini else gasto_total_hist.gasto_ini || ' a ' || gasto_total_hist.gasto_fim end, 'Sem lançamentos QBM') as periodo_gastos,
  coalesce(gasto_ano_resumo.uso_cota_pct, 0.0) as uso_cota_pct,
  case when gasto_ano_resumo.cota_ano > 0 then replace(printf('%.1f%%', gasto_ano_resumo.uso_cota_pct), '.', ',') else 'Sem registro' end as uso_cota_txt,
  case
    when gasto_ano_resumo.cota_ano > 0 then translate(format('R$ {:,.2f} de R$ {:,.2f}', cast(gasto_ano_resumo.gasto_ano as double), cast(gasto_ano_resumo.cota_ano as double)), ',.', '.,') || case when gasto_ano_resumo.gasto_ano = 0 then ' de cota no ano' else ' de cota nos meses com débito' end
    else 'Sem débitos QBM registrados no ano'
  end as uso_cota_subtext
from ano_ref, falt, prop, gasto_total_hist, gasto_ano_resumo, coletas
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
  union all
  select vereador_sk, competencia, gasto_mes from cmpa.gasto_zero, ano_ref where gasto_zero.ano = ano_ref.ano
),
gasto_all as (
  select
    v.vereador_sk,
    v.situacao_atual,
    sum(gm.gasto_mes) as gasto_ano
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
    'Sem registro na cota',
    printf('%d', cast(ano_ref as bigint)),
    'neutral',
    'zero',
    8
  from alvo where situacao_atual in ('titular', 'suplente_em_exercicio') and gasto_ano is null
  union all
  select
    'Sem gasto QBM',
    printf('R$ 0 em %d', cast(ano_ref as bigint)),
    'neutral',
    'zero',
    8
  from alvo where situacao_atual in ('titular', 'suplente_em_exercicio') and gasto_ano <= 0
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
  title={resumo ? profileTitle(resumo) : 'Vereador | POA Legal'}
  description={resumo ? profileDescription(resumo) : 'Faltas, propostas e gastos na Câmara de Porto Alegre. Site independente, com link para a fonte oficial.'}
/>

<span class="cs-kicker">CS // CMPA · PERFIL PARLAMENTAR</span>

# {vereador_info[0]?.nome_parlamentar ?? 'Perfil parlamentar'}

<ProfileSummary data={resumo} leaves={loadedRows(afastamentos)} />

{#if !resumo}
<p class="cs-table-empty" role="status">{vereador_info.error || vereador_kpis.error ? 'Não foi possível carregar os dados deste perfil. Recarregue a página para tentar de novo.' : 'Carregando os dados do perfil.'}</p>
{:else}

<DataNotice queries={[afastamentos, vereador_badges, historico_partidos, faltas_mensal, registros_efetividade, faltas_mensal_tabela, faltas_recentes, proposicoes_por_tipo, proposicoes_por_tipo_chart, gastos_por_categoria, gastos_evolucao_mensal, km_mensal, ultimas_proposicoes]} />

{#if vereador_info.length > 0 && vereador_info[0].url_foto}
<Image url={vereador_info[0].url_foto} description="Foto oficial de {vereador_info[0].nome_parlamentar}" width="110px" align="left" border=true />
{/if}

- **Nome civil:** {vereador_info[0]?.nome_civil}
- **Partido atual:** {vereador_info[0]?.partido_atual}
- **Situação:** {vereador_info[0]?.situacao_label}{#if vereador_info.length > 0 && vereador_info[0].substituindo} (substituindo {vereador_info[0].substituindo}){/if}{#if hasOpenLeave(loadedRows(afastamentos))}, segundo a listagem atual da Câmara{/if}<LeaveList leaves={loadedRows(afastamentos)} />
- **Observado nas coletas:** {vereador_info[0]?.primeira_aparicao} a {vereador_info[0]?.ultima_aparicao}
- **Fontes oficiais:** <Link url={vereador_info[0]?.url_perfil_fonte} label="Perfil na CMPA ↗" newTab=true /> · <a href="https://transparencia.camarapoa.rs.gov.br/gastos/vereadores" target="_blank" rel="noopener noreferrer">Extrato QBM (Transparência CMPA) ↗</a> · [Voltar para vereadores](/vereadores)

{#if vereador_info[0]?.em_atividade}
<WriteLink topic="bairro" office={params.vereador_id} />
{/if}

<WhenLoaded queries={[vereador_badges]}>

{#if vereador_badges.length > 0}
<div class="cs-badge-row" aria-label="Badges factuais do parlamentar">
{#each vereador_badges as b}
  <BadgePill label={b.badge_label} detail={b.badge_detail} tone={b.badge_tone} icon={b.badge_icon} />
{/each}
</div>
{/if}

</WhenLoaded>

<Grid cols=4>
  <BigValue
    data={vereador_kpis}
    value={vereador_kpis[0]?.sessoes_devidas > 0 ? 'faltas' : 'sem_registro'}
    title="Faltas em sessões"
    fmt="#,##0"
    description="Período: {vereador_kpis[0]?.periodo_faltas}. Em comissões permanentes: {vereador_kpis[0]?.faltas_comissao}."
    link="https://transparencia.camarapoa.rs.gov.br/vereadores/efetividade"
  />
  <BigValue
    data={vereador_kpis}
    value={vereador_kpis[0]?.total_proposicoes > 0 ? 'total_proposicoes' : 'sem_registro'}
    title="Proposições"
    fmt="#,##0"
    description="Período: {vereador_kpis[0]?.periodo_proposicoes} (autoria e coautoria)"
    link="https://www.camarapoa.rs.gov.br/processos"
  />
  <BigValue
    data={vereador_kpis}
    value={vereador_kpis[0]?.total_proposicoes > 0 ? 'total_leis' : 'sem_registro'}
    title="Convertidas em lei"
    fmt="#,##0"
    description="Período: {vereador_kpis[0]?.periodo_proposicoes}"
    link="https://www.camarapoa.rs.gov.br/processos"
  />
  <BigValue
    data={vereador_kpis}
    value={vereador_kpis[0]?.gasto_ini ? 'total_gasto' : 'sem_registro'}
    title="Gasto QBM acumulado"
    fmt={vereador_kpis[0]?.gasto_ini ? 'brl2' : undefined}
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
  strftime(vp.valido_de, '%Y-%m-%d') as inicio_ordem,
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

<CsTable
  data={historico_partidos}
  name="historico_partidos"
  caption="Partidos de {vereador_info[0]?.nome_parlamentar} observados nas coletas"
  emptyMessage="Sem histórico de filiação partidária registrado para este parlamentar."
  columns={[
    { id: 'sigla', title: 'Partido', rowHeader: true },
    { id: 'nome_partido', title: 'Nome do partido', wrap: true },
    { id: 'inicio_observado', title: 'Início observado', sortBy: 'inicio_ordem' },
    { id: 'fim_observado', title: 'Fim observado', sortBy: 'inicio_ordem' },
    { id: 'evidencia', title: 'Evidência', wrap: true },
    { id: 'url_fonte', title: 'Fonte', type: 'link', text: 'CMPA ↗' }
  ]}
/>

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
  strftime(e.data, '%Y-%m-%d') as data_ordem,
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

<WhenLoaded queries={[faltas_mensal]}>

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

</WhenLoaded>

<ChartNote data={faltas_mensal} source={faltas_mensal_tabela} table="faltas_mensal_tabela" label="tabela com os números de cada mês" />

```sql faltas_mensal_tabela
select
  strftime(mes, '%m/%Y') as mes_fmt,
  strftime(mes, '%Y-%m') as mes_ordem,
  sessoes_devidas,
  faltas,
  sessoes_justificadas,
  sessoes_licenca
from cmpa.mart_efetividade_vereador
where vereador_id = '${params.vereador_id}'
order by mes desc
```

<WhenLoaded queries={[faltas_mensal_tabela]}>

<details class="cs-howto cs-howto--wide">
<summary>Tabela com os números de cada mês</summary>

<CsTable
  data={faltas_mensal_tabela}
  name="faltas_mensal_tabela"
  caption="Faltas, justificativas e licenças de {vereador_info[0]?.nome_parlamentar} por mês"
  emptyMessage="Sem registros nos relatórios de efetividade para este parlamentar."
  columns={[
    { id: 'mes_fmt', title: 'Mês', sortBy: 'mes_ordem', rowHeader: true },
    { id: 'sessoes_devidas', title: 'Sessões', format: 'int', description: 'Sessões ordinárias e extraordinárias em que exercia o mandato, sem contar as de licença.' },
    { id: 'faltas', title: 'Faltas', format: 'int' },
    { id: 'sessoes_justificadas', title: 'Justificadas', format: 'int' },
    { id: 'sessoes_licenca', title: 'Em licença', format: 'int' }
  ]}
/>

</details>

</WhenLoaded>

<WhenLoaded queries={[registros_efetividade]}>

<details class="cs-howto cs-howto--wide">
<summary>Todos os registros, dia a dia</summary>


<CsTable
  data={registros_efetividade}
  name="registros_efetividade"
  caption="Faltas, licenças e justificativas de {vereador_info[0]?.nome_parlamentar}, dia a dia"
  limit={20}
  emptyMessage="Nenhuma falta, licença ou justificativa registrada."
  columns={[
    { id: 'data_fmt', title: 'Data', sortBy: 'data_ordem', rowHeader: true },
    { id: 'registro', title: 'Registro', wrap: true },
    { id: 'documento', title: 'Documento' },
    { id: 'url_fonte', title: 'Fonte oficial', type: 'link', text: 'PDF ↗' }
  ]}
/>

</details>

</WhenLoaded>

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

<WhenLoaded queries={[proposicoes_por_tipo_chart]}>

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

</WhenLoaded>

<ChartNote data={proposicoes_por_tipo_chart} source={proposicoes_por_tipo} table="proposicoes_por_tipo" label="tabela de proposições por tipo" />

<CsTable
  data={proposicoes_por_tipo}
  name="proposicoes_por_tipo"
  caption="Proposições de {vereador_info[0]?.nome_parlamentar} por tipo, {vereador_kpis[0]?.periodo_proposicoes}"
  emptyMessage="Sem proposições registradas para este parlamentar."
  columns={[
    { id: 'tipo_sigla', title: 'Sigla', rowHeader: true },
    { id: 'tipo_nome', title: 'Tipo de proposição', wrap: true },
    { id: 'total_proposicoes', title: 'Total', format: 'int' },
    { id: 'autor_principal', title: 'Autor principal', format: 'int' },
    { id: 'coautoria', title: 'Coautoria', format: 'int' },
    { id: 'viraram_lei', title: 'Viraram lei', format: 'int' },
    { id: 'taxa_lei', title: 'Conversão %', format: 'pct1', bar: true },
    { id: 'url_fonte', title: 'Fonte', type: 'link', text: 'CMPA ↗' }
  ]}
/>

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
  strftime(g.competencia, '%Y-%m') as mes_ordem,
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

<WhenLoaded queries={[gastos_por_categoria]}>

<BarChart
  data={gastos_por_categoria}
  x=categoria_curta
  y=valor_liquido
  yFmt="brl2"
  echartsOptions={{ xAxis: { axisLabel: { formatter: axisBRL } } }}
  swapXY=true
  leftPadding=20
  rightPadding=36
  fillColor="info"
  title="Gastos líquidos por categoria (QBM)"
  subtitle="Período: {vereador_kpis[0]?.periodo_gastos}"
  emptySet=pass
  emptyMessage="Sem gastos QBM registrados para este parlamentar."
/>

</WhenLoaded>

<ChartNote data={gastos_por_categoria} table="gastos_por_categoria" label="tabela de gastos por categoria" />

<GastosCategoriaList
  data={gastos_por_categoria}
  title="Lista de gastos por categoria (QBM)"
  period={vereador_kpis[0]?.periodo_gastos}
/>

<WhenLoaded queries={[gastos_evolucao_mensal]}>

<BarChart
  data={gastos_evolucao_mensal}
  x=competencia
  xFmt="mm/yyyy"
  sort=false
  y=valor_liquido
  yFmt="brl2"
  echartsOptions={{ xAxis: { axisLabel: { formatter: '{MM}/{yyyy}', hideOverlap: true } }, yAxis: { axisLabel: { formatter: axisBRL } } }}
  fillColor="primary"
  title="Evolução mensal dos gastos (QBM)"
  subtitle="Período: {vereador_kpis[0]?.periodo_gastos}"
  emptySet=pass
  emptyMessage="Sem série mensal de gastos QBM para este parlamentar."
/>

</WhenLoaded>

<ChartNote data={gastos_evolucao_mensal} table="gastos_evolucao_mensal" label="tabela de gastos mês a mês" />

<details class="cs-howto cs-howto--wide">
<summary>Detalhamento por categoria oficial e série mensal QBM</summary>


<CsTable
  data={gastos_por_categoria}
  name="gastos_por_categoria"
  caption="Gastos de {vereador_info[0]?.nome_parlamentar} por categoria, {vereador_kpis[0]?.periodo_gastos}"
  emptyMessage="Sem gastos por categoria."
  columns={[
    { id: 'categoria', title: 'Categoria oficial', wrap: true, rowHeader: true, description: 'Classificação raiz da despesa na Quota Básica Mensal (QBM).' },
    { id: 'lancamentos', title: 'Lançamentos', format: 'int' },
    { id: 'valor_bruto', title: 'Débitos brutos', format: 'brl', description: 'Soma dos débitos positivos apropriados na cota QBM antes de estornos.' },
    { id: 'valor_estornos', title: 'Estornos', format: 'brl', description: 'Ajustes e devoluções abatidos da categoria no período.' },
    { id: 'valor_liquido', title: 'Valor líquido', format: 'brl', bar: true, description: 'Débitos brutos menos estornos (regime operacional QBM).' }
  ]}
/>

<CsTable
  data={gastos_evolucao_mensal}
  name="gastos_evolucao_mensal"
  caption="Gastos de {vereador_info[0]?.nome_parlamentar} mês a mês, {vereador_kpis[0]?.periodo_gastos}"
  emptyMessage="Sem lançamentos mensais para este parlamentar."
  columns={[
    { id: 'competencia_label', title: 'Competência', sortBy: 'mes_ordem', rowHeader: true },
    { id: 'valor_bruto', title: 'Débitos brutos', format: 'brl', description: 'Soma dos débitos positivos apropriados no mês.' },
    { id: 'valor_estornos', title: 'Estornos', format: 'brl', description: 'Ajustes positivos e estornos abatidos no mês.' },
    { id: 'valor_liquido', title: 'Valor líquido', format: 'brl', description: 'Débitos brutos menos estornos calculados no modelo.' },
    { id: 'total_portal', title: 'Total no portal', format: 'brl', empty: 'Sem registro', description: 'Agregado mensal informado diretamente pela portal-api da CMPA.' },
    { id: 'cota_mensal', title: 'Cota mensal', format: 'brl', empty: 'Sem registro', description: 'Valor total da Quota Básica Mensal disponível ao gabinete no mês.' },
    { id: 'url_fonte', title: 'Fonte oficial', type: 'link', text: 'JSON CMPA ↗' }
  ]}
/>

</details>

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
  strftime(competencia, '%Y-%m') as mes_ordem,
  km,
  valor,
  url_fonte
from cmpa.km_veiculo
where vereador_id = '${params.vereador_id}'
order by competencia
```

<WhenLoaded queries={[km_mensal]}>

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

</WhenLoaded>

<ChartNote data={km_mensal} table="km_mensal" label="tabela com a quilometragem de cada mês" />

<WhenLoaded queries={[km_mensal]}>

<details class="cs-howto cs-howto--wide">
<summary>Quilometragem e valor de cada mês</summary>


<CsTable
  data={km_mensal}
  name="km_mensal"
  caption="Quilômetros indenizados a {vereador_info[0]?.nome_parlamentar}, mês a mês"
  emptyMessage="Nenhuma indenização por uso de carro particular."
  columns={[
    { id: 'competencia_fmt', title: 'Mês', sortBy: 'mes_ordem', rowHeader: true },
    { id: 'km', title: 'Quilômetros', format: 'int' },
    { id: 'valor', title: 'Valor', format: 'brl' },
    { id: 'url_fonte', title: 'Fonte oficial', type: 'link', text: 'JSON CMPA ↗' }
  ]}
/>

</details>

</WhenLoaded>

{#if vereador_info[0]?.em_atividade && km_mensal.length > 0}
<WriteLink topic="gastos" office={params.vereador_id} expense="veiculo" label="Perguntar sobre a quilometragem" />
{/if}

---

## Últimas proposições

```sql ultimas_proposicoes
select
  p.data_protocolo,
  strftime(p.data_protocolo, '%d/%m/%Y') as data_protocolo_fmt,
  strftime(p.data_protocolo, '%Y-%m-%d') as data_ordem,
  p.tipo_sigla || ' ' || printf('%d', cast(p.numero as bigint)) || '/' || printf('%d', cast(p.ano as bigint)) as proposicao,
  p.ementa,
  case when fa.autor_principal then 'Autor principal' else 'Coautor' end as papel,
  p.situacao,
  p.norma_gerada,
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

{#if vereador_kpis[0]?.total_proposicoes > 100}
<p class="cs-section-note">A tabela traz as 100 mais recentes de {vereador_kpis[0].total_proposicoes}. As demais estão na <a class="markdown" href="https://www.camarapoa.rs.gov.br/processos" target="_blank" rel="noopener noreferrer">busca de processos da Câmara ↗</a>.</p>
{/if}

<CsTable
  data={ultimas_proposicoes}
  name="ultimas_proposicoes"
  caption="Proposições mais recentes de {vereador_info[0]?.nome_parlamentar}"
  search={true}
  limit={15}
  emptyMessage="Sem proposições registradas para este parlamentar."
  columns={[
    { id: 'data_protocolo_fmt', title: 'Protocolo', sortBy: 'data_ordem' },
    { id: 'proposicao', title: 'Proposição', rowHeader: true },
    { id: 'ementa', title: 'Ementa', wrap: true },
    { id: 'papel', title: 'Papel' },
    { id: 'situacao', title: 'Situação', wrap: true },
    { id: 'norma_gerada', title: 'Norma', wrap: true, empty: 'Sem norma' },
    ...(vereador_info[0]?.em_atividade ? [{ id: 'link_escrever', title: 'Opinar', type: 'link', text: 'Escrever' }] : []),
    { id: 'url_processo', title: 'Processo', type: 'link', text: 'CMPA ↗' }
  ]}
/>

{/if}
