# ADR 0004: Evidence.dev para o dashboard

**Status:** aceito

## Contexto
Dashboard público, sem orçamento para servidor, atualizado uma vez por dia.

## Decisão
Usar Evidence.dev, que gera um site estático a partir de SQL e Markdown, publicado no GitHub Pages.

## Alternativas
- **Streamlit Community Cloud:** grátis, mas o app hiberna sem uso e demora para acordar.
- **Metabase/Superset:** exigem servidor.
- **Looker Studio:** grátis, mas depende de fonte Google e fica fora do repositório.

## Consequências
- Site rápido e sem servidor.
- Páginas versionadas junto com o código.
- Sem filtros que dependam de consulta em tempo real além do que o Evidence faz no navegador (suficiente para o volume do projeto).
