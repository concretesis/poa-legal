---
title: Vereadores
description: Compare faltas, propostas, gastos e quilometragem de cada vereador de Porto Alegre. Site independente, com link para a fonte oficial.
og:
  title: "Vereadores de Porto Alegre | POA Legal"
hide_toc: true
sidebar_position: 1
---

<script>
	import { fill } from '../../components/queryState.js';
</script>

```sql periodos_vereadores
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

```sql indicadores_coletivos
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
),
faltas_resumo as (
  select
    round(100.0 * sum(faltas) / nullif(sum(sessoes_devidas), 0), 1) as taxa_faltas_pct,
    count(*) filter (where faltas = 0) as sem_faltas,
    count(*) as comparados
  from cmpa.efetividade_ano
  where comparavel
),
gasto_mensal as (
  select
    mg.vereador_sk,
    mg.competencia,
    sum(mg.valor_total) as gasto_mes,
    max(mg.quota_mes) as cota_mes
  from cmpa.mart_gastos_vereador mg, ano_ref
  where mg.ano = ano_ref.ano
  group by 1, 2
),
gasto_resumo as (
  select
    round((sum(gasto_mes) / nullif(sum(cota_mes), 0)) * 100.0, 1) as uso_medio_cota_pct
  from gasto_mensal
)
select
  (select count(*) from cmpa.dim_vereador
    where situacao_atual in ('titular', 'suplente_em_exercicio')) as em_exercicio,
  faltas_resumo.taxa_faltas_pct,
  faltas_resumo.sem_faltas,
  faltas_resumo.comparados,
  gasto_resumo.uso_medio_cota_pct,
  replace(printf('%.1f%%', gasto_resumo.uso_medio_cota_pct), '.', ',') as uso_cota_txt
