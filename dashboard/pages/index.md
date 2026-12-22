---
title: "POA Legal: o que fazem os vereadores de Porto Alegre"
hide_title: true
description: Faltas, votos, propostas e gastos dos vereadores, com link para a fonte oficial. Site independente, sem vínculo com a Câmara.
og:
  title: "POA Legal: o que fazem os vereadores de Porto Alegre"
hide_toc: true
---

<script>
	import { axisBRL } from '../components/ptBRNumbers.js';
	import { fill } from '../components/queryState.js';
</script>

<h1 class="title">Câmara Municipal de Porto Alegre</h1>

```sql resumo_geral
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
),
vereadores_ativos as (
  select count(*) as qtd
  from cmpa.dim_vereador
  where situacao_atual in ('titular', 'suplente_em_exercicio')
),
sessoes_ano as (
  select
    count(*) as qtd,
    min(data) as data_ini,
    max(data) as data_fim
  from cmpa.dim_sessao, ano_ref
  where extract(year from data) = ano_ref.ano
),
proposicoes_ano as (
  select
    count(*) as qtd,
    min(dp.data_protocolo) as data_ini,
    max(dp.data_protocolo) as data_fim
  from cmpa.dim_proposicao dp, ano_ref
  where dp.ano = ano_ref.ano
),
gastos_ano as (
  select
    coalesce(sum(mg.valor_total), 0) as total,
    min(mg.competencia) as comp_ini,
    max(mg.competencia) as comp_fim
  from cmpa.mart_gastos_vereador mg, ano_ref
  where mg.ano = ano_ref.ano
),
registro_recente as (
  select greatest(
    coalesce((select max(ultima_aparicao) from cmpa.dim_vereador), date '1900-01-01'),
    coalesce((select max(data) from cmpa.dim_sessao), date '1900-01-01'),
    coalesce((select max(data_protocolo) from cmpa.dim_proposicao), date '1900-01-01'),
    coalesce((select max(competencia) from cmpa.mart_gastos_vereador), date '1900-01-01')
  ) as ultima_data
)
select
  printf('%d', cast(ano_ref.ano as bigint)) as ano_referencia,
  vereadores_ativos.qtd as vereadores_em_exercicio,
  sessoes_ano.qtd as sessoes_no_ano,
  strftime(sessoes_ano.data_ini, '%d/%m/%Y') || ' a ' || strftime(sessoes_ano.data_fim, '%d/%m/%Y') as periodo_sessoes,
  proposicoes_ano.qtd as proposicoes_no_ano,
  strftime(proposicoes_ano.data_ini, '%d/%m/%Y') || ' a ' || strftime(proposicoes_ano.data_fim, '%d/%m/%Y') as periodo_proposicoes,
  gastos_ano.total as gasto_total_ano,
  strftime(gastos_ano.comp_ini, '%m/%Y') || ' a ' || strftime(gastos_ano.comp_fim, '%m/%Y') as periodo_gastos,
  strftime(registro_recente.ultima_data, '%d/%m/%Y') as registro_mais_recente
from ano_ref, vereadores_ativos, sessoes_ano, proposicoes_ano, gastos_ano, registro_recente
```

```sql ultima_coleta
select strftime(max(data_coleta), '%d/%m/%Y') as data from cmpa.coleta
```

```sql periodo_faltas
select distinct periodo from cmpa.efetividade_ano
```

```sql faltas_base
select
  e.*,
  coalesce(v.partido_sigla_atual, '—') as partido,
  '/vereadores/' || e.vereador_id as link_perfil
from cmpa.efetividade_ano e
join cmpa.dim_vereador v on e.vereador_sk = v.vereador_sk
where e.comparavel
```

```sql relatorios_efetividade
select
  mes,
  strftime(mes, '%m/%Y') as mes_fmt,
  sessoes_ordinarias,
  sessoes_extraordinarias,
  url_relatorio,
  url_adendo,
  strftime(mes, '%Y-%m') as mes_ordem
from cmpa.dim_relatorio_efetividade
where ano = (select max(ano) from cmpa.dim_relatorio_efetividade)
order by mes desc
```

