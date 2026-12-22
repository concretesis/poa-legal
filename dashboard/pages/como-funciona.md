---
title: Como funciona
description: Como os documentos da Câmara de Porto Alegre viram os números do POA Legal, explicado sem termos técnicos. Site independente.
og:
  title: "De onde vêm os números do POA Legal"
sidebar_position: 98
hide_toc: true
---

<script>
	import { fill } from '../../components/queryState.js';
</script>

```sql ultima_coleta
select strftime(max(data_coleta), '%d/%m/%Y') as data from cmpa.coleta
```

```sql relatorio_exemplo
select
  strftime(f.data, '%d/%m/%Y') as dia,
  v.nome_parlamentar as nome,
  'Representação externa ou justificativa' as registro
from cmpa.fct_efetividade f
join cmpa.dim_vereador v on f.vereador_sk = v.vereador_sk
where v.vereador_id = 'karen-santos'
  and f.registro = 'justificativa'
  and f.data between date '2026-11-01' and date '2026-11-30'
order by f.data
```

```sql volume
select
  (select count(*) from cmpa.fct_efetividade) as faltas,
  (select count(*) from cmpa.fct_voto) as votos,
  (select count(*) from cmpa.dim_proposicao) as propostas,
  (select count(*) from cmpa.fct_gasto) as gastos
```

<p class="cs-lead">Os documentos usados neste site já são públicos. Só que cada um fica num lugar, num formato, e às vezes traz nomes diferentes para a mesma pessoa.</p>

<DataNotice queries={[ultima_coleta, relatorio_exemplo, volume]} />

<p class="cs-answer">Juntar isso sem perder nem inventar nada é trabalho de engenharia de dados. Funciona mais ou menos como o tratamento de água: alguém capta, limpa, testa e só então abre a torneira. Aqui, a água são documentos públicos.</p>

<h2 class="cs-section-title">O caminho, em cinco etapas</h2>

<ol class="cs-steps">

<Step number="1" title="Buscar">

<p>Uma vez por semana, um programa visita os sites da Câmara e copia o que há de novo: relatórios de faltas, atas, projetos, votações e gastos. Ele faz no máximo um pedido por segundo, para não atrapalhar quem está usando esses sites.</p>

<p>{fill`A última visita foi em ${ultima_coleta[0]?.data}. `}A data de cada fonte está em <a href="/sobre">Sobre e metodologia</a>. Essa etapa se chama <strong>coleta</strong>.</p>

</Step>

<Step number="2" title="Guardar o original">

<p>Antes de mexer em qualquer coisa, o programa guarda uma cópia do documento do jeito que ele foi publicado. Se a Câmara trocar o arquivo depois, a versão anterior continua guardada.</p>

<p>É o que permite conferir. Quando um número parece estranho, dá para voltar ao documento e ver se o erro é nosso ou já estava lá.</p>

</Step>

<Step number="3" title="Transformar texto em tabela">

<p>Um PDF é feito para ser lido por gente. O computador vê letras numa página e não sabe que “12 a 16” são cinco dias. Um programa lê o documento e separa cada informação na sua coluna, com uma linha para cada dia.</p>

