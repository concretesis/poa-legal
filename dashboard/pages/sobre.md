---
title: Sobre e metodologia
description: De onde vêm os dados do POA Legal, como cada número é calculado e quais são os limites. Site independente, de código aberto.
og:
  title: "Sobre e metodologia | POA Legal"
sidebar_position: 99
---

<span class="cs-kicker">CS // CONCRETESIS · DOCUMENTAÇÃO METODOLÓGICA</span>

Este painel consolida publicações oficiais da Câmara Municipal de Porto Alegre (CMPA) por meio de um pipeline aberto e reproduzível (Python, DuckDB, dbt-core e Evidence.dev). O tema claro é o padrão, e o escuro fica no menu. Os textos, barras e badges têm caráter estritamente factual e descritivo; cada métrica mantém rastreabilidade até o documento de origem.

Para uma explicação sem termos técnicos, veja [Como funciona](/como-funciona).

## Última coleta por fonte

A coleta é feita uma vez por semana. A data é a do último dia em que a fonte respondeu, mesmo sem publicação nova.

<DataNotice queries={[coleta_por_fonte]} />

```sql coleta_por_fonte
select
  case fonte
    when 'vereadores' then 'Vereadores'
    when 'sessoes' then 'Sessões plenárias'
    when 'efetividade' then 'Faltas e licenças'
    when 'proposicoes' then 'Proposições'
    when 'gastos' then 'Gastos'
    when 'votacoes' then 'Votações'
    else fonte
  end as fonte,
  strftime(data_coleta, '%d/%m/%Y') as data,
  strftime(data_coleta, '%Y-%m-%d') as data_ordem
from cmpa.coleta
order by data_coleta desc, fonte
```

<CsTable
  data={coleta_por_fonte}
  name="coleta_por_fonte"
  caption="Data da última coleta de cada fonte"
  columns={[
    { id: 'fonte', title: 'Fonte', rowHeader: true },
    { id: 'data', title: 'Última coleta', sortBy: 'data_ordem' }
  ]}
/>

## Quando um dado pode divergir

Os dados saem de documentos oficiais e passam por testes automáticos antes de cada publicação. Mesmo assim, um número daqui pode ser diferente do que a Câmara informa. Isso acontece quando:

- a Câmara publica com atraso, corrige ou troca um documento depois da nossa coleta;
- o portal traz um registro errado, repetido ou incompleto. Em dezembro de 2026, a lista oficial de votações repetia linhas, e oito votações ficaram de fora do site até corrigirmos a coleta;
- as fontes não combinam entre si sobre um nome, um partido ou quem está em exercício, e é preciso escolher uma delas;
- o nosso programa lê ou classifica errado um documento.

Se houver diferença, vale o documento oficial. Antes de usar um número em reportagem, trabalho ou denúncia, confira na fonte. Se encontrar um erro, avise pelo contato no fim da página.

## Links do projeto

