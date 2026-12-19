# ADR 0001: DuckDB como engine analítica

**Status:** aceito

## Contexto
Volume pequeno (milhares de sessões, dezenas de milhares de linhas). Restrição de custo zero. Execução em runner efêmero do GitHub Actions.

## Decisão
Usar DuckDB como engine, com dbt-duckdb para as transformações.

## Alternativas
- **BigQuery (sandbox):** grátis até um limite, mas exige conta Google Cloud e o sandbox expira tabelas em 60 dias.
- **Postgres (Supabase/Neon free):** precisa de servidor sempre acessível, limites de armazenamento, latência no CI.
- **MotherDuck free:** boa opção futura para expor o warehouse online; não é necessário agora.

## Consequências
- Warehouse é um arquivo gerado a cada execução: nada de estado a manter.
- Sem acesso concorrente, o que não é problema aqui.
- Migrar para MotherDuck depois é trocar o `path` do profile.