```sql destaque_faltas
with sem_faltas as (
  select
    count(*) as qtd,
    string_agg(nome_parlamentar, ', ' order by nome_parlamentar) as nomes
  from ${faltas_base}
  where faltas = 0
),
menos as (
  select min(faltas) as faltas from ${faltas_base}
),
mais as (
  select *
  from ${faltas_base}
  order by faltas desc, taxa_faltas desc, nome_parlamentar
  limit 1
),
avaliados as (
  select count(*) as total from ${faltas_base}
)
select
  case
    when sem_faltas.qtd = 1 then '1 vereador'
    when sem_faltas.qtd > 1 then printf('%d vereadores', cast(sem_faltas.qtd as bigint))
    else 'Ninguém'
  end as sem_metric,
  case
    when sem_faltas.qtd between 1 and 4 then sem_faltas.nomes
    when sem_faltas.qtd > 4 then 'Nenhuma falta no período'
    else printf('O menor total foi de %d', cast(menos.faltas as bigint))
  end as sem_headline,
  printf('%d de %d vereadores comparados', cast(sem_faltas.qtd as bigint), cast(avaliados.total as bigint)) as sem_sublabel,
  round(100.0 * sem_faltas.qtd / avaliados.total, 1) as sem_pct,
  printf('%d faltas', cast(mais.faltas as bigint)) as mais_metric,
  mais.nome_parlamentar || ' (' || mais.partido || ')' as mais_headline,
  printf('em %d sessões, sem contar licenças', cast(mais.sessoes_devidas as bigint)) as mais_sublabel,
  round(100.0 * mais.taxa_faltas, 1) as mais_pct,
  mais.link_perfil as mais_profile_url
from sem_faltas, menos, mais, avaliados
```

```sql destaque_producao_extremos
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
),
por_vereador as (
  select
    v.vereador_id,
    v.nome_parlamentar,
    coalesce(v.partido_sigla_atual, '—') as partido,
    sum(mp.total_proposicoes) as total_props,
    sum(mp.proposicoes_autor_principal) as autor_principal,
    sum(mp.proposicoes_virou_lei) as leis,
    cast(sum(mp.proposicoes_virou_lei) as double) / nullif(sum(mp.total_proposicoes), 0) as taxa_lei,
    coalesce(v.url_perfil, 'https://www.camarapoa.rs.gov.br/processos') as url_fonte
  from cmpa.mart_producao_legislativa mp
  join cmpa.dim_vereador v on mp.vereador_sk = v.vereador_sk
  join ano_ref on mp.ano = ano_ref.ano
  group by 1, 2, 3, v.url_perfil
),
top_leis as (
  select *
  from por_vereador
  order by leis desc, taxa_lei desc, total_props desc, nome_parlamentar asc
  limit 1
),
top_props as (
  select *
  from por_vereador
  order by total_props desc, leis desc, nome_parlamentar asc
  limit 1
)
select
  top_leis.nome_parlamentar || ' (' || top_leis.partido || ')' as leis_headline,
  printf('%d leis', cast(top_leis.leis as bigint)) as leis_metric,
  printf('%d proposições no ano (autoria/coautoria)', cast(top_leis.total_props as bigint)) as leis_sublabel,
  round(top_leis.taxa_lei * 100.0, 1) as leis_pct,
  '/vereadores/' || top_leis.vereador_id as leis_profile_url,
  top_leis.url_fonte as leis_source_url,
  top_props.nome_parlamentar || ' (' || top_props.partido || ')' as props_headline,
  printf('%d proposições', cast(top_props.total_props as bigint)) as props_metric,
  printf('%d como autor principal · %d viraram lei', cast(top_props.autor_principal as bigint), cast(top_props.leis as bigint)) as props_sublabel,
  round((cast(top_props.autor_principal as double) / nullif(top_props.total_props, 0)) * 100.0, 1) as props_pct,
  '/vereadores/' || top_props.vereador_id as props_profile_url,
  top_props.url_fonte as props_source_url
from top_leis, top_props
```

