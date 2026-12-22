---
title: Votações
description: O que foi votado, o que passou e como cada vereador votou, desde agosto de 2026. Site independente, com link para a fonte oficial.
og:
  title: "Como votam os vereadores de Porto Alegre | POA Legal"
sidebar_position: 3
hide_toc: true
---

<script>
	import { fill } from '../../components/queryState.js';
</script>

```sql periodo_votacoes
select
  strftime(min(data), '%d/%m/%Y') as data_ini,
  strftime(max(data), '%d/%m/%Y') as data_fim
from cmpa.dim_votacao
```

```sql ultima_coleta
select strftime(max(data_coleta), '%d/%m/%Y') as data from cmpa.coleta where fonte = 'votacoes'
```

```sql resumo_votacoes
select
  count(*) as total,
  count(*) filter (where resultado_categoria = 'aprovado') as aprovadas,
  count(*) filter (where resultado_categoria = 'rejeitado') as rejeitadas,
  count(*) filter (where resultado_categoria = 'veto') as vetos,
  count(*) filter (where resultado_categoria = 'outro') as outras,
  count(*) filter (where e_emenda) as emendas,
  count(*) filter (where abs(votos_sim - votos_nao) <= 3) as apertadas,
  round(
    100.0 * sum(votos_sim + votos_nao + votos_abstencao) / nullif(sum(total_registros), 0),
    1
  ) as participacao_pct
from cmpa.dim_votacao
```

```sql resposta_resultado
select
  'Foram ' || total || ' votações nominais no período. Em projetos e emendas, ' || aprovadas
    || ' aprovaram a matéria e ' || rejeitadas || ' a rejeitaram. Outras ' || vetos || ' decidiram sobre vetos do prefeito'
    || case when outras > 0 then ', e ' || outras || ' tiveram outro registro de resultado' else '' end
    || '. Do total, ' || emendas || ' foram sobre emendas, não sobre o projeto inteiro.' as texto
from ${resumo_votacoes}
```

```sql votacoes_por_mes
select
  date_trunc('month', data) as mes_inicio,
  ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez'][month(data)]
    || '/' || strftime(data, '%y') as mes,
  case resultado_categoria
    when 'aprovado' then 'Aprovada'
    when 'rejeitado' then 'Rejeitada'
    when 'veto' then 'Sobre veto'
    else 'Outro desfecho'
  end as resultado,
  count(*) as votacoes
from cmpa.dim_votacao
group by all
order by mes_inicio
```

```sql lista_votacoes
select
  strftime(data, '%d/%m/%Y') as data_fmt,
  strftime(data, '%Y-%m-%d') as data_ordem,
  case
    when tipo_sigla is not null and numero is not null
      then tipo_sigla || ' ' || numero || coalesce(', ' || lower(emenda), '')
    else titulo
  end as titulo,
  regexp_replace(coalesce(ementa, '—'), '^\s*[0-9]+\.[0-9]+/[0-9]{4}-[0-9]+[\s\-–]*', '') as ementa,
  resultado,
  votos_sim,
  votos_nao,
  votos_abstencao,
  votos_nao_votou + votos_ausente + votos_outros as sem_voto,
  '/escreva?assunto=votacao&votacao=' || cast(votacao_id as bigint) as link_escrever,
  url_votacao
from cmpa.dim_votacao
order by data desc, votacao_id desc
```

```sql votos_por_vereador
with base as (
  select
    v.nome_parlamentar || ' (' || coalesce(v.partido_sigla_atual, '—') || ')' as vereador,
    f.voto
  from cmpa.fct_voto f
  join cmpa.dim_vereador v on f.vereador_sk = v.vereador_sk
  where v.situacao_atual in ('titular', 'suplente_em_exercicio')
),
categorias as (
  select
    vereador,
    case
      when voto = 'sim' then 'Sim'
      when voto = 'nao' then 'Não'
      when voto = 'abstencao' then 'Abstenção'
      else 'Sem voto registrado'
    end as categoria,
    count(*) as qtd
  from base
  group by all
),
ordem as (
  select vereador, sum(qtd) filter (where categoria <> 'Sem voto registrado') * 1.0 / sum(qtd) as part
  from categorias
  group by vereador
)
select c.vereador, c.categoria, c.qtd, o.part
from categorias c
join ordem o using (vereador)
order by o.part desc, c.vereador
```

