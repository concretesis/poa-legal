---
title: Escreva para a Câmara
description: Escolha o assunto, complete o modelo e envie pelo seu próprio e-mail à Câmara ou a um gabinete de Porto Alegre. Site independente.
og:
  title: "Escreva para seu vereador | POA Legal"
sidebar_position: 4
hide_toc: true
---

```sql gabinetes
select
  vereador_id,
  nome_parlamentar as nome,
  email,
  nome_parlamentar || ' (' || coalesce(partido_sigla_atual, '—')
    || case situacao_atual
      when 'licenciado' then ', em licença'
      when 'suplente_em_exercicio' then ', suplente em exercício'
      else ''
    end || ')' as rotulo
from cmpa.dim_vereador
where situacao_atual is not null
order by nome_normalizado
```

```sql faltas_gabinete
select vereador_id, periodo, faltas, sessoes_devidas from cmpa.efetividade_ano
```

```sql gastos_gabinete
select
  g.vereador_id,
  strftime(g.competencia, '%Y-%m') || ' ' || g.categoria as id,
  g.categoria,
  strftime(g.competencia, '%m/%Y') as mes,
  cast(g.valor_total as double) as valor,
  k.km,
  coalesce(k.url_fonte, 'https://transparencia.camarapoa.rs.gov.br/gastos/vereadores') as fonte,
  strftime(g.competencia, '%m/%Y') || ' · ' || g.categoria
    || coalesce(' · ' || replace(printf('%,d', cast(k.km as bigint)), ',', '.') || ' km', '') as rotulo
from cmpa.mart_gastos_vereador g
left join cmpa.km_veiculo k
  on g.vereador_id = k.vereador_id
  and g.competencia = k.competencia
  and g.categoria = 'Indenização por Uso de Veículo Particular'
where g.valor_total > 0
  and g.categoria <> 'Sem categoria'
  and g.competencia > (select max(competencia) from cmpa.mart_gastos_vereador) - interval 12 month
order by g.competencia desc, g.valor_total desc
```

```sql propostas_gabinete
select
  v.vereador_id,
  p.proposicao_sk as id,
  p.tipo_sigla || ' ' || printf('%d', cast(p.numero as bigint)) || '/' || printf('%d', cast(p.ano as bigint)) as titulo,
  regexp_replace(coalesce(p.ementa, ''), '^\s*[0-9]+\.[0-9]+/[0-9]{4}-[0-9]+[\s\-–]*', '') as ementa,
  p.url_processo as fonte
from cmpa.fct_proposicao_autoria fa
join cmpa.dim_vereador v on fa.vereador_sk = v.vereador_sk
join cmpa.dim_proposicao p on fa.proposicao_sk = p.proposicao_sk
where v.situacao_atual is not null
qualify row_number() over (partition by v.vereador_id order by p.data_protocolo desc, p.processo_id desc) <= 100
order by p.data_protocolo desc, p.processo_id desc
```

```sql votacoes_lista
select
  cast(cast(votacao_id as bigint) as varchar) as id,
  strftime(data, '%d/%m/%Y') as data,
  case
    when tipo_sigla is not null and numero is not null
      then tipo_sigla || ' ' || numero || coalesce(', ' || lower(emenda), '')
    else titulo
  end as titulo,
  regexp_replace(coalesce(ementa, ''), '^\s*[0-9]+\.[0-9]+/[0-9]{4}-[0-9]+[\s\-–]*', '') as ementa,
  url_votacao as fonte
from cmpa.dim_votacao
order by dim_votacao.data desc, votacao_id desc
```

```sql votos_gabinete
select
  v.vereador_id,
  cast(cast(f.votacao_id as bigint) as varchar) as id,
  f.voto,
  f.voto_original as voto_rotulo
from cmpa.fct_voto f
join cmpa.dim_vereador v on f.vereador_sk = v.vereador_sk
where v.situacao_atual is not null
```

<p class="cs-lead">Escolha o assunto, complete o texto e envie pelo seu próprio e-mail. O site não envia a mensagem nem guarda o que você escreve.</p>

<DataNotice queries={[gabinetes, faltas_gabinete, gastos_gabinete, propostas_gabinete, votacoes_lista, votos_gabinete]} />

<EmailComposer
  offices={gabinetes}
  absences={faltas_gabinete}
  expenses={gastos_gabinete}
  bills={propostas_gabinete}
  votings={votacoes_lista}
  votes={votos_gabinete}
/>

<details class="cs-howto">
<summary>Como funciona</summary>

- **Abrir no meu e-mail** usa o programa de e-mail do seu aparelho. Se nada abrir, copie o texto e o endereço e cole no seu e-mail.
- Os números e links do texto vêm das mesmas fontes oficiais usadas no site. Você pode mudar tudo antes de enviar.
- Os e-mails dos gabinetes são os publicados nos perfis do [site da Câmara](https://www.camarapoa.rs.gov.br/vereadores). Reclamações e denúncias vão para a [Ouvidoria](https://transparencia.camarapoa.rs.gov.br/ouvidoria).
- Este site é independente. A resposta depende da Câmara ou do gabinete.

</details>