```sql destaque_gastos_extremos
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
),
mensal as (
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
ativos as (
  select
    v.vereador_sk,
    v.vereador_id,
    v.nome_parlamentar,
    coalesce(v.partido_sigla_atual, '—') as partido,
    sum(m.gasto_mes) as gasto_ano,
    coalesce(sum(m.cota_mes), 0.0) as cota_ano,
    count(m.competencia) as meses_com_gasto,
    coalesce(v.url_perfil, 'https://transparencia.camarapoa.rs.gov.br/gastos/vereadores') as url_fonte
  from cmpa.dim_vereador v
  left join mensal m on v.vereador_sk = m.vereador_sk
  where v.situacao_atual in ('titular', 'suplente_em_exercicio')
  group by 1, 2, 3, 4, v.url_perfil
),
sem_registro as (
  select
    count(*) filter (where gasto_ano is null) as qtd,
    count(*) filter (where gasto_ano <= 0) as zerados
  from ativos
),
menor_pos as (
  select *
  from ativos
  where gasto_ano > 0
  order by gasto_ano asc, nome_parlamentar asc
  limit 1
),
maior as (
  select *
  from ativos
  order by gasto_ano desc nulls last, nome_parlamentar asc
  limit 1
)
select
  menor_pos.nome_parlamentar || ' (' || menor_pos.partido || ')' as menor_headline,
  menor_pos.gasto_ano as menor_metric,
  printf('%d meses com débito QBM', cast(menor_pos.meses_com_gasto as bigint))
    || case when sem_registro.zerados > 0 then printf(' · outros %d com gasto zero', cast(sem_registro.zerados as bigint)) else '' end
    || case when sem_registro.qtd > 0 then printf(' · %d sem registro na cota', cast(sem_registro.qtd as bigint)) else '' end as menor_sublabel,
  round((menor_pos.gasto_ano / nullif(menor_pos.cota_ano, 0)) * 100.0, 1) as menor_pct,
  '/vereadores/' || menor_pos.vereador_id as menor_profile_url,
  'https://transparencia.camarapoa.rs.gov.br/gastos/vereadores' as menor_source_url,
  maior.nome_parlamentar || ' (' || maior.partido || ')' as maior_headline,
  maior.gasto_ano as maior_metric,
  printf('%d meses com débito QBM no ano', cast(maior.meses_com_gasto as bigint)) as maior_sublabel,
  round((maior.gasto_ano / nullif(maior.cota_ano, 0)) * 100.0, 1) as maior_pct,
  '/vereadores/' || maior.vereador_id as maior_profile_url,
  'https://transparencia.camarapoa.rs.gov.br/gastos/vereadores' as maior_source_url
from menor_pos, maior, sem_registro
```

```sql top10_gastos_ano
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
)
select
  mg.nome_parlamentar || ' (' || coalesce(mg.partido_sigla, '—') || ')' as parlamentar,
  sum(mg.valor_total) as gasto_total
from cmpa.mart_gastos_vereador mg, ano_ref
where mg.ano = ano_ref.ano
group by 1
order by gasto_total desc
limit 10
```

```sql gastos_mensais_camara
-- O mês corrente ainda recebe lançamentos; fica fora para não parecer uma queda.
select
  competencia,
  sum(valor_total) as gasto_total_mes
from cmpa.mart_gastos_vereador
where competencia < date_trunc('month', current_date)
group by 1
order by competencia asc
```

```sql periodo_gastos_mensais
select
  strftime(min(competencia), '%m/%Y') || ' a ' || strftime(max(competencia), '%m/%Y') as intervalo
from ${gastos_mensais_camara}
```

```sql gastos_por_categoria_camara
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
)
select
  mg.categoria,
  sum(mg.qtd_lancamentos) as lancamentos,
  sum(mg.valor_bruto) as valor_bruto,
  sum(mg.valor_estornos) as valor_estornos,
  sum(mg.valor_total) as valor_liquido
from cmpa.mart_gastos_vereador mg, ano_ref
where mg.ano = ano_ref.ano
group by 1
order by valor_liquido desc
```

```sql faltas_grafico
with situacoes as (
  select nome_parlamentar, partido, faltas, 'Faltas' as situacao, faltas as sessoes from ${faltas_base}
  union all
  select nome_parlamentar, partido, faltas, 'Justificadas', sessoes_justificadas from ${faltas_base}
  union all
  select nome_parlamentar, partido, faltas, 'Em licença', sessoes_licenca from ${faltas_base}
)
select
  nome_parlamentar || ' (' || partido || ')' as parlamentar,
  situacao,
  sessoes
from situacoes
order by faltas desc, nome_parlamentar, situacao
```

```sql faltas_tabela
select
  link_perfil,
  nome_parlamentar,
  partido,
  faltas,
  taxa_faltas,
  sessoes_justificadas,
  sessoes_licenca,
  faltas_comissao
from ${faltas_base}
order by faltas desc, nome_parlamentar
```