- **Repositório de código e documentação:** [github.com/concretesis/poa-legal](https://github.com/concretesis/poa-legal)
- **Linhagem e dicionário de dados (`dbt docs`):** <a href="/dbt/" rel="external">Documentação estática do modelo dbt</a>
- **Arquivos Parquet da última execução (`data-latest`):** [Release no GitHub](https://github.com/concretesis/poa-legal/releases/tag/data-latest)

---

## Fontes oficiais utilizadas

| Domínio | Conteúdo coletado |
|---|---|
| [camarapoa.rs.gov.br/vereadores](https://www.camarapoa.rs.gov.br/vereadores) | Listagem de titulares/licenciados e páginas individuais de perfil |
| [camarapoa.rs.gov.br/sessoes_plenarias](https://www.camarapoa.rs.gov.br/sessoes_plenarias) | Metadados das sessões, PDFs de atas e notas taquigráficas (anais), a partir de 2026. De 2025, há só parte das sessões |
| [transparencia.camarapoa.rs.gov.br/vereadores/efetividade](https://transparencia.camarapoa.rs.gov.br/vereadores/efetividade) | Relatórios mensais de efetividade, com faltas, licenças e justificativas desde janeiro de 2025 |
| [votacoes.camarapoa.rs.gov.br/assiduidades](https://votacoes.camarapoa.rs.gov.br/sessoes_plenarias) | Lista de comparecimento das sessões de 2026 (usada só para saber quem estava em exercício) |
| [camarapoa.rs.gov.br/processos](https://www.camarapoa.rs.gov.br/processos) | Busca e ficha completa de proposições legislativas e normas geradas |
| [transparencia.camarapoa.rs.gov.br/gastos/vereadores](https://transparencia.camarapoa.rs.gov.br/gastos/vereadores) | Lançamentos de Quota Básica Mensal (QBM) via `portal-api` |
| [votacoes.camarapoa.rs.gov.br/votacoes](https://votacoes.camarapoa.rs.gov.br/votacoes) | Votações nominais de projetos e emendas desde 01/08/2026 |

---

## Metodologia de cálculo

### 1. Faltas em sessões plenárias
- **Fonte:** os relatórios mensais de efetividade, em que a Câmara registra faltas, licenças e justificativas para calcular os descontos no subsídio. O parser `efetividade_pdf.py` lê as tabelas de titulares, suplentes e sessões realizadas, e recusa o PDF se o total de sessões não fechar ou se houver falta em dia sem sessão.
- **Adendos:** quando a Câmara corrige um mês já publicado, a correção é lançada em `seed_efetividade_adendos.csv` e o registro no site passa a apontar para o PDF do adendo.
- **Uma situação por sessão:** falta, licença, justificativa (inclui representação externa) ou nenhuma ocorrência, nessa ordem de prioridade.
- **Fórmula:** `% de faltas = faltas / (sessões em que exercia o mandato − sessões em licença)`, somando ordinárias e extraordinárias. Sessões solenes não entram, e faltas em comissões aparecem à parte.
- **Falta e comparecimento são coisas diferentes:** até dezembro de 2026 este painel contava como ausência não aparecer na lista de comparecimento. A Câmara apura a falta de outro modo: nas sessões ordinárias vale a presença na Ordem do Dia, e quem estava em reunião ou evento agendado não recebe falta (art. 227 do Regimento). Por isso a lista deixou de ser usada na conta.
- **Resolução de nomes:** variações de grafia e apelidos encontrados em atas, relatórios de efetividade, anais, gabinetes e processos são mapeados na seed `seed_vereador_apelidos.csv` e auditados pelo modelo `int_nomes_nao_resolvidos`.

### 2. Proposições legislativas
- **O que entra:** processos legislativos obtidos via busca em `/processos` com ficha detalhada em `/processos/{id}` (ex.: projetos de lei, indicações, pedidos de informação, requerimentos, moções/proposições indexadas).
- **Autoria vs. coautoria:** a lista de autores na ficha preserva a ordem oficial; o primeiro nome recebe `autor_principal = true` e os demais figuram como coautores (`autor_principal = false`). Em agregações por vereador ou partido, uma proposição em coautoria é contabilizada para cada parlamentar listado.
- **Conversão em lei (`virou_lei`):** identificada a partir dos anexos oficiais na aba *Documentos* da ficha do processo (quando há publicação de `Lei` ou `Lei Complementar`), pois a exportação CSV da CMPA traz a coluna `Lei` em branco.

### 3. Gastos parlamentares (Quota Básica Mensal — QBM)
- **Regime contábil (`debito_qbm`):** os dados da API `portal-api` representam débitos operacionais apropriados na cota mensal de cada gabinete (reprografia, telefonia, almoxarifado, periódicos, correios, TI e indenização de veículo particular), **não** valores orçamentários empenhados ou pagos.
- **Estornos:** débitos entram com valor positivo em `fct_gasto` e são abatidos por eventuais estornos/ajustes da mesma categoria e competência em `mart_gastos_vereador` (`valor_total = valor_bruto - valor_estornos`).
- **Uso da cota (%):** razão entre o total líquido gasto no ano e a soma das cotas mensais (`quota_mes`) dos meses em que o gabinete teve lançamentos registrados.
- **Quilometragem:** é a quantidade informada em cada lançamento de "Indenização por Uso de Veículo Particular". O limite de 1.900 km por mês vem do [art. 25 da Resolução de Mesa e Lideranças 23/2013](https://dopaonlineupload.procempa.com.br/dopaonlineupload/1004_cl_84400_1.pdf). Um lançamento sem quilometragem (Jonas Reis, referente a janeiro de 2025) entra nos gastos, mas não na conta de quilômetros.

### 4. Histórico partidário (SCD Tipo 2)
- Combina os snapshots datados da listagem do site da CMPA com os registros nominais de partido nas falas dos anais (`anais_pdf.py`) em `dim_vereador_partido`.

### 5. Quem está em exercício
- Vale a listagem de vereadores mais recente do site da Câmara. Ela às vezes mantém o titular licenciado entre os titulares, ao lado do suplente. Quando a própria lista diz que alguém está sendo substituído, essa pessoa conta como licenciada.

### 6. E-mails para a Câmara
- A página [Escreva para a Câmara](/escreva) monta o texto no navegador e abre o programa de e-mail de quem escreve. O site não envia a mensagem, não recebe cópia e não guarda o que foi escrito.
- Os endereços dos gabinetes são os publicados nos perfis oficiais. Quando o endereço não é encontrado, a mensagem vai para o e-mail geral, com o nome do gabinete no assunto.

### 7. Contagem de visitas
- O site usa o Cloudflare Web Analytics para saber quantas visitas recebe e quais páginas são lidas. O painel também mostra o país, o tipo de aparelho, o navegador e o site de onde a visita veio.
- A Cloudflare [declara](https://www.cloudflare.com/web-analytics/) que a ferramenta não usa cookies e não identifica quem visita.

---

## Badges e destaques factuais

Os selos e cartões de destaque do painel são calculados automaticamente em SQL a partir dos marts publicados, sem rótulos opinativos:

| Badge | Critério objetivo |
|---|---|
| `NENHUMA FALTA` | Nenhuma falta em sessão no ano, entre quem exercia o mandato em pelo menos metade das sessões. |
| `MAIS FALTAS` | Maior número de faltas em sessões no ano, com o mesmo critério de comparação. |
| `MAIS LEIS SANCIONADAS` | Maior contagem de proposições com `virou_lei = true` no ano de referência (autoria e coautoria). |
| `MAIS PROPOSIÇÕES` | Maior contagem total de proposições protocoladas no ano de referência (autoria e coautoria). |
| `MAIOR TAXA DE CONVERSÃO` | Maior razão `viraram_lei / total_proposicoes` no ano entre parlamentares com ao menos 5 proposições. |
| `MENOR GASTO QBM` | Menor soma líquida positiva (`> 0`) no ano entre vereadores em exercício na listagem atual. |
| `SEM REGISTRO NA COTA` | Vereadores em exercício cujo gabinete não aparece na fonte da cota no ano. Não entram em médias nem no menor gasto. |
| `SEM GASTO QBM` | Vereadores em exercício com gasto `R$ 0,00` informado pela Câmara no ano. |
| `MAIOR GASTO QBM` | Maior soma líquida de QBM no ano entre vereadores em exercício na listagem atual. |
| `TROCA DE PARTIDO` | Mais de uma sigla partidária distinta registrada em `dim_vereador_partido`. |

---

## Limitações conhecidas

1. **O mês corrente demora a aparecer:** o relatório de efetividade sai depois que o mês termina, então as faltas mais recentes só entram quando ele é publicado. Não há relatório de janeiro de 2026.
2. **Coautorias resumidas na ficha HTML:** quando uma proposição possui muitos signatários, o portal pode exibir `"e outros"` / `"e outras"`; esses processos são marcados com `coautoria_resumida = true` em `dim_proposicao` e contabilizam apenas os autores nominalmente listados na ficha HTML.
3. **Ausência de campo fornecedor na API QBM:** a API JSON da QBM não expõe coluna estruturada de fornecedor (campo permanece nulo em `fct_gasto`; detalhes aparecem apenas no texto livre de `descricao` ou `categoria`).
4. **Anomalias conhecidas na origem QBM:** alguns gabinetes/meses possuem estornos duplicados ou sem categoria na `portal-api`; o modelo `mart_gastos_vereador` mantém lado a lado o líquido calculado (`valor_total`) e o agregado informado pelo portal (`gastos_mes_portal`).
5. **Poucos gastos entre agosto e outubro de 2026:** a Câmara publicou 65, 21 e 54 lançamentos nesses meses, contra 141 a 205 por mês entre março e julho. O material de expediente não tem gasto novo desde o início de agosto, e setembro não tem nenhum lançamento antes do dia 23. Em 19/12/2026, consultamos a fonte de novo e os débitos eram os mesmos do site. A fonte não traz o motivo, então a queda não deve ser lida como economia.
