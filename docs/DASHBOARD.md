# Dashboard

Evidence.dev (`@evidence-dev/evidence` v40 + `@evidence-dev/duckdb`) em `dashboard/`, lendo os Parquet de `data/export/` via `dashboard/sources/cmpa/`. Gera site estático publicado no GitHub Pages em `poalegal.concretesis.dev` (e `dbt docs` estático montado em `/dbt/`).

Segue o **Concretesis Design System** (`Light / Monochrome` como padrão — fundo `#F0F0E9`, superfície `#FFFFFF`, texto e acento `#111111`, `Steel #58636A`, `Oxide #A34A35`, `Space Grotesk` + `IBM Plex Mono` — com alternância para `Dark / Signal` via seletor do tema e tokens semânticos centralizados em `dashboard/app.css`).

## Páginas

### `/` Visão geral
- Data da última coleta no topo (fonte `coleta`, gravada por `cmpa export`); `/votacoes` mostra a sua e `/sobre` lista todas as fontes
- Abertura curta em linguagem simples e quatro números principais (vereadores em exercício, sessões no ano, proposições protocoladas, gastos na cota mensal), cada um com link para a fonte (componente `Kpi`, formatos `int`, `brl` e `pct`)
- Destaques do período: cartões factuais em tom neutro, com período explícito e links para o perfil e para a CMPA
- Três seções em forma de pergunta, cada uma com uma resposta calculada a partir dos dados, um gráfico grande e um "como ler" recolhível:
  - **Os vereadores vão às sessões?** Faltas, sessões justificadas e sessões em licença de cada vereador (barras empilhadas, ordenadas por faltas), tabela com os números e lista dos relatórios oficiais usados
  - **O que eles propõem?** Proposições por tipo (nome por extenso) e quantas viraram lei
  - **Quanto os gabinetes gastam, e com quê?** Evolução mensal (sem o mês em curso), gastos por categoria e os 10 gabinetes que mais usaram a cota
- Links para as outras páginas e para os dados abertos

### `/vereadores`
- Mesmo padrão da visão geral: abertura em linguagem simples, períodos considerados e quatro números (vereadores em exercício, percentual de faltas, quantos não tiveram nenhuma, uso médio da cota)
- Seção "Como cada vereador aparece nos registros?" com filtro de situação e a tabela: foto, nome, partido, destaques, situação, faltas, % de faltas, proposições no ano (barra), gasto QBM no ano, uso da cota % (barra) e link para a CMPA
- Ordenável e com busca (inclusive por destaque); "Como ler a tabela" recolhível explica cada coluna
- Seção "Quantos quilômetros cada um declara por mês?": média mensal de quilômetros indenizados por vereador, com o limite de 1.900 km, e tabela com menor, maior, meses no limite e total recebido
- Cabeçalhos curtos (o período vai na legenda da tabela) para a tabela caber sem rolagem lateral no desktop
- Seção "Todos os perfis": índice visível com link para cada perfil publicado, inclusive suplentes e registros históricos

### `/vereadores/[vereador_id]` Perfil
- Resumo citável logo abaixo do nome (`ProfileSummary.svelte`), com link para as fontes e para `/como-funciona`; ver "Dados no HTML"
- Faixa de badges factuais do parlamentar e 3 barras de porcentagem de resumo (faltas, conversão em lei, uso da cota QBM)
- Histórico de partidos (linha do tempo)
- Abaixo de "Situação", as licenças para cargo público e o fim do mandato (`LeaveList.svelte`, textos em `components/leaves.js`), com link para o relatório que informa cada data. O resumo ganha uma frase com os mesmos períodos. O texto da nota nunca aparece: nota sobre saúde fica fora, e a de processo judicial vira só um link para o PDF
- Com licença em aberto, a situação diz "segundo a listagem atual da Câmara", porque a listagem e o relatório podem divergir
- Faltas, justificativas e licenças mês a mês (barras empilhadas) e todos os registros, com link para o PDF
- Proposições por tipo e quantas viraram lei (gráfico empilhado + tabela com barra de conversão)
- Gastos por categoria e evolução mensal (gráficos + detalhamento com links para a API oficial)
- Quilômetros indenizados mês a mês, com a linha do limite
- Lista das últimas proposições com link para a CMPA