```sql resposta_faltas
select
  upper(periodo[1]) || periodo[2:] || ', a Câmara fez ' || cast(any_value(sessoes_ano) as bigint)
    || ' sessões ordinárias e extraordinárias. Os ' || count(*) || ' vereadores comparados somaram '
    || cast(sum(faltas) as bigint) || ' faltas, ou '
    || replace(printf('%.1f', 100.0 * sum(faltas) / sum(sessoes_devidas)), '.', ',')
    || '% das sessões a que deviam ir. '
    || case count(*) filter (where faltas = 0)
      when 0 then 'Todos faltaram ao menos uma vez.'
      when 1 then 'Só um não faltou nenhuma vez.'
      else count(*) filter (where faltas = 0) || ' deles não faltaram nenhuma vez.'
    end as texto
from (select * replace ('de ' || periodo as periodo) from ${faltas_base})
group by periodo
```

```sql proposicoes_tipo_nome
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
),
tipos as (
  select dp.tipo_nome, dp.virou_lei
  from cmpa.dim_proposicao dp, ano_ref
  where dp.ano = ano_ref.ano
    and dp.tipo_sigla in (
      select p2.tipo_sigla
      from cmpa.dim_proposicao p2, ano_ref a2
      where p2.ano = a2.ano
      group by 1
      having count(*) >= 5
    )
)
select tipo_nome, 'Virou lei' as situacao, count(*) filter (where virou_lei) as quantidade from tipos group by 1
union all
select tipo_nome, 'Ainda não virou lei' as situacao, count(*) filter (where not virou_lei) as quantidade from tipos group by 1
```

```sql resposta_proposicoes
with ano_ref as (
  select max(ano) as ano from cmpa.dim_proposicao
),
ano as (
  select dp.* from cmpa.dim_proposicao dp, ano_ref where dp.ano = ano_ref.ano
),
principal as (
  select tipo_nome, count(*) as qtd from ano group by 1 order by qtd desc limit 1
)
select
  'Em ' || (select printf('%d', cast(ano as bigint)) from ano_ref)
    || ' foram protocoladas ' || replace(format('{:,}', (select count(*) from ano)), ',', '.')
    || ' proposições. O tipo mais comum é ' || principal.tipo_nome
    || ', com ' || replace(format('{:,}', principal.qtd), ',', '.')
    || '. Até agora, ' || replace(format('{:,}', (select count(*) filter (where virou_lei) from ano)), ',', '.')
    || ' viraram lei.' as texto
from principal
```

```sql resposta_gastos
select
  categoria as maior_categoria,
  valor_liquido / sum(valor_liquido) over () as parcela,
  sum(valor_liquido) over () as total
from ${gastos_por_categoria_camara}
order by valor_liquido desc
limit 1
```

<p class="cs-lead">Faltas, propostas e gastos dos vereadores de Porto Alegre, a partir dos documentos oficiais da Câmara. Cada número leva ao documento de onde saiu.</p>

<DataNotice queries={[resumo_geral, ultima_coleta, periodo_faltas, relatorios_efetividade, destaque_faltas, destaque_producao_extremos, destaque_gastos_extremos, top10_gastos_ano, gastos_mensais_camara, periodo_gastos_mensais, gastos_por_categoria_camara, faltas_grafico, faltas_tabela, resposta_faltas, proposicoes_tipo_nome, resposta_proposicoes, resposta_gastos, proposicoes_tipo_tabela, gastos_mensais_tabela]} />

<p class="cs-meta">{fill`Ano de referência: ${resumo_geral[0]?.ano_referencia}. `}{fill`Última coleta de dados: ${ultima_coleta[0]?.data}` || 'Coleta dos dados'} (<a href="/sobre">ver por fonte</a>; <a href="/como-funciona">como estes dados chegam aqui</a>). Os números podem divergir dos oficiais (<a href="/sobre#quando-um-dado-pode-divergir">entenda por quê</a>).{fill` Registro mais recente: ${resumo_geral[0]?.registro_mais_recente}.`}</p>

