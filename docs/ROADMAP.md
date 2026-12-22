# Roadmap

Marque `[x]` ao concluir. Cada fase termina com algo funcionando de ponta a ponta.

## Fase 0: Esqueleto do repositório

- [x] `pyproject.toml` com `uv`, dependências base, script `cmpa` apontando para `src/cmpa/cli.py`
- [x] `ruff`, `pytest`, `pre-commit` configurados
- [x] Estrutura de pastas conforme `AGENTS.md`, `.gitignore` incluindo `data/`
- [x] `.env.example`
- [x] Projeto dbt inicializado em `transform/` com `profiles.yml` local
- [x] `ci.yml` rodando lint e testes

**Aceite:** `uv run cmpa --help` funciona e o CI fica verde num PR.

## Fase 1: Reconhecimento das fontes

- [x] Para cada fonte de `FONTES.md`, cumprir o checklist do fim daquele documento
- [x] Salvar fixtures em `tests/fixtures/`
- [x] Atualizar `FONTES.md` removendo todos os **[confirmar]**
- [x] Decidir o formato dos gastos e documentar

**Aceite:** `FONTES.md` sem pendências; ao menos 3 fixtures por fonte.

## Fase 2: Vereadores e partidos

- [x] `http.py` com rate limit, retry, user-agent e robots.txt
- [x] `storage.py` (local) e `manifest.py`
- [x] `sources/vereadores.py` + `parsers/vereadores_html.py` + testes
- [x] Seeds: partidos, legislaturas
- [x] dbt: `stg_vereador_snapshot`, `dim_vereador`, `dim_partido`
- [x] Rodar duas vezes e confirmar que a segunda não baixa nada novo

**Aceite:** `dbt build` passa e `dim_vereador` tem todos os vereadores em exercício.

## Fase 3: Sessões e presença

- [x] Descobrir e coletar a listagem de sessões da legislatura atual
- [x] `parsers/ata_pdf.py` (cabeçalho + chamada) + testes com PDFs de anos diferentes
- [x] `parsers/anais_pdf.py` (nome + partido) + testes
- [x] `seed_vereador_apelidos.csv` populada até `int_nomes_nao_resolvidos` ficar vazio
- [x] dbt: `dim_sessao`, `int_vereadores_em_exercicio`, `int_presenca_completa`, `fct_presenca`
- [x] dbt: `int_vereador_partido_*` e `dim_vereador_partido` (SCD2)
- [x] `mart_presenca_vereador` (substituído em dezembro/2026 por `mart_efetividade_vereador`)
- [x] Conferir à mão 5 sessões contra o PDF

**Aceite:** presença de 5 sessões sorteadas bate 100% com o PDF.

## Fase 4: Proposições

- [x] Coleta de processos (recentes + histórico da legislatura)
- [x] `parsers/processo_html.py` + testes
- [x] dbt: `dim_proposicao`, `fct_proposicao_autoria`, `mart_producao_legislativa`

**Aceite:** contagem de proposições de 3 vereadores bate com a busca do site da CMPA.

## Fase 5: Gastos

- [x] Coleta e parser conforme o formato definido na Fase 1
- [x] dbt: `fct_gasto`, `mart_gastos_vereador`

**Aceite:** total mensal de 2 vereadores bate com a fonte.

## Fase 6: Produção e portfólio

- [x] `storage.py` com R2 (ou cache) e `pipeline.yml` rodando diariamente
- [x] Export dos marts e release `data-latest`
- [x] Dashboard Evidence com as páginas de `DASHBOARD.md`
- [x] `dbt docs` publicado
- [x] README final com diagrama, prints e link do dashboard
- [ ] Testes de qualidade de `QUALIDADE.md` implementados
- [x] Issue automática em falha

**Aceite:** uma semana de execuções diárias sem intervenção manual.

## Fase 7 (extra)

- [x] Faltas pelos relatórios oficiais de efetividade (`fct_efetividade`)
- [x] Votações nominais (`fct_voto`), a partir de 01/08/2026
- [x] Notas dos relatórios de efetividade guardadas e conferidas; licenças para cargo público e fim de mandato no perfil (`dim_vereador_afastamento`)
- [ ] `check-html.mjs`: reprovar perfil com dados cujas tabelas saíram trocadas pelo aviso de "sem registros". Hoje o aviso (`data-empty-table`) é aceito no lugar de qualquer tabela do perfil, sem conferir se a consulta tem linhas
- [ ] Assets Dagster para estudo
- [ ] Post técnico contando 2 ou 3 problemas reais resolvidos
