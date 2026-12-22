# Fontes de dados

Site oficial: https://www.camarapoa.rs.gov.br

> **Status:** **Fase 1 concluída** (dezembro/2026). Todas as fontes foram verificadas em navegador real e via coleta controlada (`<= 1 req/s`), com `robots.txt` checado e fixtures reais salvas em `tests/fixtures/`. Nenhuma das fontes mapeadas exige login ou apresenta CAPTCHA.

## Verificação de `robots.txt`

| Domínio | Status HTTP | Política observada |
|---|---|---|
| `https://www.camarapoa.rs.gov.br/robots.txt` | `200` (`text/plain`) | Permissivo (linhas `Disallow: /` comentadas). |
| `https://transparencia.camarapoa.rs.gov.br/robots.txt` | `200` (`text/plain`) | `Disallow: /remuneracoes`, `/remuneracoes*/`, `/pessoas`, `/pessoas*/`. Rotas `/gastos` e `/vereadores` liberadas. |
| `https://portal-api.camarapoa.rs.gov.br/robots.txt` | `404` | Sem arquivo `robots.txt`. |
| `https://votacoes.camarapoa.rs.gov.br/robots.txt` | `200` (`text/plain`) | Permissivo (linhas `Disallow: /` comentadas). |

## Padrões de URL observados

| Portal / Padrão | O que é | Exemplo real verificado |
|---|---|---|
| `www`: `/vereadores` | Lista de vereadores em exercício e em licença (filtro por partido `?partido={id}`) | `/vereadores?partido=8` |
| `www`: `/vereadores/{slug}` ou `/vereadores/{slug}-{uuid}` | Página individual de vereador | `/vereadores/aldacir-oliboni` |
| `www`: `/sessoes_plenarias` | Listagem paginada de sessões plenárias (`/antigas` para 1986–2016) | `/sessoes_plenarias?page=2` |
| `www`: `/sessoes_plenarias/{sessao_id}` | Detalhe da sessão com aba de documentos (`Atas`, `Pronunciamentos`, `Anais`) | `/sessoes_plenarias/84705` |
| `www`: `/draco/sessoes_plenarias/{sessao_id}/{timestamp}.pdf` | PDFs de atas, registros de pronunciamentos e anais | `/draco/sessoes_plenarias/84398/1742222446.pdf` |
| `www`: `/projetos` e `/processos` | Busca idêntica de proposições/processos (Rails UJS XHR) | `/processos?tipo=PLL&busca=2025` |
| `www`: `/projetos.csv` (`.xls`, `.pdf`) | Exportação tabular da busca de proposições | `/projetos.csv?tipo=PLL&andamento=todos&busca=2025` |
| `www`: `/processos/{id}` | Página de detalhe de um processo legislativo e seus anexos | `/processos/140499` |
| `transparencia`: `/gastos/vereadores` | Consulta mensal de extrato QBM por gabinete (consome `portal-api`) | `/gastos/vereadores` |
| `transparencia`: `/gastos/comparativos/vereadores/acessar` | Comparativo agregado por período (`POST /gastos/comparativos/vereadores`) | `/gastos/comparativos/vereadores/acessar` |
| `portal-api`: `/v1/lancamentos/setores.json` | Lista de setores/gabinetes ativos no mês (`tipos[]=GAB&tipos[]=PEN&mes=M/YYYY`) | `/v1/lancamentos/setores.json?tipos[]=GAB&tipos[]=PEN&mes=11/2026` |
| `portal-api`: `/v1/lancamentos.json` | Lançamentos granulares de QBM por setor e mês | `/v1/lancamentos.json?mes=11/2026&setor_id=23&agregadores=true` |
| `votacoes`: `/votacoes` | Listagem paginada de votações (`?filtro=todas\|nominais\|simbolicas`) | `/votacoes?filtro=nominais&page=1` |
| `votacoes`: `/votacoes/{id}` | Detalhe da votação e votos nominais por vereador | `/votacoes/18987` |
| `votacoes`: `/votacoes/por_votacao.csv?votacao_id={id}` | Exportação CSV dos votos individuais de uma votação | `/votacoes/por_votacao.csv?votacao_id=18987` |
| `votacoes`: `/assiduidades?sessao_plenaria_id={sessao_id}` | Relatório web de presença da sessão (referenciado nas atas de 2026) | `/assiduidades?sessao_plenaria_id=84705` |

---

## Fonte 1: Vereadores