<div class="cs-kpis-wrap"><div class="cs-kpis">
  <Kpi query={resumo_geral} label="vereadores em exercício" value={resumo_geral[0]?.vereadores_em_exercicio} href="https://www.camarapoa.rs.gov.br/vereadores" />
  <Kpi query={resumo_geral} label="sessões plenárias{fill` em ${resumo_geral[0]?.ano_referencia}`}" value={resumo_geral[0]?.sessoes_no_ano} note={resumo_geral[0]?.periodo_sessoes} href="https://www.camarapoa.rs.gov.br/sessoes_plenarias" />
  <Kpi query={resumo_geral} label="proposições protocoladas" value={resumo_geral[0]?.proposicoes_no_ano} note={resumo_geral[0]?.periodo_proposicoes} href="https://www.camarapoa.rs.gov.br/processos" />
  <Kpi query={resumo_geral} label="gastos dos gabinetes na cota mensal" value={resumo_geral[0]?.gasto_total_ano} format="brl" note={resumo_geral[0]?.periodo_gastos} href="https://transparencia.camarapoa.rs.gov.br/gastos/vereadores" />
</div></div>

## Destaques do período

<p class="cs-section-note">Marcas objetivas tiradas dos registros oficiais, sem juízo de valor. Cada cartão mostra o período considerado e leva ao perfil e à fonte.</p>

<div class="cs-highlights-grid">
  <HighlightCard
    query={destaque_faltas}
    tag="Nenhuma falta"
    tone="neutral"
    icon="check"
    metric={destaque_faltas[0]?.sem_metric}
    headline={destaque_faltas[0]?.sem_headline}
    sublabel={destaque_faltas[0]?.sem_sublabel}
    percent={destaque_faltas[0]?.sem_pct}
    percentLabel="Parcela sem faltas"
    period={periodo_faltas[0]?.periodo}
    profileUrl="/vereadores"
    profileLabel="Ver todos"
    sourceUrl="https://transparencia.camarapoa.rs.gov.br/vereadores/efetividade"
  />
  <HighlightCard
    query={destaque_faltas}
    tag="Mais faltas"
    tone="neutral"
    icon="alert"
    metric={destaque_faltas[0]?.mais_metric}
    headline={destaque_faltas[0]?.mais_headline}
    sublabel={destaque_faltas[0]?.mais_sublabel}
    percent={destaque_faltas[0]?.mais_pct}
    percentLabel="Faltas sobre as sessões"
    period={periodo_faltas[0]?.periodo}
    profileUrl={destaque_faltas[0]?.mais_profile_url}
    sourceUrl="https://transparencia.camarapoa.rs.gov.br/vereadores/efetividade"
  />
  <HighlightCard
    query={destaque_producao_extremos}
    tag="Mais Leis Sancionadas"
    tone="neutral"
    icon="law"
    metric={destaque_producao_extremos[0]?.leis_metric}
    headline={destaque_producao_extremos[0]?.leis_headline}
    sublabel={destaque_producao_extremos[0]?.leis_sublabel}
    percent={destaque_producao_extremos[0]?.leis_pct}
    percentLabel="Taxa de conversão em lei"
    period={fill`Ano ${resumo_geral[0]?.ano_referencia}`}
    profileUrl={destaque_producao_extremos[0]?.leis_profile_url}
    sourceUrl={destaque_producao_extremos[0]?.leis_source_url ?? 'https://www.camarapoa.rs.gov.br/processos'}
  />
  <HighlightCard
    query={destaque_producao_extremos}
    tag="Mais Proposições"
    tone="neutral"
    icon="doc"
    metric={destaque_producao_extremos[0]?.props_metric}
    headline={destaque_producao_extremos[0]?.props_headline}
    sublabel={destaque_producao_extremos[0]?.props_sublabel}
    percent={destaque_producao_extremos[0]?.props_pct}
    percentLabel="Autoria principal"
    period={fill`Ano ${resumo_geral[0]?.ano_referencia}`}
    profileUrl={destaque_producao_extremos[0]?.props_profile_url}
    sourceUrl={destaque_producao_extremos[0]?.props_source_url ?? 'https://www.camarapoa.rs.gov.br/processos'}
  />
  <HighlightCard
    query={destaque_gastos_extremos}
    tag="Menor Gasto QBM"
    tone="neutral"
    icon="coin"
    metric={destaque_gastos_extremos[0]?.menor_metric}
    metricFormat="brl"
    headline={destaque_gastos_extremos[0]?.menor_headline}
    sublabel={destaque_gastos_extremos[0]?.menor_sublabel}
    percent={destaque_gastos_extremos[0]?.menor_pct}
    percentLabel="Uso da cota nos meses com débito"
    period={resumo_geral[0]?.periodo_gastos}
    profileUrl={destaque_gastos_extremos[0]?.menor_profile_url}
    sourceUrl={destaque_gastos_extremos[0]?.menor_source_url ?? 'https://transparencia.camarapoa.rs.gov.br/gastos/vereadores'}
  />
  <HighlightCard
    query={destaque_gastos_extremos}
    tag="Maior Gasto QBM"
    tone="neutral"
    icon="coin"
    metric={destaque_gastos_extremos[0]?.maior_metric}
    metricFormat="brl"
    headline={destaque_gastos_extremos[0]?.maior_headline}
    sublabel={destaque_gastos_extremos[0]?.maior_sublabel}
    percent={destaque_gastos_extremos[0]?.maior_pct}
    percentLabel="Uso da cota nos meses com débito"
    period={resumo_geral[0]?.periodo_gastos}
    profileUrl={destaque_gastos_extremos[0]?.maior_profile_url}
    sourceUrl={destaque_gastos_extremos[0]?.maior_source_url ?? 'https://transparencia.camarapoa.rs.gov.br/gastos/vereadores'}
  />
