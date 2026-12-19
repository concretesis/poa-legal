# ADR 0002: GitHub Actions como orquestrador

**Status:** aceito

## Contexto
Um pipeline diário, linear, com duração estimada abaixo de 30 minutos.

## Decisão
Agendar e executar com GitHub Actions (cron + `workflow_dispatch`).

## Alternativas
- **Airflow:** padrão de mercado, mas exige servidor rodando 24h, o que custa dinheiro ou dá trabalho.
- **Dagster/Prefect cloud free:** possíveis, mas adicionam conta externa sem ganho real para um job linear.

## Consequências
- Custo zero em repositório público.
- O cron do GitHub pode atrasar alguns minutos ou pular em horários de pico; aceitável.
- Lógica de "o que rodar hoje" fica no CLI, não no orquestrador. Isso facilita trocar de orquestrador depois.
