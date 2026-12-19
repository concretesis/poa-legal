# Arquitetura

## Objetivo

Transformar as publicações da CMPA (páginas HTML e PDFs) em tabelas confiáveis e atualizadas diariamente, que respondam perguntas como:

- Quantas faltas cada vereador teve nas sessões plenárias?
- Quantas proposições cada vereador apresentou, de que tipo e quantas viraram lei?
- Quanto cada gabinete gastou, em quê, e como isso evolui mês a mês?
- Quem trocou de partido durante o mandato?

## Escopo

**Dentro:** vereadores da legislatura atual (com histórico da anterior se o custo for baixo), sessões plenárias, faltas e licenças, proposições, gastos de gabinete.

**Fora (por enquanto):** reuniões de comissão, discursos (análise de texto), votações nominais (fase extra), outras câmaras.

## Fluxo dos dados

```
 CMPA (site + PDFs)
        │  httpx, 1 req/s, cache
        ▼
 ┌──────────────┐
 │  data/raw/   │  HTML e PDF exatamente como vieram
 │  + manifest  │  (url, sha256, baixado_em)
 └──────┬───────┘
        │  parsers Python (pdfplumber, selectolax)
        ▼
 ┌────────────────┐
 │ data/extracted │  Parquet por fonte, com hash do bruto
 │                │  e versão do parser em cada linha
 └──────┬─────────┘
        │  dbt-duckdb (lê parquet como source externa)
        ▼
 ┌─────────────────────────────────────────┐
 │ DuckDB: staging → intermediate → marts  │
 │ + testes de dados                       │
 └──────┬──────────────────────────────────┘
        │
        ├──► marts exportados em Parquet (release do GitHub)
        ├──► dbt docs (GitHub Pages)
        └──► Evidence.dev (GitHub Pages)
```

## Camadas

| Camada | Onde | Formato | Regra |
|---|---|---|---|
| **raw** | `data/raw/{fonte}/{ano}/{sha256}.{ext}` | HTML/PDF originais | Imutável. Nome pelo hash do conteúdo, então baixar o mesmo arquivo duas vezes não duplica. |
| **extracted** | `data/extracted/{fonte}/{parser_version}/*.parquet` | Parquet | Saída dos parsers. Tipos simples, sem regra de negócio. Cada linha tem `_raw_sha256`, `_source_url`, `_parser_version`, `_extracted_at`. |
| **staging** | dbt `stg_*` | views | Renomeia, tipa, limpa texto. 1 modelo por fonte. |
| **intermediate** | dbt `int_*` | views/tables | Junta fontes, resolve nomes de vereador, monta histórico de partido. |
| **marts** | dbt `dim_*`, `fct_*`, `mart_*` | tables | Modelo dimensional consumido pelo dashboard. |

## Por que essas escolhas

- **DuckDB em vez de Postgres/BigQuery:** não tem servidor, cabe no GitHub Actions, lê Parquet direto e é rápido. Ver [ADR 0001](adr/0001-duckdb-como-engine.md).
- **GitHub Actions em vez de Airflow:** um job diário não justifica manter um servidor. Ver [ADR 0002](adr/0002-github-actions-como-orquestrador.md).
- **Guardar o bruto:** os parsers de PDF vão errar e mudar. Com o bruto guardado, corrigir um parser é só reprocessar. Ver [ADR 0003](adr/0003-raw-imutavel-por-hash.md).
- **Dashboard estático:** Evidence gera HTML estático a partir de SQL, publicado de graça no GitHub Pages. Ver [ADR 0004](adr/0004-evidence-para-dashboard.md).

## Onde ficam os dados em cada ambiente

| Ambiente | raw + extracted | warehouse |
|---|---|---|
| Local | `data/` no disco | `data/warehouse/cmpa.duckdb` |
| GitHub Actions | Cloudflare R2 (bucket `cmpa-dados`), sincronizado no início e no fim do job | gerado a cada execução, publicado como asset de release |

Se não quiser criar conta no R2 no começo, use o cache do GitHub Actions (`actions/cache`) para `data/raw/` como solução temporária. O cache expira se ficar 7 dias sem uso, então serve só para desenvolvimento.