</div>

<QuestionSection id="presenca" question="Os vereadores vão às sessões?">

<WhenLoaded queries={[resposta_faltas]}>

<p class="cs-answer"><Value data={resposta_faltas} column=texto /></p>

</WhenLoaded>

<WhenLoaded queries={[faltas_grafico]}>

<BarChart
  data={faltas_grafico}
  x=parlamentar
  y=sessoes
  series=situacao
  type=stacked
  swapXY=true
  sort=false
  seriesOrder={['Faltas', 'Justificadas', 'Em licença']}
  seriesColors={{ 'Faltas': 'accent', 'Justificadas': 'info', 'Em licença': 'base-300' }}
  title="Faltas, justificativas e licenças de cada vereador"
  subtitle="Número de sessões{fill`, ${periodo_faltas[0]?.periodo}`}"
/>

</WhenLoaded>

<ChartNote data={faltas_grafico} source={faltas_tabela} table="faltas_tabela" label="tabela com os números de cada vereador" />

<details class="cs-howto">
<summary>Como esses números são calculados</summary>

A fonte é o relatório mensal de efetividade, em que a Câmara registra as faltas que podem virar desconto no subsídio. Os adendos que corrigem meses já publicados também entram na conta.

- **Falta**: ausência registrada como falta pela Câmara, em sessão ordinária ou extraordinária.
- **Justificada**: sessão em dia de representação externa ou com justificativa aceita.
- **Em licença**: sessão em dia de licença, remunerada ou não.

Não aparecer na lista de comparecimento de uma sessão é diferente de ter falta. Nas sessões ordinárias, o que conta é a presença na Ordem do Dia, e quem estava em reunião ou evento agendado não recebe falta (art. 227 do Regimento).

Só entram na comparação os vereadores que exerciam o mandato em pelo menos metade das sessões do ano. O mês mais recente aparece quando a Câmara publica o relatório. Detalhes em [Sobre e metodologia](/sobre).

</details>

<WhenLoaded queries={[faltas_tabela]}>

<details class="cs-howto cs-howto--wide">
<summary>Tabela com os números de cada vereador</summary>

<CsTable
  data={faltas_tabela}
  name="faltas_tabela"
  caption="Faltas, justificativas e licenças de cada vereador{fill`, ${periodo_faltas[0]?.periodo}`}"
  search={true}
  columns={[
    { id: 'link_perfil', title: 'Vereador', type: 'link', label: 'nome_parlamentar', rowHeader: true },
    { id: 'partido', title: 'Partido' },
    { id: 'faltas', title: 'Faltas', format: 'int' },
    { id: 'taxa_faltas', title: '% de faltas', format: 'pct1', description: 'Faltas sobre as sessões em que exercia o mandato, sem contar as de licença.' },
    { id: 'sessoes_justificadas', title: 'Justificadas', format: 'int' },
    { id: 'sessoes_licenca', title: 'Em licença', format: 'int' },
    { id: 'faltas_comissao', title: 'Faltas em comissões', format: 'int', description: 'Reuniões de comissões permanentes. Não entram no gráfico nem no percentual.' }
  ]}