from faltas_resumo, gasto_resumo
```

<p class="cs-lead">Quem são os vereadores de Porto Alegre e como cada um aparece nos registros oficiais de faltas, proposições e uso da cota do gabinete.</p>

<DataNotice queries={[periodos_vereadores, indicadores_coletivos, lista_vereadores, total_listados, km_vereador, resposta_km, todos_perfis_link]} />

<p class="cs-meta">{fill`Faltas: ${periodos_vereadores[0]?.periodo_faltas} (${periodos_vereadores[0]?.sessoes_ano} sessões). `}{fill`Proposições: ${periodos_vereadores[0]?.ano_referencia}. `}{fill`Gastos: ${periodos_vereadores[0]?.periodo_gastos}.`}</p>

<div class="cs-kpis-wrap"><div class="cs-kpis">
  <Kpi query={indicadores_coletivos} label="vereadores em exercício" value={indicadores_coletivos[0]?.em_exercicio} note="titulares e suplentes" href="https://www.camarapoa.rs.gov.br/vereadores" />
  <Kpi query={indicadores_coletivos} label="de faltas nas sessões" value={indicadores_coletivos[0]?.taxa_faltas_pct} format="pct" note={periodos_vereadores[0]?.periodo_faltas} href="https://transparencia.camarapoa.rs.gov.br/vereadores/efetividade" />
  <Kpi query={indicadores_coletivos} label="sem nenhuma falta" value={indicadores_coletivos[0]?.sem_faltas} note={fill`de ${indicadores_coletivos[0]?.comparados} com metade ou mais das sessões`} />
  <Kpi query={indicadores_coletivos} label="uso médio da cota mensal" value={indicadores_coletivos[0]?.uso_medio_cota_pct} format="pct" note="nos meses com lançamentos" />
</div></div>

<QuestionSection id="lista" question="Como cada vereador aparece nos registros?">

<p class="cs-answer">A tabela junta faltas, proposições e gastos de cada parlamentar. Clique no nome para abrir o perfil completo, ou em CMPA ↗ para a página oficial.</p>

<Dropdown name=filtro_situacao title="Situação">
  <DropdownOption value="listagem_atual" valueLabel="Listagem atual (em exercício e licenciados)" />
  <DropdownOption value="em_exercicio" valueLabel="Somente em exercício (titulares e suplentes)" />
  <DropdownOption value="todos" valueLabel="Todos os registros (inclui históricos/coautores)" />
</Dropdown>

```sql lista_vereadores
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
),
prop_agg as (
  select
    p.vereador_sk,
    sum(p.total_proposicoes) as proposicoes_ano,
    sum(p.proposicoes_virou_lei) as leis_ano
  from cmpa.mart_producao_legislativa p, ano_ref
  where p.ano = ano_ref.ano
  group by 1
),
gasto_mensal as (
  select
    mg.vereador_sk,
    mg.competencia,
    sum(mg.valor_total) as gasto_mes,
    max(mg.quota_mes) as cota_mes
  from cmpa.mart_gastos_vereador mg, ano_ref
  where mg.ano = ano_ref.ano
  group by 1, 2
  union all
  select vereador_sk, competencia, gasto_mes, cota_mes from cmpa.gasto_zero, ano_ref where gasto_zero.ano = ano_ref.ano
),
gasto_agg as (
  select
    vereador_sk,
    sum(gasto_mes) as gasto_ano,
    sum(cota_mes) as cota_ano,
    sum(gasto_mes) / nullif(sum(cota_mes), 0) as uso_cota_pct
  from gasto_mensal
  group by 1
),
troca_partido as (
  select vereador_sk
  from cmpa.dim_vereador_partido
  group by 1
  having count(distinct partido_sigla) > 1
),
extremos as (
  select
    (select max(faltas) from cmpa.efetividade_ano where comparavel) as max_faltas,
    (select max(proposicoes_ano) from prop_agg) as max_props,
    (select max(leis_ano) from prop_agg) as max_leis,
    (select max(g.gasto_ano) from gasto_agg g join cmpa.dim_vereador dv on g.vereador_sk = dv.vereador_sk where dv.situacao_atual in ('titular', 'suplente_em_exercicio')) as max_gasto_ativo,
    (select min(g.gasto_ano) from gasto_agg g join cmpa.dim_vereador dv on g.vereador_sk = dv.vereador_sk where dv.situacao_atual in ('titular', 'suplente_em_exercicio') and g.gasto_ano > 0) as min_gasto_pos_ativo
)
select
  v.vereador_id,
  '/vereadores/' || v.vereador_id as link_perfil,
  v.url_foto,
  v.nome_parlamentar,
  coalesce(v.partido_sigla_atual, '—') as partido,
  case v.situacao_atual
    when 'titular' then 'Titular'
    when 'suplente_em_exercicio' then 'Suplente em exercício'
    when 'licenciado' then 'Licenciado'
    else 'Histórico / outro'
  end as situacao,
  -- Sem sessão no mandato, zero falta não quer dizer nada: fica nulo e vira "Sem registro".
  case when e.sessoes_devidas > 0 then e.faltas end as faltas,
  case when e.sessoes_devidas > 0 then e.taxa_faltas end as taxa_faltas,
  coalesce(pr.proposicoes_ano, 0) as proposicoes_ano,
  -- Nulo vira "Sem registro" na tabela; zero só quando a Câmara informa zero (gasto_zero).
  g.gasto_ano,
  g.uso_cota_pct,
  nullif(trim(both ' · ' from concat_ws(' · ',
    case when e.comparavel and e.faltas = 0 then 'Nenhuma Falta' end,
    case when e.comparavel and e.faltas > 0 and e.faltas = extremos.max_faltas then 'Mais Faltas' end,
    case when pr.leis_ano = extremos.max_leis and pr.leis_ano > 0 then 'Mais Leis' end,
    case when pr.proposicoes_ano = extremos.max_props and pr.proposicoes_ano > 0 then 'Mais Proposições' end,
    case when v.situacao_atual in ('titular', 'suplente_em_exercicio') and g.gasto_ano >= extremos.max_gasto_ativo and g.gasto_ano > 0 then 'Maior QBM' end,
    case when v.situacao_atual in ('titular', 'suplente_em_exercicio') and g.gasto_ano is not null and g.gasto_ano > 0 and g.gasto_ano <= extremos.min_gasto_pos_ativo + 0.01 then 'Menor QBM' end,
    case when v.situacao_atual in ('titular', 'suplente_em_exercicio') and g.gasto_ano is null then 'Sem registro na cota' end,
    case when v.situacao_atual in ('titular', 'suplente_em_exercicio') and g.gasto_ano <= 0 then 'R$ 0 QBM' end,
    case when tp.vereador_sk is not null then 'Troca de Partido' end
  )), '') as destaques_raw,
  coalesce(nullif(trim(both ' · ' from concat_ws(' · ',
    case when e.comparavel and e.faltas = 0 then 'Nenhuma Falta' end,
    case when e.comparavel and e.faltas > 0 and e.faltas = extremos.max_faltas then 'Mais Faltas' end,
    case when pr.leis_ano = extremos.max_leis and pr.leis_ano > 0 then 'Mais Leis' end,
    case when pr.proposicoes_ano = extremos.max_props and pr.proposicoes_ano > 0 then 'Mais Proposições' end,
    case when v.situacao_atual in ('titular', 'suplente_em_exercicio') and g.gasto_ano >= extremos.max_gasto_ativo and g.gasto_ano > 0 then 'Maior QBM' end,
    case when v.situacao_atual in ('titular', 'suplente_em_exercicio') and g.gasto_ano is not null and g.gasto_ano > 0 and g.gasto_ano <= extremos.min_gasto_pos_ativo + 0.01 then 'Menor QBM' end,
    case when v.situacao_atual in ('titular', 'suplente_em_exercicio') and g.gasto_ano is null then 'Sem registro na cota' end,
    case when v.situacao_atual in ('titular', 'suplente_em_exercicio') and g.gasto_ano <= 0 then 'R$ 0 QBM' end,
    case when tp.vereador_sk is not null then 'Troca de Partido' end
  )), ''), '—') as destaques,
  coalesce(v.url_perfil, 'https://www.camarapoa.rs.gov.br/vereadores') as url_fonte
