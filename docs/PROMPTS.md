# Prompts para o Antigravity

Use um por vez, em ordem. Cada um assume que o agente já leu `AGENTS.md`.

## Fase 0
```
Leia AGENTS.md e docs/ROADMAP.md. Execute a Fase 0 inteira: crie o esqueleto do
repositório com uv, ruff, pytest, pre-commit, a estrutura de pastas descrita em
AGENTS.md, o projeto dbt em transform/ e o workflow ci.yml. Ao final, mostre a
saída de `uv run cmpa --help` e `uv run pytest` e marque as tarefas no ROADMAP.
```

## Fase 1
```
Execute a Fase 1 do docs/ROADMAP.md. Use o navegador para abrir o site da Câmara
de Porto Alegre e investigar cada fonte de docs/FONTES.md. Não invente nada: para
cada fonte, confirme URLs de listagem e detalhe, paginação e seletores, salve pelo
menos 3 exemplos reais em tests/fixtures/{fonte}/ (um antigo, um recente) e
atualize FONTES.md removendo os [confirmar]. Se uma fonte não existir ou exigir
login, registre e me avise antes de seguir.
```

## Fase 2
```
Execute a Fase 2 do ROADMAP. Implemente http.py, storage.py (local) e manifest.py
conforme docs/INGESTAO.md, depois o fluxo de vereadores ponta a ponta até
dim_vereador e dim_partido no dbt. Escreva os testes do parser usando as fixtures
da Fase 1. Rode o ingest duas vezes e me mostre que a segunda não baixou nada.
```

## Fase 3 (dividir em 3 conversas)
```
Fase 3, parte A: implemente parsers/ata_pdf.py extraindo cabeçalho da sessão e
lista de presença. Teste com PDFs de pelo menos 2 anos diferentes. Liste em
docs/INGESTAO.md os padrões de texto que você encontrou.
```
```
Fase 3, parte B: implemente parsers/anais_pdf.py (nome + partido + data) e monte
seed_vereador_apelidos.csv até int_nomes_nao_resolvidos ficar vazio.
```
```
Fase 3, parte C: crie os modelos dbt de presença e histórico de partido descritos
em docs/MODELO_DE_DADOS.md e docs/TRANSFORMACAO.md, com os testes de
docs/QUALIDADE.md. Sorteie 5 sessões e compare com o PDF original.
```

## Fases 4 e 5
```
Execute a Fase {4|5} do ROADMAP seguindo o mesmo padrão das anteriores: fixture,
parser, teste, staging, marts, testes dbt e checagem manual do critério de aceite.
```

## Fase 6
```
Execute a Fase 6 do ROADMAP: storage R2, pipeline.yml, export, release, dashboard
Evidence com as páginas de docs/DASHBOARD.md e publicação no GitHub Pages. Liste
os secrets que eu preciso criar no repositório.
```

## Quando algo der errado
```
O parser X falhou no arquivo Y (sha256 Z). Salve esse arquivo como fixture,
escreva um teste que reproduza a falha, corrija o parser, incremente
PARSER_VERSION e rode `cmpa extract --source X` para reprocessar.
```