```sql resposta_vereadores
with p as (
  select
    m.vereador_sk,
    m.taxa_participacao,
    m.taxa_alinhamento_resultado
  from cmpa.mart_votos_vereador m
  join cmpa.dim_vereador v on m.vereador_sk = v.vereador_sk
  where v.situacao_atual in ('titular', 'suplente_em_exercicio')
)
select
  'Entre os ' || count(*) || ' vereadores em exercício, a participação mediana foi de '
    || replace(printf('%.0f', 100 * median(taxa_participacao)), '.', ',')
    || '% das votações (sim, não ou abstenção). '
    || count(*) filter (where taxa_participacao >= 0.9) || ' votaram em 90% ou mais delas, e '
    || count(*) filter (where taxa_participacao < 0.5) || ' em menos da metade.' as texto
from p
```

```sql tabela_vereadores
select
  v.nome_parlamentar,
  '/vereadores/' || v.vereador_id as link_perfil,
  coalesce(v.partido_sigla_atual, '—') as partido,
  m.votacoes_registradas,
  m.votos_sim,
  m.votos_nao,
  m.votos_abstencao,
  m.votos_nao_votou + m.votos_ausente + m.votos_outros as sem_voto,
  m.taxa_participacao,
  m.taxa_alinhamento_resultado
from cmpa.mart_votos_vereador m
join cmpa.dim_vereador v on m.vereador_sk = v.vereador_sk
where v.situacao_atual in ('titular', 'suplente_em_exercicio')
order by m.taxa_participacao desc, v.nome_parlamentar
```

```sql mais_divididas
select
  strftime(data, '%d/%m/%Y') as data_fmt,
  strftime(data, '%Y-%m-%d') as data_ordem,
  case
    when tipo_sigla is not null and numero is not null
      then tipo_sigla || ' ' || numero || coalesce(', ' || lower(emenda), '')
    else titulo
  end as titulo,
  regexp_replace(coalesce(ementa, '—'), '^\s*[0-9]+\.[0-9]+/[0-9]{4}-[0-9]+[\s\-–]*', '') as ementa,
  resultado,
  votos_sim,
  votos_nao,
  abs(votos_sim - votos_nao) as diferenca,
  url_votacao
from cmpa.dim_votacao
order by diferenca, data desc
limit 10
```

<p class="cs-lead">Como os vereadores votaram nos projetos e emendas que passaram por votação nominal no plenário. Cada votação leva à página oficial com o voto de cada um.</p>

<DataNotice queries={[periodo_votacoes, ultima_coleta, resumo_votacoes, resposta_resultado, votacoes_por_mes, lista_votacoes, votos_por_vereador, resposta_vereadores, tabela_vereadores, mais_divididas, votacoes_mes_tabela]} />

<p class="cs-meta">{fill`Última coleta: ${ultima_coleta[0]?.data}. `}{fill`Período: ${periodo_votacoes[0]?.data_ini} a ${periodo_votacoes[0]?.data_fim}. `}Chamadas, verificações de quórum, eleições internas e votações anuladas ficam de fora.</p>

<div class="cs-kpis-wrap"><div class="cs-kpis">
  <Kpi query={resumo_votacoes} label="votações nominais" value={resumo_votacoes[0]?.total} note="projetos, emendas e vetos" href="https://votacoes.camarapoa.rs.gov.br/votacoes?filtro=nominais" />
  <Kpi query={resumo_votacoes} label="aprovadas" value={resumo_votacoes[0]?.aprovadas} note="projetos e emendas" />
  <Kpi query={resumo_votacoes} label="rejeitadas" value={resumo_votacoes[0]?.rejeitadas} note="sem contar vetos" />
  <Kpi query={resumo_votacoes} label="participação dos vereadores" value={resumo_votacoes[0]?.participacao_pct} format="pct" note="registros com sim, não ou abstenção" />
</div></div>

<QuestionSection id="resultados" question="O que foi votado, e o que passou?">

<WhenLoaded queries={[resposta_resultado]}>

<p class="cs-answer"><Value data={resposta_resultado} column=texto /></p>

</WhenLoaded>

