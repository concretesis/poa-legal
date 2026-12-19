# Transformação (dbt)

Projeto em `transform/`, com `dbt-core` + `dbt-duckdb`.

## Configuração

`transform/profiles.yml` (versionado, sem segredo):

```yaml
cmpa:
  target: dev
  outputs:
    dev:
      type: duckdb
      path: ../data/warehouse/cmpa.duckdb
      threads: 4
      extensions: [httpfs, parquet]
```

`transform/dbt_project.yml` (trecho):

```yaml
name: cmpa
profile: cmpa
models:
  cmpa:
    staging:      { +materialized: view,  +schema: staging }
    intermediate: { +materialized: view,  +schema: intermediate }
    marts:        { +materialized: table, +schema: marts }
seeds:
  cmpa:
    +schema: seeds
```

Pacotes (`packages.yml`): `dbt-labs/dbt_utils`, `calogica/dbt_expectations` (ou `metaplane/dbt_expectations`, conferir o mantido atualmente).

## Sources

Os Parquet extraídos entram como source externa:

```yaml
# models/staging/_sources.yml
sources:
  - name: extracted
    meta:
      external_location: "../data/extracted/{name}/*.parquet"
    tables:
      - name: vereador_snapshot
        meta: { external_location: "../data/extracted/vereadores/vereador_snapshot/*.parquet" }
      - name: sessao
      - name: presenca_bruta
      - name: fala_partido
      - name: proposicao
      - name: gasto
```

Adicionar `freshness` com `loaded_at_field: _extracted_at` (warn após 3 dias, error após 7).

## Modelos

### staging (1 por source)
| Modelo | Faz |
|---|---|
| `stg_vereador_snapshot` | tipa, normaliza nome, padroniza sigla de partido |
| `stg_sessao` | converte data `18DEZ2024`, padroniza tipo |
| `stg_presenca_bruta` | aplica `normalizar_nome()` |
| `stg_efetividade_*` | vereadores, registros, sessões e adendos da última versão de cada relatório mensal |
| `stg_fala_partido` | idem + padroniza sigla |
| `stg_proposicao` | separa tipo/número/ano, explode autores |
| `stg_gasto` | converte valor BR para decimal |

Macro `normalizar_nome(col)`: `lower`, `strip_accents`, remove prefixos e partido entre parênteses, colapsa espaços.

### intermediate
| Modelo | Faz |
|---|---|
| `int_nomes_resolvidos` | junta qualquer `nome_normalizado` à `seed_vereador_apelidos` → `vereador_id` |
| `int_nomes_nao_resolvidos` | o que sobrou (deve ficar vazio) |
| `int_vereador_partido_evidencias` | une snapshots do site + falas dos anais: `vereador_id, partido, data, fonte` |
| `int_vereador_partido_periodos` | colapsa evidências em períodos contínuos (gaps and islands) |
| `int_vereadores_em_exercicio` | por data, quem estava em exercício (titular ou suplente) |
| `int_presenca_completa` | cruza em exercício × chamada → presente / ausente |
| `int_efetividade_registro` | registros dos relatórios com as correções dos adendos aplicadas |

### marts
Conforme `MODELO_DE_DADOS.md`: `dim_*`, `fct_*`, `mart_*`.

## Convenções

- Prefixos: `stg_`, `int_`, `dim_`, `fct_`, `mart_`
- Um arquivo YAML por pasta (`_staging.yml`, `_marts.yml`) com `description` de todo modelo e toda coluna
- CTEs no estilo: `import` → `logical` → `final`
- SQL em minúsculo, formatado com `sqlfluff` (dialeto duckdb)
- Nada de `select *` em marts

## Exportação

Ao fim do `dbt build`, um `run-operation` (ou script Python) exporta cada mart para `data/export/{modelo}.parquet`. Esses arquivos são anexados à release diária e consumidos pelo dashboard.

## Documentação

```bash
uv run dbt docs generate --static   # gera um único HTML
```
Publicar em `site/dbt/` no GitHub Pages.
