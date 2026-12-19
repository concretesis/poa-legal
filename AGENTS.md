# Regras para o agente

Este arquivo orienta o agente de IA (Antigravity) que implementa o projeto. Leia antes de qualquer tarefa.

## Antes de começar uma tarefa

1. Leia `docs/ROADMAP.md` e identifique a fase e a tarefa atual.
2. Leia os documentos que a tarefa cita (normalmente `FONTES.md`, `MODELO_DE_DADOS.md` e `INGESTAO.md`).
3. Trabalhe em **uma tarefa por vez**. Não adiante fases.
4. Ao terminar, marque a tarefa como feita no `ROADMAP.md` e atualize a documentação que mudou.

## Regras de ouro

- **Nunca invente URL, seletor CSS ou formato de PDF.** Abra a página real, salve um exemplo em `tests/fixtures/` e documente o que encontrou em `docs/FONTES.md`. Se algo não existir, registre isso e pare para perguntar.
- **Dado bruto é imutável.** Nada sobrescreve ou apaga arquivos em `data/raw/`. Reprocessar significa rodar o parser de novo sobre o bruto.
- **Todo parser tem teste com fixture real.** Sem teste, a tarefa não está pronta.
- **Todo modelo dbt tem `description` e testes** em YAML (pelo menos `unique` e `not_null` na chave).
- **Coleta educada:** no máximo 1 requisição por segundo, `User-Agent` identificando o projeto com link do repositório, respeitar `robots.txt`, usar cache local.
- **Sem custo:** não adicione serviço pago nem dependência que exija cartão de crédito.
- **Sem dados pessoais além do necessário.** Coletar apenas dados de agentes públicos no exercício do mandato. Nada de CPF, endereço residencial ou dados de servidores.

## Convenções de código

- Python 3.12, gerenciado com `uv`. Lint e formatação com `ruff`. Tipagem com type hints em tudo que é público.
- Código, funções e variáveis em **inglês**. Nomes de tabelas e colunas do domínio em **português sem acento** (`vereador`, `sessao`, `presenca`).
- Logs estruturados (`structlog` ou `logging` com JSON). Nada de `print`.
- Configuração por variáveis de ambiente (ver `.env.example`). Segredos nunca no código.
- Commits pequenos, no formato Conventional Commits em português: `feat(ingest): coleta lista de vereadores`.

## Estrutura do repositório

```
camara-poa-dados/
├── AGENTS.md
├── README.md
├── pyproject.toml
├── .env.example
├── .github/workflows/
│   ├── ci.yml              # lint + testes em todo PR
│   └── pipeline.yml        # execução diária
├── src/cmpa/
│   ├── cli.py              # comandos: ingest, extract, run
│   ├── config.py
│   ├── http.py             # cliente com rate limit, retry e cache
│   ├── storage.py          # abstração local / R2
│   ├── manifest.py         # controle do que já foi baixado e processado
│   ├── sources/            # um módulo por fonte
│   │   ├── vereadores.py
│   │   ├── sessoes.py
│   │   ├── proposicoes.py
│   │   └── gastos.py
│   └── parsers/            # extração de HTML/PDF → registros
│       ├── vereadores_html.py
│       ├── ata_pdf.py
│       └── ...
├── tests/
│   ├── fixtures/           # HTML e PDF reais de exemplo
│   └── test_*.py
├── data/                   # ignorado no git
│   ├── raw/
│   ├── extracted/
│   └── warehouse/cmpa.duckdb
├── transform/              # projeto dbt
│   ├── dbt_project.yml
│   ├── profiles.yml
│   ├── seeds/
│   └── models/{staging,intermediate,marts}/
├── dashboard/              # projeto Evidence.dev
└── docs/
```

## Definição de pronto

Uma tarefa está pronta quando:

- [ ] O código roda com `uv run cmpa ...` sem erro
- [ ] `uv run ruff check` e `uv run pytest` passam
- [ ] `dbt build` passa (se a tarefa mexe no dbt)
- [ ] A documentação afetada foi atualizada
- [ ] O critério de aceite da tarefa no `ROADMAP.md` foi verificado e marcado