<WhenLoaded queries={[votacoes_por_mes]}>

<BarChart
  data={votacoes_por_mes}
  x=mes
  y=votacoes
  series=resultado
  type=stacked
  sort=false
  title="Votações nominais por mês"
  subtitle="Pelo resultado de cada votação"
  chartAreaHeight=280
  seriesColors={{ 'Aprovada': 'primary', 'Rejeitada': 'info', 'Sobre veto': 'accent', 'Outro desfecho': 'base-300' }}
/>

</WhenLoaded>

<ChartNote data={votacoes_por_mes} source={votacoes_mes_tabela} table="votacoes_mes_tabela" label="tabela com as votações de cada mês" />

```sql votacoes_mes_tabela
select
  mes,
  strftime(mes_inicio, '%Y-%m') as mes_ordem,
  cast(sum(votacoes) as integer) as total,
  cast(coalesce(sum(votacoes) filter (where resultado = 'Aprovada'), 0) as integer) as aprovadas,
  cast(coalesce(sum(votacoes) filter (where resultado = 'Rejeitada'), 0) as integer) as rejeitadas,
  cast(coalesce(sum(votacoes) filter (where resultado = 'Sobre veto'), 0) as integer) as vetos,
  cast(coalesce(sum(votacoes) filter (where resultado = 'Outro desfecho'), 0) as integer) as outras
from ${votacoes_por_mes}
group by 1, 2
order by mes_ordem
```

<WhenLoaded queries={[votacoes_mes_tabela]}>

<details class="cs-howto cs-howto--wide">
<summary>Tabela com as votações de cada mês</summary>

<CsTable
  data={votacoes_mes_tabela}
  name="votacoes_mes_tabela"
  caption="Votações nominais por mês, pelo resultado"
  columns={[
    { id: 'mes', title: 'Mês', sortBy: 'mes_ordem', rowHeader: true },
    { id: 'total', title: 'Total', format: 'int' },
    { id: 'aprovadas', title: 'Aprovadas', format: 'int' },
    { id: 'rejeitadas', title: 'Rejeitadas', format: 'int' },
    { id: 'vetos', title: 'Sobre veto', format: 'int' },
    { id: 'outras', title: 'Outro desfecho', format: 'int' }
  ]}
/>

</details>

</WhenLoaded>

<CsTable
  data={lista_votacoes}
  name="lista_votacoes"
  caption="Votações nominais{fill` de ${periodo_votacoes[0]?.data_ini} a ${periodo_votacoes[0]?.data_fim}`}, da mais recente para a mais antiga"
  search={true}
  limit={15}
  emptyMessage="Nenhuma votação no período."
  columns={[
    { id: 'data_fmt', title: 'Data', sortBy: 'data_ordem' },
    { id: 'titulo', title: 'Matéria', wrap: true, rowHeader: true },
    { id: 'ementa', title: 'Ementa', wrap: true },
    { id: 'resultado', title: 'Resultado' },
    { id: 'votos_sim', title: 'Sim', format: 'int' },
    { id: 'votos_nao', title: 'Não', format: 'int' },
    { id: 'votos_abstencao', title: 'Abstenções', format: 'int' },
    { id: 'sem_voto', title: 'Sem voto', format: 'int', description: 'Não votou, ausente, justificado ou em representação externa.' },
    { id: 'link_escrever', title: 'Perguntar', type: 'link', text: 'Escrever' },
    { id: 'url_votacao', title: 'Fonte', type: 'link', text: 'CMPA ↗' }
  ]}
/>

<details class="cs-howto">
<summary>O que entra aqui</summary>