### `/votacoes`
- Votações nominais de projetos e emendas desde 01/08/2026, no padrão de perguntas da visão geral, com quatro números (votações, aprovadas, rejeitadas, participação). Votações de veto são contadas à parte, e as anuladas saem em `sources/cmpa/dim_votacao.sql`
- "O que foi votado, e o que passou?": votações por mês e resultado, e tabela de todas as votações com link para o portal
- "Como cada vereador votou?": barras 100% por vereador (sim, não, abstenção, sem voto) e tabela com participação e votos do lado vencedor
- "Quais votações dividiram mais o plenário?": as dez com menor diferença entre sim e não
- Meses rotulados em pt-BR no SQL (o formato `mmm` do Evidence sai em inglês) e número SEI removido do início das ementas

### `/escreva` Escreva para a Câmara
- A pessoa escolhe assunto e destinatário, edita o modelo e abre o próprio e-mail (`mailto:`) ou copia o texto. O site não envia nem guarda nada
- Seis assuntos: problema no bairro, proposta, voto em votação, faltas, gastos e quilometragem, e reclamação (Ouvidoria)
- Contexto pelo endereço (`?assunto=&vereador=&proposicao=&votacao=&gasto=veiculo`), usado pelos botões do perfil e pelas tabelas de proposições e votações. O endereço nunca recebe texto nem destinatário livres
- Um destinatário por mensagem. Gabinete sem e-mail publicado vai para o e-mail geral, com o nome do gabinete no assunto
- Modelos em `components/emailTemplates.js`, testados em `tests/emailTemplates.test.js` (`npm run test:unit`). Os textos perguntam, citam dado e fonte, e não acusam

### `/partidos`
- Percentual de faltas, produção legislativa e gasto QBM por partido (todos em cor uniforme neutra `Steel`)
- Tabela consolidada com barras inline e trocas de partido na legislatura

### `/como-funciona`

- Explicação para leigos do caminho dos dados, em cinco etapas (`Step.svelte`), com glossário no fim
- Os exemplos são reais: justificativas de Karen Santos no relatório de novembro de 2026 (linhas lidas de `fct_efetividade`), grafias de Tanise Sabino em quatro fontes e o adendo de agosto de 2025
- Textos fixos a revisar se o processo mudar: coleta semanal, um pedido por segundo e "mais de 400 testes"

### `/sobre`
- Metodologia: como as faltas são contadas, o que conta como proposição, critérios objetivos dos badges factuais, contabilização QBM e limitações conhecidas
- Link para o repositório, para o `dbt docs` e para os Parquet da release

## Prévia do link (WhatsApp, redes sociais, Google)