<div class="cs-compare">
<figure>
<figcaption>No relatório da Câmara, em PDF</figcaption>
<table>
<thead><tr><th scope="col">Vereador</th><th scope="col">Representação externa ou justificativa</th></tr></thead>
<tbody><tr><td>Karen Santos</td><td>12 a 16 e 27 a 29</td></tr></tbody>
</table>
<p class="cs-compare__source">Trecho do <a href="https://transparencia.camarapoa.rs.gov.br/uploads/efetividade_vereadores/2026/efetividade_11_2026.pdf" target="_blank" rel="noopener">relatório de novembro de 2026</a></p>
</figure>
<WhenLoaded queries={[relatorio_exemplo]}>
<figure>
<figcaption>No banco de dados do site</figcaption>
<table>
<thead><tr><th scope="col">Dia</th><th scope="col">Vereador</th><th scope="col">Registro</th></tr></thead>
<tbody>
{#each relatorio_exemplo as linha}
<tr><td>{linha.dia}</td><td>{linha.nome}</td><td>{linha.registro}</td></tr>
{/each}
</tbody>
</table>
</figure>
</WhenLoaded>
</div>

<p>Com uma linha por dia, o computador consegue contar, comparar e somar. Essa etapa se chama <strong>extração</strong>.</p>

</Step>

<Step number="4" title="Arrumar e conferir">

<p>Cada fonte escreve os nomes de um jeito. Para o computador, estas são quatro pessoas:</p>

<table class="cs-names">
<thead><tr><th scope="col">Onde aparece</th><th scope="col">Como está escrito</th></tr></thead>
<tbody>
<tr><td>Relatório de faltas</td><td>Psicóloga Tanise Sabino</td></tr>
<tr><td>Autoria de propostas</td><td>Verª Tanise Pazzim</td></tr>
<tr><td>Gastos do gabinete</td><td>Gab. Ver(a). Psicóloga Tanise Sabino</td></tr>
<tr><td>Transcrição das sessões</td><td>PSICÓLOGA TANISE SABINO</td></tr>
</tbody>
</table>

<p>É uma vereadora só. Uma lista feita à mão liga cada grafia à pessoa certa, e o sistema avisa quando surge um nome que não está nela. Sem isso, parte das propostas ficaria fora do <a href="/vereadores/psicologa-tanise-sabino">perfil dela</a>.</p>

<p>Depois vêm mais de 400 testes automáticos. Eles verificam, por exemplo, se o mesmo gasto não entrou duas vezes e se não há falta marcada em dia sem sessão. Quando um erro grave aparece, a publicação para e o site continua com a versão anterior.</p>

<p>As correções da Câmara também entram aqui. Em agosto de 2025, ela trocou 12 faltas por justificativas depois de publicar o relatório, e o site passou a usar a versão corrigida. Essa etapa se chama <strong>transformação</strong>.</p>

</Step>

<Step number="5" title="Publicar">

<p>Com os dados conferidos, o site é montado de novo: gráficos, tabelas e perfis. Aqueles dias de novembro, somados aos dos outros meses, aparecem no <a href="/vereadores/karen-santos">perfil de Karen Santos</a>, com link para o relatório de onde saíram.</p>

<WhenLoaded queries={[volume]}>
<p>Hoje o site reúne {Number(volume[0]?.faltas).toLocaleString('pt-BR')} registros de faltas, licenças e justificativas, {Number(volume[0]?.votos).toLocaleString('pt-BR')} registros de voto, {Number(volume[0]?.propostas).toLocaleString('pt-BR')} propostas e {Number(volume[0]?.gastos).toLocaleString('pt-BR')} lançamentos de gastos.</p>
</WhenLoaded>

</Step>

</ol>

<h2 class="cs-section-title">O que esse processo não resolve</h2>

<p class="cs-answer">Se o documento da Câmara estiver errado, o número aqui também estará. Os testes encontram contradições, mas não sabem o que aconteceu no plenário.</p>

<p class="cs-answer">O site também depende do ritmo da Câmara: o relatório de faltas só sai depois que o mês termina. E os números mostram o que foi registrado, sem dizer se um mandato é bom ou ruim. As outras limitações estão em <a href="/sobre">Sobre e metodologia</a>.</p>

<h2 class="cs-section-title">O que significam essas palavras</h2>

<dl class="cs-glossary">
<div><dt>Engenharia de dados</dt><dd>O trabalho de levar a informação de onde ela nasce até onde alguém consegue usá-la. É o que está por trás do extrato do banco e do aplicativo que mostra a hora do ônibus.</dd></div>
<div><dt>Banco de dados</dt><dd>Um conjunto de tabelas ligadas entre si. Aqui, a tabela de votos se liga à de vereadores, e por isso cada perfil mostra os votos da pessoa certa.</dd></div>
<div><dt>Pipeline</dt><dd>“Encanamento”, em inglês. É a sequência das cinco etapas, sempre na mesma ordem.</dd></div>
<div><dt>Teste automático</dt><dd>Uma pergunta que o computador refaz antes de cada publicação, como “todo gasto tem um vereador?”.</dd></div>
<div><dt>Código aberto</dt><dd>Os programas deste site são públicos. Quem entende do assunto pode ler, apontar erros e refazer as contas.</dd></div>
</dl>

<h2 class="cs-section-title">Para conferir por conta própria</h2>

- [Sobre e metodologia](/sobre): as fontes e o cálculo de cada número.
- [Código do projeto](https://github.com/concretesis/poa-legal): os programas que fazem cada etapa.
- <a href="/dbt/" rel="external">Documentação técnica</a>: todas as tabelas e como uma leva à outra.