from cmpa.dim_vereador v
cross join extremos
left join cmpa.efetividade_ano e on v.vereador_sk = e.vereador_sk
left join prop_agg pr on v.vereador_sk = pr.vereador_sk
left join gasto_agg g on v.vereador_sk = g.vereador_sk
left join troca_partido tp on v.vereador_sk = tp.vereador_sk
where
  ('${inputs.filtro_situacao.value}' = 'todos')
  or ('${inputs.filtro_situacao.value}' = 'listagem_atual' and v.situacao_atual is not null)
  or ('${inputs.filtro_situacao.value}' = 'em_exercicio' and v.situacao_atual in ('titular', 'suplente_em_exercicio'))
order by
  case v.situacao_atual
    when 'titular' then 1
    when 'suplente_em_exercicio' then 2
    when 'licenciado' then 3
    else 4
  end,
  v.nome_parlamentar asc
```

```sql total_listados
select printf('%d', count(*)) as qtd from ${lista_vereadores}
```

<p class="cs-section-note">{fill`${total_listados[0]?.qtd} parlamentares no filtro atual. `}A busca aceita nome, partido ou destaque (por exemplo, "Mais Leis").</p>

<CsTable
  data={lista_vereadores}
  name="lista_vereadores"
  caption="Faltas{fill` (${periodos_vereadores[0]?.periodo_faltas})`}, proposições{fill` (${periodos_vereadores[0]?.ano_referencia})`} e gastos{fill` (${periodos_vereadores[0]?.periodo_gastos})`} de cada vereador"
  search={true}
  searchLabel="Buscar por nome, partido ou destaque"
  emptyMessage="Nenhum vereador encontrado para o filtro selecionado."
  columns={[
    { id: 'url_foto', title: 'Foto', type: 'image' },
    { id: 'link_perfil', title: 'Vereador', type: 'link', label: 'nome_parlamentar', rowHeader: true },
    { id: 'partido', title: 'Partido' },
    { id: 'destaques', title: 'Destaques', wrap: true },
    { id: 'situacao', title: 'Situação', wrap: true },
    { id: 'faltas', title: 'Faltas', format: 'int', empty: 'Sem registro' },
    { id: 'taxa_faltas', title: '% de faltas', format: 'pct1', empty: 'Sem registro' },
    { id: 'proposicoes_ano', title: 'Proposições', format: 'int', bar: true },
    { id: 'gasto_ano', title: 'Gasto QBM', format: 'brl', empty: 'Sem registro' },
    { id: 'uso_cota_pct', title: 'Uso cota', format: 'pct1', bar: true, empty: 'Sem registro' },
    { id: 'url_fonte', title: 'Fonte', type: 'link', text: 'CMPA ↗' }
  ]}
/>

<details class="cs-howto">
<summary>Como ler a tabela</summary>

- **Faltas**: ausências registradas como falta no relatório mensal de efetividade da Câmara. Sessões justificadas ou em licença ficam de fora. "Sem registro" quer dizer que não houve sessão no período em que exercia o mandato.
- **% de faltas**: faltas sobre as sessões em que o vereador exercia o mandato, sem contar as de licença. Os destaques de faltas só comparam quem exercia o mandato em pelo menos metade das sessões do ano, para não colocar suplentes de passagem ao lado de titulares.
- **Proposições**: protocoladas no ano de referência com o vereador como autor ou coautor.
- **Gasto QBM**: soma dos débitos na Quota Básica Mensal do gabinete, já descontados os estornos. Não é o mesmo que despesa empenhada ou paga no orçamento. R$ 0,00 é o gasto informado pela Câmara; "Sem registro" quer dizer que o gabinete não aparece na fonte. Nenhum dos dois entra no uso médio da cota, que só conta meses com lançamentos.
- **Uso cota**: quanto do total das cotas mensais foi usado, contando só os meses em que o gabinete teve lançamentos.
- **Destaques**: marcas factuais (maior ou menor valor do período, troca de partido). Não são juízo de valor.

</details>

</QuestionSection>

```sql km_vereador
select
  nome_parlamentar || ' (' || partido || ')' as parlamentar,
  nome_parlamentar,
  partido,
  '/vereadores/' || vereador_id as link_perfil,
  count(*) as meses,
  avg(km) as km_medio,
  min(km) as km_menor,
  max(km) as km_maior,
  count(*) filter (where no_limite) as meses_limite,
  sum(valor) as valor_total