- **Listagem:** `https://www.camarapoa.rs.gov.br/vereadores`
- **Detalhe:** `https://www.camarapoa.rs.gov.br/vereadores/{slug}` ou `/vereadores/{slug}-{uuid}`
- **Formato:** HTML (`text/html; charset=utf-8`)
- **Filtros e paginação:**
  - Filtro por partido via links na barra lateral (`aside ul.ui.two.column.grid li.column > a`): `?partido={id}` (ex.: `8` = PT, `12` = PSOL, `22` = PL, `3` = MDB).
  - Não há paginação nem filtros de legislatura ou situação em HTML (`/legislatura` oferece apenas o PDF `/draco/legislatura/15/1796256145.pdf`).
  - A listagem exibe dois blocos na mesma página: 35 em exercício (`ul#titulares`) e os licenciados (`ul#suplentes`, 3 na coleta).
- **Seletores CSS:**
  - **Listagem:**
    - Em exercício: `ul#titulares.ui.five.column.doubling.grid > li.column.vereador`
    - Em licença: `ul#suplentes.ui.five.column.doubling.grid > li.column.vereador`
    - Link do perfil: `li.column.vereador > a` (`href="/vereadores/{slug}"`; **atenção:** suplentes sem página cadastrada usam `href="#"`, ex.: `Jane Pilar (PT)`)
    - Foto: `li.column.vereador > a > img.ui.image` (`src`)
    - Nome parlamentar + sigla: `li.column.vereador > a > h2` (ex.: `Aldacir Oliboni (PT)`)
    - Badge de substituição: `li.column.vereador > a > span.ui.basic.red.label` (ex.: `Substituindo Rafael Fleck`)
  - **Perfil individual (`div.ui.container.basic.segment > article`):**
    - Cabeçalho (`Nome (SIGLA)`): `header > h1.ui.header`
    - Abas: `div.ui.top.attached.tabular.menu > a.item[data-tab="aba-perfil" | "aba-projetos" | "aba-noticias"]` (`aba-projetos` carrega via JS sob demanda)
    - Foto: `div[data-tab="aba-perfil"] img.ui.left.floated.image` (`src`)
    - Metadados estruturados (`dl.dados` com pares `<dt>`/`<dd>`): `Nome:` (nome civil), `Partido:` (nome por extenso), `Email:` (`dd > a[href^="mailto:"]`), `Telefones:`, `Redes Sociais:` (estes dois últimos podem vir vazios)
    - Biografia: `div[data-tab="aba-perfil"] div.ui.basic.segment p`