/>
</details>

</WhenLoaded>

<WhenLoaded queries={[relatorios_efetividade]}>

<details class="cs-howto cs-howto--wide">
<summary>Relatórios oficiais usados</summary>

<CsTable
  data={relatorios_efetividade}
  name="relatorios_efetividade"
  caption="Relatórios mensais de efetividade publicados pela Câmara"
  columns={[
    { id: 'mes_fmt', title: 'Mês', sortBy: 'mes_ordem', rowHeader: true },
    { id: 'sessoes_ordinarias', title: 'Ordinárias', format: 'int' },
    { id: 'sessoes_extraordinarias', title: 'Extraordinárias', format: 'int' },
    { id: 'url_relatorio', title: 'Relatório', type: 'link', text: 'PDF ↗' },
    { id: 'url_adendo', title: 'Adendo', type: 'link', text: 'PDF ↗' }
  ]}
/>
</details>

</WhenLoaded>

</QuestionSection>

<QuestionSection id="proposicoes" question="O que eles propõem?">

<WhenLoaded queries={[resposta_proposicoes]}>

<p class="cs-answer"><Value data={resposta_proposicoes} column=texto /></p>

</WhenLoaded>

<WhenLoaded queries={[proposicoes_tipo_nome]}>

<BarChart
  data={proposicoes_tipo_nome}
  x=tipo_nome
  y=quantidade
  series=situacao
  seriesOrder={['Virou lei', 'Ainda não virou lei']}
  seriesColors={{ 'Virou lei': 'primary', 'Ainda não virou lei': 'info' }}
  type=stacked
  swapXY=true
  xLabelWrap=true
  chartAreaHeight=300
  title="Proposições por tipo{fill` em ${resumo_geral[0]?.ano_referencia}`}"
  subtitle="Tipos com pelo menos 5 proposições no ano"
/>

</WhenLoaded>

<ChartNote data={proposicoes_tipo_nome} source={proposicoes_tipo_tabela} table="proposicoes_tipo_tabela" label="tabela com as proposições de cada tipo" />

```sql proposicoes_tipo_tabela
select
  tipo_nome,
  cast(sum(quantidade) as integer) as total,
  cast(sum(quantidade) filter (where situacao = 'Virou lei') as integer) as viraram_lei
from ${proposicoes_tipo_nome}
group by 1
order by total desc, tipo_nome
```

<WhenLoaded queries={[proposicoes_tipo_tabela]}>

<details class="cs-howto cs-howto--wide">
<summary>Tabela com as proposições de cada tipo</summary>

<CsTable
  data={proposicoes_tipo_tabela}
  name="proposicoes_tipo_tabela"
  caption="Proposições por tipo{fill` em ${resumo_geral[0]?.ano_referencia}`}, nos tipos com pelo menos 5 no ano"
  columns={[
    { id: 'tipo_nome', title: 'Tipo', rowHeader: true, wrap: true },
    { id: 'total', title: 'Total', format: 'int' },
    { id: 'viraram_lei', title: 'Viraram lei', format: 'int' }
  ]}
/>

</details>

</WhenLoaded>

<details class="cs-howto">
<summary>O que conta como proposição</summary>

Proposição é todo documento que um vereador ou o Executivo apresenta para a Câmara analisar: projetos de lei, requerimentos, indicações e resoluções, entre outros. Requerimentos e indicações pedem providências e não viram lei; por isso a comparação mais justa de "leis aprovadas" é entre projetos de lei.

</details>

</QuestionSection>

<QuestionSection id="gastos" question="Quanto os gabinetes gastam, e com quê?">

<WhenLoaded queries={[resumo_geral, resposta_gastos]}>

<p class="cs-answer">Em {resumo_geral[0]?.ano_referencia}, os gabinetes usaram <Value data={resposta_gastos} column=total fmt=brl2 /> da cota mensal. <Value data={resposta_gastos} column=maior_categoria /> responde por <Value data={resposta_gastos} column=parcela fmt=pct0 /> desse valor.</p>

</WhenLoaded>

<WhenLoaded queries={[gastos_mensais_camara]}>

