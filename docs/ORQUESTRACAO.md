# Orquestração, CI e publicação

Tudo em GitHub Actions. Repositório **público** para os minutos serem ilimitados.

## `ci.yml`: a cada push e PR

```yaml
name: ci
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv sync --frozen
      - run: uv run ruff check . && uv run ruff format --check .
      - run: uv run pytest
      - name: dbt com dados das fixtures
        run: |
          uv run cmpa extract --source all --input tests/fixtures --output data/extracted
          cd transform && uv run dbt deps && uv run dbt build
```

O `dbt build` no CI usa só as fixtures, então roda em segundos e não acessa o site.

## `pipeline.yml`: coleta, transformação e publicação

```yaml
name: pipeline
on:
  # schedule suspenso, ver "Rotina atual: coleta semanal local"
  workflow_dispatch:
    inputs:
      full:
        description: "Reprocessar tudo"
        type: boolean
        default: false
concurrency: { group: pipeline, cancel-in-progress: false }
permissions: { contents: write, pages: write, id-token: write, issues: write }
jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 60
    env:
      CMPA_STORAGE: r2
      R2_ACCOUNT_ID: ${{ secrets.R2_ACCOUNT_ID }}
      R2_ACCESS_KEY_ID: ${{ secrets.R2_ACCESS_KEY_ID }}
      R2_SECRET_ACCESS_KEY: ${{ secrets.R2_SECRET_ACCESS_KEY }}
      R2_BUCKET: cmpa-dados
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv sync --frozen
      - run: uv run cmpa run ${{ inputs.full && '--full' || '' }}
      - run: cd transform && uv run dbt deps && uv run dbt build && uv run dbt docs generate --static
      - run: uv run cmpa export
      - name: Release diária com os marts
        uses: softprops/action-gh-release@v2
        with:
          tag_name: data-latest
          files: data/export/*.parquet
      - name: Build do dashboard
        run: cd dashboard && npm ci && npm run sources && npm run build
      - name: Monta site
        run: |
          mkdir -p site/dbt
          cp -r dashboard/build/* site/
          # A documentação técnica fica publicada, mas fora dos buscadores
          sed '0,/<head>/s//<head><meta name="robots" content="noindex">/' transform/target/static_index.html > site/dbt/index.html
      - uses: actions/upload-pages-artifact@v3
        with: { path: site }
      - uses: actions/deploy-pages@v4
      - name: Resumo
        if: always()
        run: uv run cmpa summary >> $GITHUB_STEP_SUMMARY
```

Abrir issue em falha: step final com `if: failure()` usando `gh issue create`.

### DNS no runner do GitHub

O resolvedor padrão do runner (Azure DNS) não resolve `*.camarapoa.rs.gov.br`: toda requisição termina em `[Errno -3] Temporary failure in name resolution`, a coleta baixa 0 arquivos e o erro só aparece no `dbt build`, por falta de Parquet em `data/extracted/`. Os servidores autoritativos (`serverdns3` e `serverdns4.procempa.com.br`) respondem normalmente a resolvedores públicos, como Google e Cloudflare.

Por isso o step `DNS publico e acesso a CMPA`, antes da coleta, aponta o runner para `1.1.1.1` e `8.8.8.8` com `resolvectl` e testa DNS e HTTPS dos três hosts (`www`, `portal-api` e `votacoes`). Se algum falhar, o workflow para ali com uma mensagem clara. Se o DNS passar a resolver e o HTTPS falhar, o bloqueio é de IP do datacenter, e a coleta precisa sair do runner hospedado: runner self-hosted ou `cmpa run` local com `CMPA_STORAGE=r2`.

### Rotina atual: coleta semanal local

Desde 19/12/2026, até a CMPA voltar a responder ao runner, o agendamento diário está suspenso e a coleta roda uma vez por semana no computador do mantenedor, com as chaves do R2 no `.env`:

```bash
./scripts/weekly.sh
```

O script atualiza a `main`, coleta, confere e publica. Ele para em erro de extração e pergunta antes de publicar se alguma fonte teve erro de coleta ou se há PDF novo de efetividade, cujas notas precisam ser conferidas (`INGESTAO.md`).

Para rodar agendado, sem ninguém para responder, use `./scripts/weekly.sh --unattended`. Nesse modo as perguntas recebem "não": o script para sem publicar e abre uma issue no repositório com o passo e o motivo. Erro inesperado também abre issue. O token do `gh` precisa de permissão de Actions e Issues neste repositório.

Os mesmos passos à mão, a partir da `main` atualizada:

1. `CMPA_STORAGE=r2 uv run --extra r2 cmpa run --weekly` coleta as seis fontes, só com o que mudou. Se a última coleta de proposições tiver 14 dias ou mais, varre a legislatura inteira, porque o modo normal só olha os últimos 14 dias.
2. `uv run cmpa summary` mostra os erros. Os erros de extração da coleta local não chegam ao `cmpa summary --check` do runner, então confira aqui. Se o dbt avisar de adendo, nota ou troca de suplente não revisados, atualize a seed antes de publicar (ver `INGESTAO.md`, `efetividade_pdf.py`).
3. `gh workflow run pipeline.yml --ref main -f publish_only=true` publica o site. O ambiente `github-pages` só aceita a `main`.

Com `publish_only`, o workflow pula a checagem de acesso e a coleta, baixa do R2 `extracted/` e o manifesto com `cmpa pull` e segue com dbt, release e site.

O site mostra a data da última coleta, que sai do manifesto: `cmpa export` grava `coleta.parquet` com o último dia em que cada fonte respondeu, mesmo sem publicação nova.

## Agendamento por fonte

Vale para `cmpa run` sem `--weekly`, quando o agendamento diário voltar. Para não sobrecarregar o site, nem tudo roda todo dia:

| Fonte | Frequência |
|---|---|
| Sessões (atas/anais) | diária (só PDFs novos) |
| Proposições | diária para as recentes, semanal para o restante |
| Vereadores | semanal (segunda) |
| Efetividade | semanal (segunda) |
| Gastos | mensal (dia 10) |

## Segredos necessários

| Secret | Quando |
|---|---|
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | A partir da Fase 2, se usar R2 |

Sem R2, trocar por `actions/cache` em `data/raw` e `data/manifest.duckdb` (temporário, ver `ARQUITETURA.md`).

## Alternativa para estudo: Dagster local

Se quiser treinar um orquestrador de verdade, os comandos do CLI viram assets do Dagster (`dagster dev` local, grátis). O GitHub Actions continua sendo o agendador em produção. Opcional, depois da Fase 6.

### Primeira coleta e interrupções

A primeira coleta completa baixa tudo do zero a 1 requisição por segundo e leva horas. Por isso o job `run` tem limite de 300 minutos e a etapa "Coleta e extracao", de 240.

O manifesto (`manifest.duckdb`) não se perde se a execução for cortada:

- `synced_manifest` envia o manifesto ao R2 num `finally`, mesmo após erro, Ctrl-C ou cancelamento;
- `cmpa run` converte SIGTERM em `KeyboardInterrupt`, para que esse `finally` rode quando o GitHub cancela a etapa;
- `run_pipeline` envia um checkpoint do manifesto ao R2 ao fim de cada fonte (`push_manifest`).

Assim, se uma execução cair no meio, a próxima continua de onde parou em vez de recomeçar.