- **Observações e lacunas no DOM:** `Situação`, `Gabinete` e `Legislaturas` não existem como campos estruturados em `dl.dados` do perfil (a situação vem da listagem `#titulares`/`#suplentes` + badge; o gabinete existe em `portal-api` `setores.json`). Suplentes assumem e saem ao longo do mandato — manter snapshots datados.
- **Canais gerais usados em `/escreva`:** `camara@camarapoa.rs.gov.br` ([Contatos](https://www.camarapoa.rs.gov.br/institucional/contato)) e `ouvidoria@camarapoa.rs.gov.br` ([Ouvidoria](https://transparencia.camarapoa.rs.gov.br/ouvidoria)), conferidos em 19/12/2026. São fixos em `dashboard/components/emailTemplates.js`; os dos gabinetes vêm da coleta.
- **Fixtures (`tests/fixtures/vereadores/`):**
  - `listagem.html`
  - `perfil_aldacir_oliboni.html` (titular)
  - `perfil_idenir_cecchim.html` (suplente em exercício com UUID na URL)
  - `perfil_giovani_culau_e_coletivo.html` (mandato coletivo)
  - `perfil_comandante_nadia.html` (outra bancada, campos de telefone vazios)

---

## Fonte 2: Sessões plenárias (atas e anais)

- **Listagem:** `https://www.camarapoa.rs.gov.br/sessoes_plenarias` (histórico 1986–2016 em `/sessoes_plenarias/antigas`, acordeão por ano)
- **Detalhe da sessão:** `https://www.camarapoa.rs.gov.br/sessoes_plenarias/{sessao_id}`
- **PDFs:** `https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/{sessao_id}/{timestamp}.pdf`
- **Formato:** HTML na listagem/detalhe; PDF com camada de texto extraível via `pdfplumber` (sem `\ufffd` nas amostras verificadas, mas manter normalização `NFC` para eventuais acentos/hifenizações).
- **Filtros e paginação:**
  - Busca por data exata: `?data=DD%2FMM%2FYYYY` (`input#data[name="data"]`). Não há filtros de ano, tipo ou legislatura.
  - Paginação: `?page={N}` em `div.ui.pagination.secondary.small.menu`, **5 registros por página**, total exibido em `p#status-pagina` (`3151` sessões na coleta).
- **Seletores CSS:**
  - **Listagem:**
    - Container: `div.lista > section.ui.relaxed.divided.items > article.item`
    - Metadados (`4` `<dd>` em ordem): `article.item div.description > dl > dd` -> `[0]` sessão (ex.: `52ª Sessão Extraordinária`), `[1]` sessão legislativa, `[2]` legislatura, `[3]` data e horário (`Quarta-feira, 16/12/2026 18:49`)
    - Link para detalhe: `article.item div.extra > a.ui.button` (`href="/sessoes_plenarias/{sessao_id}"`)
  - **Detalhe (`/sessoes_plenarias/{sessao_id}`):**
    - Título: `h1.ui.header`
    - Aba de documentos: `div.ui.bottom.attached.tab.segment[data-tab="aba-docs"]`, com três seções `h2.ui.header` na ordem: **`Atas`**, **`Registros de Pronunciamentos`**, **`Anais`**. Cada seção populada contém `ul.no-bullet.list > li > a[href*="/draco/sessoes_plenarias/"]` (ou `p.lista-vazia` em sessões muito recentes ainda sem ata/anais publicados).
- **Padrões de texto nos PDFs e mudanças entre anos:**
  - **Ata — Layout 2021–2024 (XVIII Legislatura):**
    - Cabeçalho fixo institucional (`Av. Loureiro da Silva, 255...`, `Telefone: @3220-4100@...`) seguido de título em maiúsculas em múltiplas linhas:
      `ATA DA <ORDINAL> SESSÃO <TIPO> DA <ORDINAL> SESSÃO LEGISLATIVA <TIPO> DA <ORDINAL> LEGISLATURA, EM <D>-<M>-<AAAA>.` (ex.: `EM 19-5-2021.` e `EM 18-12-2024.`).
    - Bloco de chamada no 1º parágrafo: `na qual registraram presença <Nome1>, <Nome2>, ... e <NomeN>.` seguido posteriormente por `Ainda, durante a [sS]essão, registraram presença <NomeA>, ... e <NomeZ>.`
    - **Caso especial — Ata Declaratória** (observado em `13-5-2024`, enchentes): começa com `ATA DECLARATÓRIA DA ...` e informa que `deixou de se reunir a Câmara Municipal de Porto Alegre` (sem lista de chamada; não gerar faltas para a data).
  - **Ata — Layout 2026 (XIX Legislatura, SEI):**
    - Novo formato sem o cabeçalho `@3220-4100@` e sem lista nominal de chamada no texto:
      `Ata da <N>ª Sessão <Tipo> da <N>ª Sessão Legislativa <Tipo> da <ROMANO> Legislatura. No dia <D> de <mês> de <AAAA>,` e `Às <HH>h<MM>, com <N> presentes em segunda chamada...`
    - No rodapé da pág. 2 traz o link explícito para a presença nominal: `Relatórios de presença: https://votacoes.camarapoa.rs.gov.br/assiduidades?sessao_plenaria_id={sessao_id}`. Atenção: em alguns PDFs há erro de digitação do link impresso (ex.: sessão `84715` imprimiu `sessao_plenaria_id=8471` -> HTTP 404, enquanto o ID real `84715` retorna HTTP 200); por isso o coletor constrói a URL canônica diretamente com o `sessao_id` da sessão.
    - A pág. 3 traz anexo tabular `Proposições Apresentadas à Mesa` (`SEI | Processo | Tipo | Número | Autor(es) | Ementa`).
  - **Portal de Assiduidade (`votacoes`: `/assiduidades?sessao_plenaria_id={sessao_id}`):**
    - Exige header `Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8` (mesmo comportamento Rails do subdomínio `votacoes`).
    - Cabeçalho da sessão: `div.ui.small.header` (ex.: `82ª Sessão ordinaria, de 14/12/2026 - Registros de presença e comparecimento`).
    - Timestamp volátil gerado por requisição: `div.titulo_votacao` traz `Relatório de Comparecimento (gerado em DD/MM/YYYY HHhMMminSSs)` — normalizado antes do `content_hash` para evitar duplicatas em rechecagens.
    - Tabela de comparecimento: dentro de `div.ui.list > div.item`, selecionar exclusivamente o bloco cujo `div.titulo_votacao` inicia com `"Relatório de Comparecimento"` (algumas sessões exibem blocos extras de votações nominais ou `"CHAMADA..."` antes do relatório na mesma página, o que misturaria votos `Sim`/`Não` ou duplicaria presenças) e extrair `table.votacao tbody tr` com 3 `td`: `[0]` Vereador (há grafias com espaço à direita, ex.: `"Jonas Reis "`), `[1]` Partido e `[2]` Situação (`"Presente"` ou `"Ausente"`).
    - **Peculiaridades reais observadas (2026):**
      - Em sessões declaratórias/solenes (ex.: `84667`, `84650`), `table.votacao tbody` vem vazio (`0` linhas).
      - Em sessões sem sincronização do painel eletrônico (ex.: `84683`, `84732`, `84744`, `84821`), o portal lista todos os 34–37 vereadores como `Ausente` (`0` presentes), embora a ata em PDF registre quórum e falas; a camada dbt ignora sessões do portal com `0` presentes.
      - Vereadores licenciados podem continuar listados como `Ausente` na tabela enquanto seus suplentes constam como `Presente` (ex.: `84818` lista 37 linhas com `Comandante Nádia` e `Marcelo Bernardi` ausentes e `Matheus Xavier` presente); o modelo `int_presenca_completa` cruza com `int_vereadores_em_exercicio` para não atribuir faltas a licenciados.
      - Sessões recentes (out–dez/2026) ainda sem PDF de ata assinado no SEI já possuem registros de presença disponíveis em `/assiduidades`.
  - **Anais (notas taquigráficas, 2021–2026):**
    - Início com o texto da ata seguido das falas transcritas.
    - Falas de parlamentares ocorrem tanto em **CAIXA ALTA** quanto em **Title Case** (apartes/requerimentos), às vezes com sufixo entre parênteses ou horário antes de `:`:
      - `PRESIDENTE MÁRCIO BINS ELY (PDT):`
      - `PRESIDENTE MÁRCIO BINS ELY (PDT) – às 15h34min):`
      - `VEREADORA BRUNA RODRIGUES (PCdoB):`
      - `Vereador Jonas Reis (PT) (Requerimento):`
      - `VEREADOR GIOVANI CULAU E COLETIVO (PCdoB):`
    - Siglas partidárias observadas incluem letras minúsculas e nomes inteiros: `PCdoB`, `Cidadania`, `SOLIDARIEDADE`, `REPUBLICANOS`, `PODE`, `NOVO`, `PSOL`, `MDB`, `PT`, `PL`, `PP`, `PSD`, `PSDB`, `PDT`, `PSL`, `PSB`, `REP`, `SD`.
    - Falas de não vereadores (ex.: `SR. LUIZ AFONSO DE MELO PERES (Diretor Legislativo):`, `SRA. FERNANDA MAINIERI MENDES:`) devem ser filtradas pelo prefixo (`VEREADOR`, `VEREADORA`, `PRESIDENTE`). Há eventuais erros taquigráficos de partido (ex.: `PRESIDENTE MAURO PINHEIRO (PT)` e `(PP)` na mesma sessão de 2024).
- **Fixtures (`tests/fixtures/sessoes/`):**
  - `listagem_page1.html`, `detalhe_83461_2021.html`, `detalhe_84705_2026.html`
  - `ata_83461_2021.pdf`, `ata_84176_2024.pdf` (declaratória), `ata_84398_2024.pdf`, `ata_84705_2026.pdf` (novo layout XIX Leg.)
  - `anais_83461_2021.pdf`, `anais_84176_2024.pdf`, `anais_84398_2024.pdf`, `anais_84705_2026.pdf`
  - `assiduidade_84620_2026.html`, `assiduidade_84705_2026.html`, `assiduidade_84818_2026.html`, `assiduidade_84638_2026.html` (múltiplos blocos `div.item` com `CHAMADA` + `Relatório de Comparecimento`), `assiduidade_84667_2026.html` (tabela vazia), `assiduidade_84744_2026.html` (0 presentes)

---

## Fonte 3: Proposições / processos

- **Busca:** `https://www.camarapoa.rs.gov.br/projetos` e `https://www.camarapoa.rs.gov.br/processos` (interfaces idênticas)
- **Exportação em massa:** `https://www.camarapoa.rs.gov.br/projetos.csv` (também `.xls` e `.pdf`) com os mesmos parâmetros de query
- **Detalhe:** `https://www.camarapoa.rs.gov.br/processos/{processo_id}`
- **Formato:** HTML na ficha do processo; JavaScript Rails UJS (`Accept: text/javascript` + `X-Requested-With: XMLHttpRequest`) na busca paginada `/processos?...`; CSV UTF-8 delimitado por vírgula em `/projetos.csv?...`.
- **Filtros, paginação e comportamento HTTP:**
  - **Pegadinha da busca:** `GET /processos?...` com `Accept: text/html` apenas pré-preenche os campos do formulário e retorna 0 resultados no HTML inicial. Para obter os resultados da busca diretamente, é preciso enviar `Accept: text/javascript` e `X-Requested-With: XMLHttpRequest` (o JS retornado substitui `.view`) **ou** baixar `/projetos.csv?...` diretamente (HTTP 200 sem sessão prévia).
  - **Parâmetros:** `busca` (texto/número/ano), `tipo` (`EXEC`, `IND`, `PA`, `PDL`, `PELO`, `PI`, `PLCE`, `PLCL`, `PLE`, `PLL`, `PP`, `PR`, `REQ`, `VC`), `autor`, `andamento` (`todos`, `em_tramitacao`, `aprovados_em`), `aprovados_em` (`2016`..`2026`), além de facetas laterais (`situacao`, `ultima_tramitacao`).
  - **Paginação:** `?page={N}` em `div.ui.pagination.secondary.small.menu`, **20 resultados por página**, total em `p#status-pagina`.
- **Seletores CSS e formato CSV:**
  - **Listagem (dentro do HTML injetado pelo XHR):**
    - `div.lista > section.ui.relaxed.items > article.item`
    - Título/link: `h2.header > a` (`href="/processos/{id}"`)
    - Ementa: `div.description > p`
    - Última tramitação: `div.meta > time` e `div.meta > span.ui.small.horizontal.left.pointing.label`
  - **CSV (`/projetos.csv`):**
    - Cabeçalho (11 colunas, UTF-8, separador `,`): `Número,Ano,Tipo,Matéria,Ementa,Dt. Tramitação,Setor,Autores,Situação,Veto,Lei`
  - **Detalhe (`/processos/{id}`, dentro de `div.ui.container.basic.segment`):**
    - Número do processo: `h1.ui.header` (ex.: `Processo 00725/24`)
    - Proposição e Ementa: `h2.ui.header` contém o texto da proposição (ex.: `PROC. Nº 00725/24 - PLL 372/24`) e um filho `p.ui.sub.header` com a ementa (extrair o texto direto de `h2.ui.header` excluindo `p.ui.sub.header`).
    - Abas: `div.ui.top.attached.tabular.menu > a.item[data-tab="dados" | "documentos" | "votacoes" | "tramitacoes"]`
    - Metadados (`div[data-tab="dados"] > dl.dados` `<dt>`/`<dd>`): `Processo:`, `Data da Abertura:`, `Autores`, `Situação:`, `Situação Plenária:`, `Localização Atual:`, `Última Tramitação:`
    - Documentos (`div[data-tab="documentos"] a[href*="/draco/"]`): inclui o texto inicial, emendas, pareceres, redação final e, quando sancionada, a norma final (ex.: `Lei nº 14.173/25` -> `/draco/processos/140499/Lei_14173.pdf`).
    - Votações (`div[data-tab="votacoes"] table#votacoes tbody tr.votacao`): links para `https://votacoes.camarapoa.rs.gov.br/votacoes/{id}`.
    - Tramitação (`div[data-tab="tramitacoes"] table[summary="Tramitações do Processo"] tbody tr`): colunas `Setor`, `Chegada`, `Saída`, `Situação`.
- **Cuidados:**
  - Número da proposição (`PLL 372/24`) é diferente do número do processo (`00725/24`).
  - A listagem `ultima_tramitacao={YYYY}` é ordenada por `processo_id DESC` (não estritamente por data da última tramitação decrescente); além disso, a página HTML injetada traz uma barra lateral *"10 Projetos Mais Acessados"* (`div.four.wide.column`), exigindo o seletor estrito `div.lista > section.ui.relaxed.items > article.item` para não misturar itens na paginação.
  - A coluna `Lei` do `/projetos.csv` vem vazia mesmo em projetos sancionados; a informação de conversão em norma (`Lei nº ...`, `Lei Complementar nº ...`) aparece apenas na aba `documentos` do detalhe HTML `/processos/{id}`.
  - A busca por `autor=` no portal é sensível à acentuação/grafia exata cadastrada no processo (ex.: `"Erick Denil"` vs `"Erick Dênil"` retornam conjuntos disjuntos).
  - Coautorias extensas aparecem no detalhe HTML resumidas como `"Ver. Giovani Culau e Coletivo e outros"` (detalhamento de coautores pode requerer o PDF inicial da proposição ou tabela anexa da ata).
- **Fixtures (`tests/fixtures/proposicoes/`):**
  - `busca_xhr_pll_2025.js`
  - `busca_projetos_pll_2025.csv`
  - `processo_138084_2022.html` (Indicação, 2022)
  - `processo_140543_2024.html` (Requerimento com 2 votações, 2024)
  - `processo_140499_2024_lei.html` (PLL convertido na Lei nº 14.173/25, 2024)
  - `processo_141242_2025.html` (PLL com coautoria `"e outros"`, emenda e pareceres, 2025)
  - `processo_141812_2025_coautoria.html` (PLL com coautoria explícita `Ver.ª Grazi Oliveira e Ver.ª Atena Roveda`, 2025)
  - `processo_141996_2025_lc.html` (PLCE convertido na Lei Complementar nº 1.063/25, 2025)

---

## Fonte 4: Gastos parlamentares

- **Portais:** `https://transparencia.camarapoa.rs.gov.br` (interface web) e `https://portal-api.camarapoa.rs.gov.br/v1/` (API JSON consumida pela interface). Acesso público, sem login.
- **Decisão de formato (Fase 1):**
  - **Fonte primária: JSON via API `portal-api.camarapoa.rs.gov.br/v1/`** (`lancamentos/setores.json` + `lancamentos.json`), porque entrega dados estruturados e granulares por lançamento, categoria, quantidade (incluindo quilômetros da *Indenização por Uso de Veículo Particular*) e mês, sem raspagem de HTML nem dependência de sessão, com histórico consistente desde 2010.
  - **Fonte secundária para conferência/validação (Fase 5):** página comparativa `https://transparencia.camarapoa.rs.gov.br/gastos/comparativos/vereadores/acessar` (`POST /gastos/comparativos/vereadores`), usada para bater os totais mensais por gabinete/categoria.
- **Endpoints da API JSON:**
  1. **Setores/gabinetes ativos no mês:**
     `GET https://portal-api.camarapoa.rs.gov.br/v1/lancamentos/setores.json?tipos[]=GAB&tipos[]=PEN&mes={mes}/{ano}`
     - Retorna `{"setores": [{"id": 23, "nome": "Gab. Ver(a). Aldacir Oliboni", "tipo": "GAB"}, ...]}`.
  2. **Extrato mensal de QBM por setor:**
     `GET https://portal-api.camarapoa.rs.gov.br/v1/lancamentos.json?mes={mes}/{ano}&setor_id={setor_id}&agregadores=true`
     - Chaves no topo: `creditos` (quota mensal em string decimal, ex.: `"13903.32"`), `gastos` (`"2393.86"`), `economia` (`"11509.46"`), `servicos` (`[{"servico", "total"}]`), `ultimos_meses` (`[{"mes", "total"}]`), `lancamentos` (lista completa do mês, sem paginação).
     - Chaves de cada item em `lancamentos`: `id`, `valor` (string decimal assinada — despesas são **negativas**, ex.: `"-1496.31"`), `descricao`, `quantidade` (int ou `null`, ex.: `754` kms na indenização veicular, `600` em cópias), `created_at` / `updated_at` (ISO 8601), `setor` (`{id, nome}`), `servico_id`, `categoria` (`{id, nome, codigo}`), `categoria_raiz` (`{id, nome, codigo}`), `formatado` (`created_at`, `updated_at`, `valor`, `quantidade`).
     - **Estabilidade entre anos (2022, 2024, 2026):** esquema JSON idêntico nas três amostras verificadas.
- **Regime contábil e campos ausentes (confirmado na Fase 5):**
  - **Os valores da QBM não são empenhados nem pagos.** Os lançamentos representam **débitos operacionais/consumos apropriados na Quota Básica Mensal (QBM)** do gabinete (reprografia, almoxarifado, telefonia, periódicos, correios, TI e indenização quilométrica de veículo particular) e **créditos mensais da cota**. Na página `/gastos/vereadores`, o resumo exibe apenas `Quota mensal`, `Valores utilizados` e `Valores não utilizados` — não há colunas de execução orçamentária (empenhado, liquidado ou pago), que ficam no módulo separado `/despesas/em_tempo_real` (PROCEMPA).
  - **Estornos e anomalias observadas na coleta 2025–2026:** além de débitos (`valor < 0`) e créditos QBM (`categoria_raiz.codigo = "1"`), a API traz lançamentos positivos de estorno/ajuste (`valor > 0` em categorias de despesa, ex.: *Estorno de débito de reserva de materiais de almoxarifado*). Na coleta de 2025–2026 foram observadas duas peculiaridades na origem: (1) `Gab. Ver(a). Atena` em `08/2026` possui estorno duplicado na API (`id` `406141` e `406142` de `+20.00` sobre débito `-20.00`), fazendo o agregado líquido por soma simples ficar `-18.45` enquanto `gastos` da API informa `18.45`; (2) `Gab. Ver(a). José Freitas` em `03/2025` traz estorno `401812` (`+2323.05`) sem `categoria`/`categoria_raiz`, que a API não abate de `gastos` (`8784.90`).
  - **Não há campo `fornecedor` estruturado** no JSON de QBM (alguns lançamentos trazem o nome do veículo/operadora dentro de `descricao` ou `categoria.nome`, ex.: `"CLARO MODEM USB"` / `"Zero Hora"`, mas outros são serviços internos ou indenização quilométrica).
- **Outras rotas e ressalvas observadas em `transparencia.camarapoa.rs.gov.br`:**
  - `GET /gastos/comparativos/vereadores.csv?...` retorna **HTTP 404** (a página `/gastos/comparativos/vereadores/acessar` envia `POST /gastos/comparativos/vereadores` via Rails UJS e o botão `CSV` gera o download no cliente via `blob:` a partir da `#tabela_comparativa`, enquanto o botão `XLS` usa `data-method="post"`).
  - O link do rodapé `/gastos/comparativos/vereadores` retorna **HTTP 404** (usar `/gastos/comparativos/vereadores/acessar`).
  - O link `/vereadores/qbm/normas` redireciona para `legislacao.camarapoa.rs.gov.br`, que retorna **HTTP 403**.
  - Vistorias de veículos (2019–2026): `/vereadores/vistorias_de_veiculos`; diárias, passagens e despesas em tempo real ficam em `embeds` PROCEMPA (`portalcmpa.procempa.com.br`) sob `/despesas/com_diarias`, `/despesas/com_passagens` e `/despesas/em_tempo_real`.
- **Fixtures (`tests/fixtures/gastos/`):**
  - `setores_2026_11.json`
  - `lancamentos_setor23_2022_05.json` (2022)
  - `lancamentos_setor23_2024_05.json` (2024)
  - `lancamentos_setor23_2026_11.json` (2026)

- **Regra da indenização por veículo particular:** Resolução de Mesa e Lideranças 23/2013, art. 25 ([texto no Diário Oficial](https://dopaonlineupload.procempa.com.br/dopaonlineupload/1004_cl_84400_1.pdf)). Pagamento por quilômetro rodado, limitado a 1.900 km por mês, com declaração mensal do vereador. O artigo não pede itinerário. A Resolução de Mesa 391/2008 e suas alterações complementam a regra, mas não foram lidas: `legislacao.camarapoa.rs.gov.br` responde 403.

---

## Fonte 5 (extra): Votações nominais

- **Listagem:** `https://votacoes.camarapoa.rs.gov.br/votacoes` (`?filtro=todas`, `?filtro=nominais`, `?filtro=simbolicas`)
- **Detalhe:** `https://votacoes.camarapoa.rs.gov.br/votacoes/{id}`
- **Exportação CSV individual:** `https://votacoes.camarapoa.rs.gov.br/votacoes/por_votacao.csv?votacao_id={id}` (também há relatórios mensais/por sessão em `/votacoes/relatorios`)
- **Presença da sessão:** `https://votacoes.camarapoa.rs.gov.br/assiduidades?sessao_plenaria_id={sessao_id}` (linkado tanto no detalhe da votação quanto nas atas de 2026)
- **Formato:** HTML e CSV. Acesso público, sem login.
- **Pegadinhas HTTP e encoding:**
  - `GET /votacoes?filtro=nominais&page=1` exige explicitamente header `Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8` — enviar `Accept: */*` (padrão de clientes como `httpx`) aciona o responder `.js` do Rails e retorna **HTTP 422**.
  - O CSV `/votacoes/por_votacao.csv` informa `charset=ISO-8859-1` no header HTTP, mas o conteúdo real está em **UTF-8 com BOM (`utf-8-sig`)**; além disso, a 3ª coluna do cabeçalho embute metadados da proposição/data/resultado e link do processo.
- **Paginação e seletores CSS:**
  - Paginação: `?filtro=nominais&page={N}` em `div.ui.pagination.secondary.menu`, **20 linhas por página** (`446` páginas / `8.906` votações nominais de `10.054` totais na coleta; total em `p#status-pagina`).
  - **Listagem:** `table.ui.table.celled.striped tbody tr.votacao` (`Data`, `Título`, `Sim`, `Não`, `Abstenções`, `Resultado`, `a.ui.button` -> `/votacoes/{id}`).
  - **Detalhe (`div.ui.container.raised.segment`):**
    - Metadados (`dl.dados` `<dt>`/`<dd>`): `Sessão`, `Proposição`, `Ementa`, `Autoria`, `Tipo de votação`, `Sim`, `Não`, `Abstenções`, `Resultado`, `Horário de início`, `Horário de término`.
    - Votos individuais: `table#votos.ui.sortable.celled.table` (`Vereador`, `Partido`, `Voto`). **Diferença histórica:** votações mais antigas (ex.: `13913` de 2020) têm os totais em `dl.dados`, mas `table#votos tbody tr` pode vir vazio (`0` linhas); amostras de 2023, 2024 e 2026 trazem todos os 35–36 vereadores em `table#votos`.
- **Coletado no pipeline (dez/2026):** só votações de proposição desde 01/08/2026, via listagem + CSV; o CSV de chamadas e verificações de quórum devolve HTTP 500. Valores de voto vistos: `Sim`, `Não`, `Abstenção`, `Não votou`, `Ausente`, `Justificado`, `Representação externa`.
- **Fixtures (`tests/fixtures/votacoes/`):**
  - `listagem_nominais_page1.html`
  - `votacao_13913_2020.html` (2020, sem linhas em `table#votos`)
  - `votacao_15842_2023.html` (2023)
  - `votacao_17027_2024.html` (2024)
  - `votacao_18987_2026.html` (2026)
  - `votacao_18987_2026.csv` (2026, CSV UTF-8-BOM)

---

## Fonte 6: Relatórios de efetividade (faltas, licenças e justificativas)

- **Listagem:** `https://transparencia.camarapoa.rs.gov.br/vereadores/efetividade`, com links para PDFs mensais em `/uploads/efetividade_vereadores/{ano}/`.
- **Formato:** PDF com texto. Tabelas de titulares (licença remunerada, não remunerada, justificativa, faltas em sessões e em comissões permanentes), suplentes e sessões realizadas no mês. Notas de rodapé explicam trocas no meio do mês.
- **Notas de rodapé:** ficam entre a tabela de titulares e o título "Efetividade dos Suplentes", uma por marcador (`*`, `**`...). Nos 22 relatórios de janeiro de 2025 a novembro de 2026 há 43 notas, com 20 textos diferentes: a mesma nota se repete enquanto dura o afastamento. `LDCP` é "Licença para Desempenhar Cargo Público". O cargo nem sempre é informado. As notas também citam licenças de saúde e decisões judiciais, por isso o texto não sai do staging. A coluna "Observações" da tabela de suplentes não é coletada (só um caso no período).
- **Adendos:** PDFs separados, em texto corrido, que corrigem meses já publicados. O pipeline detecta, mas a correção é lançada à mão na seed.
- **Atualização:** o relatório sai depois do fim do mês. Janeiro de 2026 não tem relatório.
- **O que é falta:** pelo art. 227 do Regimento, a falta em sessão ordinária é apurada na Ordem do Dia, e quem estava em reunião, curso ou evento agendado não recebe falta. Por isso a lista de comparecimento (`/assiduidades`, atas) não serve para contar faltas: na comparação de 2026, de 233 ausências da lista, só 73 eram faltas oficiais.

---

## Checklist da Fase 1 (para cada fonte)

- [x] URL de listagem e URL de detalhe confirmadas
- [x] Paginação entendida (parâmetro, total de páginas)
- [x] Ao menos 3 exemplos salvos em `tests/fixtures/{fonte}/`, incluindo um antigo e um recente
- [x] Seletores CSS ou padrões de texto documentados aqui
- [x] `robots.txt` verificado
- [x] Anotado o que muda entre anos (layout de PDF costuma mudar)