<AreaChart
  data={gastos_mensais_camara}
  x=competencia
  xFmt="mm/yyyy"
  sort=false
  y=gasto_total_mes
  yFmt="brl2"
  echartsOptions={{ xAxis: { axisLabel: { formatter: '{MM}/{yyyy}', hideOverlap: true } }, yAxis: { axisLabel: { formatter: axisBRL } } }}
  fillColor="info"
  lineColor="info"
  fillOpacity=0.18
  markers=true
  chartAreaHeight=320
  title="Gastos de todos os gabinetes, mês a mês"
  subtitle="{fill`De ${periodo_gastos_mensais[0]?.intervalo}. `}O mês em curso entra quando fechar."
/>

</WhenLoaded>

<ChartNote data={gastos_mensais_camara} source={gastos_mensais_tabela} table="gastos_mensais_tabela" label="tabela com os gastos de cada mês" />

```sql gastos_mensais_tabela
select
  strftime(competencia, '%m/%Y') as mes,
  strftime(competencia, '%Y-%m') as mes_ordem,
  gasto_total_mes
from ${gastos_mensais_camara}
order by competencia desc
```

<WhenLoaded queries={[gastos_mensais_tabela]}>

<details class="cs-howto cs-howto--wide">
<summary>Tabela com os gastos de cada mês</summary>

<CsTable
  data={gastos_mensais_tabela}
  name="gastos_mensais_tabela"
  caption="Gastos de todos os gabinetes na cota mensal{fill`, de ${periodo_gastos_mensais[0]?.intervalo}`}"
  columns={[
    { id: 'mes', title: 'Mês', sortBy: 'mes_ordem', rowHeader: true },
    { id: 'gasto_total_mes', title: 'Gasto', format: 'brl' }
  ]}
/>

</details>

</WhenLoaded>

<GastosCategoriaList
  data={gastos_por_categoria_camara}
  title="Com o que o dinheiro foi gasto{fill` em ${resumo_geral[0]?.ano_referencia}`}"
  period={resumo_geral[0]?.periodo_gastos}
/>

<WhenLoaded queries={[top10_gastos_ano]}>

<BarChart
  data={top10_gastos_ano}
  x=parlamentar
  y=gasto_total
  yFmt="brl2"
  echartsOptions={{ xAxis: { axisLabel: { formatter: axisBRL } } }}
  swapXY=true
  labels=true
  labelFmt="brl0"
  fillColor="info"
  rightPadding=72
  chartAreaHeight=320
  title="Os 10 gabinetes que mais usaram a cota{fill` em ${resumo_geral[0]?.ano_referencia}`}"
  subtitle={fill`Período: ${resumo_geral[0]?.periodo_gastos}`}
/>

</WhenLoaded>

<ChartNote data={top10_gastos_ano} table="top10_gastos_ano" label="tabela com os valores dos 10 gabinetes" />

<WhenLoaded queries={[top10_gastos_ano]}>

<details class="cs-howto cs-howto--wide">
<summary>Tabela com os valores dos 10 gabinetes</summary>

<CsTable
  data={top10_gastos_ano}
  name="top10_gastos_ano"
  caption="Gabinetes que mais usaram a cota mensal{fill`, ${resumo_geral[0]?.periodo_gastos}`}"
  columns={[
    { id: 'parlamentar', title: 'Gabinete', rowHeader: true },
    { id: 'gasto_total', title: 'Gasto', format: 'brl' }
  ]}
/>

</details>

</WhenLoaded>

<details class="cs-howto">
<summary>O que é a cota mensal</summary>

Cada gabinete tem uma Quota Básica Mensal (QBM) para despesas do mandato, como reprografia, telefonia, material de expediente, correios e indenização pelo uso de veículo particular. Os valores mostrados são os débitos lançados na cota, já descontados os estornos. Não são o orçamento empenhado ou pago pela Câmara. Detalhes em [Sobre e metodologia](/sobre).

</details>

</QuestionSection>

## Para ir mais fundo

- [Todos os vereadores](/vereadores): presença, proposições e uso da cota de cada um.
- [Partidos](/partidos): as mesmas medidas por partido e as trocas de partido na legislatura.
- [Como funciona](/como-funciona): o caminho dos dados, da Câmara até aqui, sem termos técnicos.
- [Sobre e metodologia](/sobre): como cada número é calculado, as fontes e as limitações conhecidas.
- Para quem quer os dados: <a href="/dbt/" rel="external">documentação técnica (<code>dbt docs</code>)</a> e [arquivos Parquet](https://github.com/concretesis/poa-legal/releases/tag/data-latest).