- Cada página declara `description` e `og.title` no frontmatter; o perfil usa `components/PageMeta.svelte`, com o nome do vereador. O teste `tests/pageMeta.test.js` cobra isso de toda página nova.
- Os textos dizem que o site é independente: o título não pode parecer o de um site oficial da Câmara.
- Imagem, endereço e nome do site ficam em `pages/+layout.svelte`. O domínio está em `components/site.js` (`SITE_ORIGIN`); mude lá e em Settings > Pages ao trocar de endereço.
- Imagem: `static/og.png` (1200x630), gerada a partir de `brand/og.html`. Para refazer, na pasta `dashboard/`:

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --hide-scrollbars --window-size=1200,630 --virtual-time-budget=8000 --screenshot="$PWD/static/og.png" "file://${PWD// /%20}/brand/og.html"
```

## Buscadores (Google, Bing)

- `npm run build` termina com `scripts/seo.mjs`, que ajusta o HTML gerado e cria `sitemap.xml` e `robots.txt`. Página nova entra no sitemap sozinha; `explore`, `settings`, `api` e `dbt` ficam de fora.
- O script marca o HTML como `pt-BR` (o modelo do Evidence é fixo em inglês) e usa o `og.title` no `<title>`; o `title` do frontmatter continua curto, para o menu e o topo da página. O layout repete o título no navegador.
- `static/llms.txt` resume o site para assistentes de IA e é copiado para a raiz no build. O texto é fixo: revise ao mudar fontes, período coberto, frequência da coleta ou endereço das páginas.
- Se o Evidence mudar o modelo de HTML, o build para com um erro `seo:`. Ajuste o script e `tests/seo.test.js`.
- Endereço canônico e dados estruturados ficam em `pages/+layout.svelte` e `components/site.js`. O `/dbt/` recebe `noindex` no `pipeline.yml`.

## Visitas (Cloudflare Web Analytics)

- `scripts/seo.mjs` põe o contador no fim de cada página pública no `npm run build`. Não entra no `npm run dev` nem no `/dbt/`.
- O token fica em `CF_ANALYTICS_TOKEN`, em `components/site.js`. É público, não é segredo. Vazio, o contador não entra.
- O site é servido direto pelo GitHub Pages (o Cloudflare só faz o DNS), por isso a instalação automática do Cloudflare não funciona aqui: é preciso o script no HTML.
- Os números ficam no painel do Cloudflare, em Web Analytics.

## Dados no HTML (buscadores e robôs sem JavaScript)

- **Tabelas:** use sempre `components/CsTable.svelte`, nunca o `DataTable` do Evidence. No build, o `DataTable` monta as linhas antes de conhecer as colunas e publica a tabela vazia. O `CsTable` recebe as colunas prontas e põe todas as linhas no HTML, com `<caption>`, `<thead>` e `<th scope>`. Formato, busca, ordem e CSV ficam em `components/tableData.js`.
- **Tabelas longas:** `limit={15}` mostra as primeiras linhas e o botão "Mostrar todas". As outras já estão no HTML, e sem JavaScript aparecem todas.
- **Recolhíveis:** use `<details class="cs-howto cs-howto--wide">`. O `<Details>` do Evidence só gera o conteúdo depois do clique.
- **Gráficos:** o Evidence só os desenha no navegador. Todo gráfico precisa ter os mesmos números em um `CsTable` da página e, logo abaixo, um `<ChartNote data={consulta} table="nome" label="tabela com ..." />`: a legenda visível que leva à tabela. `scripts/seo.mjs` tira do HTML o "Loading..." oculto do Evidence.
- **Reais nos gráficos:** use `yFmt="brl2"`, que mostra o valor exato no balão, e `axisBRL` (`components/ptBRNumbers.js`) no eixo. Não use `brl0k`: gasto abaixo de R$ 500 aparece como "R$ 0k".
- **Datas nos gráficos:** `installPtBRNumbers` também corrige as datas do `ssf`, que no fuso do Brasil mostravam o mês anterior no balão.
- **Zero e "Sem registro" na cota:** R$ 0,00 só aparece quando a Câmara informa zero no ano inteiro (`sources/cmpa/gasto_zero.sql`, a partir de `mart_cota_vereador`). Gabinete que não está na fonte aparece como "Sem registro" na tabela, no CSV, nos cartões e no selo. Nenhum dos dois entra no uso médio nem no menor gasto. Use `empty: 'Sem registro'` na coluna e não aplique `coalesce(..., 0)` ao gasto.
- **Faltas sem sessão:** o período das faltas só conta meses com `sessoes_periodo > 0`. Em `/vereadores`, quem não tem sessão devida no ano aparece como "Sem registro", não com 0 falta.
- **Perfil incompleto:** `profileData()` só devolve dados com as duas consultas carregadas, sem erro, do mesmo vereador e com nome e data de coleta. Até lá, a página mostra um aviso no lugar do conteúdo.
- **Falha no carregamento:** cada página tem um único `<DataNotice queries={[...]} />`, com todas as consultas que mostra. O que depende de uma consulta some só enquanto ela falha: gráfico, frase calculada e recolhível ficam em `<WhenLoaded queries={[...]}>`; `Kpi` e `HighlightCard` recebem `query` e mantêm o rótulo e o link da fonte; trecho de legenda ou título usa ``fill`, de ${inicio} a ${fim}` ``, que some inteiro se faltar um valor (`components/queryState.js`). `CsTable` e `ChartNote` já fazem isso. `tests/dataNotice.test.js` reprova consulta fora do aviso, valor solto no texto e gráfico sem proteção.
- **CSV:** UTF-8 com BOM, separado por vírgula, decimal com ponto, dinheiro com 2 casas e porcentagem de 0 a 1.
- **Resumo, título e descrição do perfil:** `components/profileSummary.js`, a partir da consulta `vereador_kpis`, a mesma dos cartões. A base das faltas é `sessoes_devidas` (ordinárias e extraordinárias no exercício do mandato, sem licenças). Quando há licença, o resumo diz o total de sessões do mandato e quantas foram descontadas. Cada dado leva o seu período. Sem dado, a frase não aparece, e o cartão mostra "Sem registro".
- **Verificação:** `npm run build` termina com `scripts/check-html.mjs` e falha, também no `pipeline.yml`, se um perfil não tiver resumo ou link em `/vereadores`, se uma tabela sair vazia ou ausente, se houver "Loading...", `undefined`, `NaN` ou `null` no texto, ou `title` e `description` repetidos. Também falha com `Infinity`, `Invalid Date` ou `[object Object]` no texto, tabela escondida, resumo sem o nome do título, coluna só com travessão (use `empty` para ausência esperada), número de linhas diferente da consulta (`data-rows`), célula vazia, gráfico sem legenda ou legenda para tabela que não está na página. O HTML é lido com `parse5` (já vinha com o Evidence), porque expressões regulares deixavam passar entidades, comentários e células vazias. Tabela nova: inclua o nome em `REQUIRED_TABLES` ou `PROFILE_TABLES`. Limite conhecido, em `ROADMAP.md`: o aviso de "sem registros" é aceito no lugar de uma tabela de perfil mesmo quando há dados.

## Regras

- Todo número clicável leva à fonte (URL da ata, do processo ou da transparência)
- Mostrar sempre o período considerado (calculado dinamicamente a partir das datas disponíveis em cada mart). As faltas vão até o último relatório de efetividade publicado; nunca completar o mês corrente com a lista de comparecimento
- Não fazer juízo de valor nos textos: os badges e destaques são estritamente factuais e ligados ao critério matemático
- Partidos com cor uniforme neutra (`Steel`) para evitar associação visual partidária
- Cartões de destaque sempre em tom neutro: nada de Oxide ou Signal para indicar pessoa "boa" ou "ruim"
- Comparações de faltas só entre quem exercia o mandato em pelo menos metade das sessões do ano. O resumo anual fica em `sources/cmpa/efetividade_ano.sql` e é usado por todas as páginas
- Números no padrão pt-BR (`R$ 12.744,98`, `92,1%`): `components/ptBRNumbers.js` adapta a formatação do Evidence (biblioteca `ssf`); conferir ao atualizar o Evidence
- Trilha própria (`Trail.svelte`, nomes em `components/breadcrumbs.js`) no lugar da do Evidence, que escreve "Home" e perde acentos; página nova no menu precisa entrar em `PAGE_NAMES`
- Decimais montados com `printf` no SQL precisam trocar ponto por vírgula (há teste em `tests/breadcrumbs.test.js`)
- "Encontrou um erro neste site?" no fim de todas as páginas (`ReportError.svelte`); o e-mail público fica em `CONTACT_EMAIL`, em `components/site.js`
- Menu lateral ordenado por `sidebar_position` (Vereadores 1, Partidos 2, Votações 3, Escreva 4, Como funciona 98, Sobre 99); perfis individuais ficam fora do menu (`sidebar_link: false`) e "Como funciona" e "Sobre e metodologia" aparecem no fim, menores e separado por uma linha (`app.css`)
- Troca de página com crossfade nativo (View Transitions API, `onNavigate` no layout), desligado com `prefers-reduced-motion`
