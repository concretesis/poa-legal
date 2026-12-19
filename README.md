# camara-poa-dados

Pipeline de dados aberto sobre a atuação dos vereadores da Câmara Municipal de Porto Alegre (CMPA): quem são, de que partido, se vão às sessões, o que propõem e quanto gastam.

Projeto de portfólio de engenharia de dados, feito só com ferramentas gratuitas.

## Links públicos

- **Dashboard (GitHub Pages):** [https://poalegal.concretesis.dev/](https://poalegal.concretesis.dev/)
- **Documentação e linhagem (`dbt docs`):** [https://poalegal.concretesis.dev/dbt/](https://poalegal.concretesis.dev/dbt/)
- **Dados exportados em Parquet (`data-latest`):** [github.com/concretesis/poa-legal/releases/tag/data-latest](https://github.com/concretesis/poa-legal/releases/tag/data-latest)
- **Execuções (`pipeline.yml`):** [github.com/concretesis/poa-legal/actions/workflows/pipeline.yml](https://github.com/concretesis/poa-legal/actions/workflows/pipeline.yml)

## Arquitetura e fluxo de dados

```mermaid
flowchart TD
    CMPA["Portal CMPA, PDFs e portal-api (1 req/s)"] --> Ingest["Coleta Python (cmpa run / ingest)"]
    Ingest --> Raw["data/raw/ + manifest.duckdb (local ou Cloudflare R2)"]
    Raw --> Extract["Parsers selectolax / pdfplumber / JSON"]
    Extract --> Extracted["data/extracted/ (Parquet)"]
    Extracted --> Dbt["DuckDB + dbt-core (staging -> intermediate -> marts)"]
    Dbt --> Export["cmpa export -> data/export/*.parquet"]
    Dbt --> DbtDocs["dbt docs generate --static"]
    Export --> Release["GitHub Release (data-latest)"]
    Export --> Evidence["Evidence.dev (dashboard/)"]
    Evidence --> Pages["GitHub Pages (/ e /dbt/)"]
    DbtDocs --> Pages
```

## O que o projeto entrega

- **Dados brutos preservados**: todo HTML, PDF e JSON baixado da CMPA fica guardado como veio, com hash SHA-256, para poder reprocessar.
- **Tabelas modeladas** (DuckDB + dbt): vereadores, partidos (SCD tipo 2), sessões, faltas e licenças, votações, proposições e gastos QBM.
- **Testes de qualidade** rodando a cada execução (`pytest` nos parsers e `dbt build` nos modelos).
- **Dashboard público** (Evidence.dev estático no GitHub Pages, com tema claro e escuro, barras de porcentagem, gráficos dinâmicos, badges factuais e links para o documento original em cada indicador).
- **Documentação do modelo** (`dbt docs --static`) com dicionário e linhagem completa dos dados.

## Capturas do dashboard

| Visão geral (`/`) | Listagem de vereadores (`/vereadores`) |
|---|---|
| ![Visão geral do dashboard](docs/screenshots/home.png) | ![Listagem de vereadores](docs/screenshots/vereadores.png) |

| Perfil parlamentar (`/vereadores/[vereador_id]`) | Partidos (`/partidos`) |
|---|---|
| ![Perfil individual do vereador](docs/screenshots/perfil_vereador.png) | ![Comparativo por partidos e trocas de filiação](docs/screenshots/partidos.png) |

| Metodologia (`/sobre`) | Linhagem (`dbt docs` em `/dbt/`) |
|---|---|
| ![Página Sobre e metodologia](docs/screenshots/sobre.png) | ![dbt docs estático](docs/screenshots/dbt_docs.png) |

## Stack

| Camada | Ferramenta | Custo |
|---|---|---|
| Linguagem | Python 3.12 + `uv` | grátis |
| Coleta | `httpx`, `selectolax` / `BeautifulSoup`, `pdfplumber` | grátis |
| Armazenamento | Sistema de arquivos local / Cloudflare R2 (plano free) | grátis |
| Engine | DuckDB | grátis |
| Transformação | dbt-core + dbt-duckdb | grátis |
| Orquestração | GitHub Actions (publicação) + coleta semanal local | grátis em repo público |
| Visualização | Evidence.dev → GitHub Pages | grátis |
| Qualidade de código | ruff, pytest, pre-commit | grátis |

## Como rodar localmente

```bash
uv sync
uv run cmpa run                                # coleta incremental e extração para Parquet
cd transform && uv run dbt deps && uv run dbt build
uv run dbt docs generate --static              # gera target/static_index.html
cd .. && uv run cmpa export                    # exporta marts para data/export/*.parquet
cd dashboard && npm install && npm run sources && npm run dev
```

Para gerar o mesmo pacote estático publicado no GitHub Pages (`site/`):

```bash
cd dashboard && npm run sources && npm run build
cd .. && rm -rf site && mkdir -p site/dbt
cp -r dashboard/build/* site/
cp transform/target/static_index.html site/dbt/index.html
touch site/.nojekyll
```

## Documentação

| Documento | Conteúdo |
|---|---|
| [AGENTS.md](AGENTS.md) | Regras para o agente de IA que implementa o projeto |
| [docs/ARQUITETURA.md](docs/ARQUITETURA.md) | Visão geral, camadas e fluxo dos dados |
| [docs/FONTES.md](docs/FONTES.md) | Fontes da CMPA e o que se sabe de cada uma |
| [docs/MODELO_DE_DADOS.md](docs/MODELO_DE_DADOS.md) | Tabelas, colunas e relacionamentos |
| [docs/INGESTAO.md](docs/INGESTAO.md) | Coleta, parsers, manifesto e incremental |
| [docs/TRANSFORMACAO.md](docs/TRANSFORMACAO.md) | Projeto dbt: camadas, convenções, modelos |
| [docs/QUALIDADE.md](docs/QUALIDADE.md) | Testes de dados e alertas |
| [docs/ORQUESTRACAO.md](docs/ORQUESTRACAO.md) | GitHub Actions, agendamento e publicação |
| [docs/DASHBOARD.md](docs/DASHBOARD.md) | Páginas e métricas do dashboard |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Fases, tarefas e critérios de aceite |
| [docs/PROMPTS.md](docs/PROMPTS.md) | Prompts prontos para cada fase |
| [docs/adr/](docs/adr/) | Registro das decisões de arquitetura |

## Aviso

Os dados vêm de publicações oficiais da CMPA e podem ter erros de origem ou de extração. Cada número no dashboard aponta para o documento original.

Projeto da Concretesis.