from cmpa.km_veiculo
group by all
order by km_medio desc, nome_parlamentar
```

```sql resposta_km
select
  'De ' || strftime(min(competencia), '%m/%Y') || ' a ' || strftime(max(competencia), '%m/%Y') || ', '
    || count(distinct vereador_id) || ' vereadores receberam indenização por usar o próprio carro no mandato. O limite é de 1.900 km por mês, e '
    || count(*) filter (where no_limite) || ' dos ' || count(*) || ' pedidos chegaram a ele, vindos de '
    || count(distinct vereador_id) filter (where no_limite) || ' vereadores.' as texto
from cmpa.km_veiculo
```

<QuestionSection id="quilometragem" question="Quantos quilômetros cada um declara por mês?">

<WhenLoaded queries={[resposta_km]}>

<p class="cs-answer"><Value data={resposta_km} column=texto /></p>

</WhenLoaded>

<WhenLoaded queries={[km_vereador]}>

<BarChart
  data={km_vereador}
  x=parlamentar
  y=km_medio
  yFmt="#,##0"
  yMin=0
  yMax=2000
  swapXY=true
  sort=false
  fillColor="info"
  title="Média de quilômetros indenizados por mês"
  subtitle="A linha marca o limite de 1.900 km"
  echartsOptions={{ xAxis: { interval: 1000, axisLabel: { alignMaxLabel: 'right' } } }}
>
  <ReferenceLine y=1900 label="Limite" hideValue=true />
</BarChart>

</WhenLoaded>

<ChartNote data={km_vereador} table="km_vereador" label="tabela de quilômetros por vereador" />

<CsTable
  data={km_vereador}
  name="km_vereador"
  caption="Quilômetros indenizados por vereador"
  search={true}
  columns={[
    { id: 'link_perfil', title: 'Vereador', type: 'link', label: 'nome_parlamentar', rowHeader: true },
    { id: 'partido', title: 'Partido' },
    { id: 'meses', title: 'Meses com pedido', format: 'int' },
    { id: 'km_medio', title: 'Média (km)', format: 'int' },
    { id: 'km_menor', title: 'Menor (km)', format: 'int' },
    { id: 'km_maior', title: 'Maior (km)', format: 'int' },
    { id: 'meses_limite', title: 'Meses no limite', format: 'int', description: 'Meses com 1.900 km, o máximo que a Câmara indeniza.' },
    { id: 'valor_total', title: 'Total recebido', format: 'brl' }
  ]}
/>

<details class="cs-howto">
<summary>Como ler esses números</summary>

- A Câmara paga por quilômetro rodado em deslocamentos do mandato, até 1.900 km por mês ([art. 25 da Resolução de Mesa e Lideranças 23/2013](https://dopaonlineupload.procempa.com.br/dopaonlineupload/1004_cl_84400_1.pdf)).
- Quem roda mais do que isso também aparece com 1.900 km, porque o excedente não é pago. Estar no limite não indica irregularidade.
- A média considera só os meses com pedido.
- O vereador declara o total do mês. O portal de transparência publica esse total e o valor, sem os trajetos.
- Compare também os meses com pedido: uma média de um ou dois meses diz pouco.

</details>

</QuestionSection>

```sql todos_perfis_link
select
  vereador_id,
  nome_parlamentar,
  partido_sigla_atual as partido,
  '/vereadores/' || vereador_id as link_perfil
from cmpa.dim_vereador
order by strip_accents(nome_parlamentar) asc
```

<QuestionSection id="perfis" question="Todos os perfis">

<p class="cs-answer">Inclui suplentes que já assumiram e nomes que só aparecem em registros antigos ou em coautorias.</p>

<WhenLoaded queries={[todos_perfis_link]}>

<nav class="cs-profile-index" aria-label="Todos os perfis">
<ul>
{#each todos_perfis_link as item}
<li><a href={item.link_perfil}>{item.nome_parlamentar}</a>{item.partido ? ` (${item.partido})` : ''}</li>
{/each}
</ul>
</nav>

</WhenLoaded>

</QuestionSection>