- Só votações **nominais** de projetos, emendas e vetos, publicadas no [portal de votações da Câmara](https://votacoes.camarapoa.rs.gov.br/votacoes?filtro=nominais), de agosto de 2026 em diante. Votações simbólicas não registram o voto de cada vereador e não aparecem.
- Uma matéria pode ter várias votações: o projeto e cada emenda são votados em separado.
- As votações **sobre veto** são contadas à parte. O portal também marca muitas delas como "Rejeitado", mas isso não quer dizer que o projeto inteiro caiu: um veto parcial atinge só trechos de um projeto já aprovado.
- "Outro desfecho" aparece quando o portal registra um resultado que ainda não sabemos classificar.
- Votações que o portal marca como nulas, e uma chamada de presença registrada como votação de projeto, não entram em nenhuma conta desta página.

</details>

</QuestionSection>

<QuestionSection id="vereadores" question="Como cada vereador votou?">

<WhenLoaded queries={[resposta_vereadores]}>

<p class="cs-answer"><Value data={resposta_vereadores} column=texto /></p>

</WhenLoaded>

<WhenLoaded queries={[votos_por_vereador]}>

<BarChart
  data={votos_por_vereador}
  x=vereador
  y=qtd
  series=categoria
  type=stacked100
  swapXY=true
  sort=false
  title="Votos de cada vereador"
  subtitle="Parcela das votações nominais do período, vereadores em exercício"
  seriesOrder={['Sim', 'Não', 'Abstenção', 'Sem voto registrado']}
  seriesColors={{ 'Sim': 'primary', 'Não': 'info', 'Abstenção': 'accent', 'Sem voto registrado': 'base-300' }}
/>

</WhenLoaded>

<ChartNote data={votos_por_vereador} source={tabela_vereadores} table="votos_vereadores" label="tabela com os votos de cada vereador" />

<CsTable
  data={tabela_vereadores}
  name="votos_vereadores"
  caption="Votos de cada vereador em exercício{fill`, ${periodo_votacoes[0]?.data_ini} a ${periodo_votacoes[0]?.data_fim}`}"
  search={true}
  columns={[
    { id: 'link_perfil', title: 'Vereador', type: 'link', label: 'nome_parlamentar', rowHeader: true },
    { id: 'partido', title: 'Partido' },
    { id: 'votos_sim', title: 'Sim', format: 'int' },
    { id: 'votos_nao', title: 'Não', format: 'int' },
    { id: 'votos_abstencao', title: 'Abstenções', format: 'int' },
    { id: 'sem_voto', title: 'Sem voto', format: 'int', description: 'Não votou, ausente, justificado ou em representação externa.' },
    { id: 'taxa_participacao', title: 'Participação', format: 'pct0', bar: true, description: 'Votações com sim, não ou abstenção, sobre as votações em que o nome aparece.' },
    { id: 'taxa_alinhamento_resultado', title: 'Com o resultado', format: 'pct0', description: 'Votou do lado que venceu: sim em matéria aprovada ou não em rejeitada. Só conta votos sim ou não, sem as votações de veto.' }
  ]}
/>

<details class="cs-howto">
<summary>Como ler estes números</summary>

- **Participação**: votações em que o vereador votou sim, não ou se absteve, sobre as votações em que o nome dele aparece na lista oficial. Quem assumiu ou se licenciou no meio do período só é contado nas votações em que constava.
- **Sem voto registrado**: o portal marca "não votou", "ausente", "justificado" ou "representação externa". Ausência justificada e representação externa não são faltas, mas baixam a participação.
- **Com o resultado**: parcela dos votos sim ou não que ficaram do lado vencedor, sem as votações de veto. Não mede alinhamento com o governo nem com partidos; só diz se o voto coincidiu com o desfecho.

</details>

</QuestionSection>

<QuestionSection id="divididas" question="Quais votações dividiram mais o plenário?">

<p class="cs-answer">As dez votações com menor diferença entre votos sim e não. {fill`${resumo_votacoes[0]?.apertadas} votações do período foram decididas por três votos ou menos.`}</p>

<CsTable
  data={mais_divididas}
  name="mais_divididas"
  caption="As dez votações com menor diferença entre sim e não"
  columns={[
    { id: 'data_fmt', title: 'Data', sortBy: 'data_ordem' },
    { id: 'titulo', title: 'Matéria', wrap: true, rowHeader: true },
    { id: 'ementa', title: 'Ementa', wrap: true },
    { id: 'resultado', title: 'Resultado' },
    { id: 'votos_sim', title: 'Sim', format: 'int' },
    { id: 'votos_nao', title: 'Não', format: 'int' },
    { id: 'diferenca', title: 'Diferença', format: 'int' },
    { id: 'url_votacao', title: 'Fonte', type: 'link', text: 'CMPA ↗' }
  ]}
/>

</QuestionSection>
