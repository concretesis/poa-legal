# Ingestão e extração

Duas etapas separadas, de propósito:

1. **ingest**: baixa e guarda o bruto. Não interpreta nada.
2. **extract**: lê o bruto e gera Parquet. Não acessa a internet.

Assim dá pra mudar um parser e reprocessar tudo sem baixar de novo.

## CLI

```bash
uv run cmpa ingest  --source {vereadores|sessoes|efetividade|proposicoes|gastos|votacoes|all} [--since 2025-01-01] [--full]
uv run cmpa extract --source {...} [--reprocess]   # --reprocess ignora o que já foi extraído
uv run cmpa run     [--full] [--weekly] [--date YYYY-MM-DD]   # ingest + extract; --weekly coleta todas as fontes
uv run cmpa pull                                   # baixa extracted/ e o manifesto do R2, sem coletar
uv run cmpa export  [--warehouse ...] [--output ...]
uv run cmpa summary [--format markdown|json] [--check]
```

Implementar com `typer`.

## Cliente HTTP (`src/cmpa/http.py`)

- `httpx.Client` com timeout de 30 s
- **Rate limit:** 1 requisição por segundo (token bucket simples)
- **Retry:** 3 tentativas com backoff exponencial em 429, 5xx e erros de rede (`tenacity`)
- **User-Agent:** `camara-poa-dados/0.1 (+https://github.com/<usuario>/camara-poa-dados)`
- **Cache HTTP** em desenvolvimento (`hishel`), desligável por variável de ambiente
- Checar `robots.txt` uma vez por execução (`urllib.robotparser`)
- Enviar `Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8` por padrão nas requisições HTML (evita HTTP 422 em rotas Rails como `votacoes.camarapoa.rs.gov.br/votacoes`)

## Listagens paginadas (`src/cmpa/listing.py`)

Sessões, proposições e votações percorrem a listagem com o `ListingPager`:

- Uma página que falha (depois das 3 tentativas do cliente HTTP) é pulada; a coleta segue para a próxima e volta a ela uma vez, no final.
- Três páginas seguidas com falha indicam site fora do ar: a coleta da listagem para ali.
- As páginas que ficaram sem leitura saem no log como `ingest_listing_incomplete`. A próxima coleta tenta de novo.

## Armazenamento (`src/cmpa/storage.py`)

Interface única, duas implementações:

```python
class Storage(Protocol):
    def exists(self, key: str) -> bool: ...
    def put_bytes(self, key: str, data: bytes) -> None: ...
    def get_bytes(self, key: str) -> bytes: ...
    def list(self, prefix: str) -> Iterator[str]: ...
```

- `LocalStorage`: grava em `data/`
- `R2Storage`: S3 compatível via `boto3`, credenciais por env (`R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`)
- Escolha por `CMPA_STORAGE=local|r2`

Chave do bruto: `raw/{fonte}/{ano}/{sha256}.{ext}`

## Manifesto (`src/cmpa/manifest.py`)

Tabela DuckDB (`data/manifest.duckdb`, também sincronizada no R2) que registra cada arquivo:

| Coluna | Descrição |
|---|---|
| source | fonte |
| url | URL de origem |
| sha256 | hash do conteúdo bruto original |
| content_hash | hash normalizado (remove tokens CSRF voláteis do Rails e timestamp `(gerado em ...)` em HTML para comparação incremental) |
| storage_key | onde foi guardado |
| content_type | |
| bytes | |
| downloaded_at | |
| last_checked_at | última checagem quando o conteúdo não mudou |
| http_status | |
| extracted_parser_version | última versão do parser que processou (null = pendente) |
| extracted_at | |
| extract_error | mensagem, se falhou |

Regras:

- **Incremental:** se a URL já está no manifesto com status 200 e a fonte é imutável (PDF de ata), não baixa de novo.
- **Páginas que mudam** (lista de vereadores, página de processo): baixa de novo; se o hash for igual ao último, só registra a checagem.
- **Extração pendente:** `extracted_parser_version IS NULL OR < versão atual do parser`.
- Erro de parse **não para a execução**: registra em `extract_error` e segue. O resumo final mostra quantos falharam.

## Parsers

Cada parser é uma função pura, testável sem rede:

```python
PARSER_VERSION = "1.0.0"


def parse(raw: bytes, *, source_url: str) -> list[dict]: ...
```

Ao mudar a lógica de um parser, **incremente `PARSER_VERSION`**. O manifesto vai marcar os arquivos para reprocessamento automaticamente.

Colunas de linhagem adicionadas em toda linha extraída: `_raw_sha256`, `_source_url`, `_parser_version`, `_extracted_at`.

Escrita: `pyarrow` → `data/extracted/{fonte}/{entidade}/part-{sha256[:12]}.parquet` (um arquivo por bruto, evita reescrever tudo).

### `vereadores_html.py`
- Entrada: HTML da lista e de cada perfil
- Saída `vereador_snapshot`: `vereador_id, nome_parlamentar, nome_civil, partido_sigla, partido_nome, situacao, substituindo, mandato_coletivo, url_perfil, url_foto, email, telefones, origem_html, coletado_em`

### `ata_pdf.py`
- Coleta incremental em `src/cmpa/sources/sessoes.py`: pagina `/sessoes_plenarias` até 01/01/2026 (`SESSOES_DESDE`; use `--since` para ir além, o que leva horas porque o site da CMPA é lento), consulta `/sessoes_plenarias/{id}` e baixa apenas PDFs de atas cujo `url` ainda não consta com status `200` no manifesto (`source="sessoes_ata"`).
- `pdfplumber` para extrair texto página a página; PDFs digitalizados sem camada de texto (ex.: sessão `83197` de 2019) levantam `ValueError` para registro em `extract_error` sem abortar o lote.
- Normalização (`normalize_text`):
  - `unicodedata.normalize("NFC")`, troca de espaço não-quebrável (`\u00a0`) e hífen não-quebrável (`\u2011` encontrado nos anais de 2024) por ASCII padrão, remoção de soft-hyphen/BOM (`\u00ad`, `\u200b`, `\ufeff`).
  - Substituição de ligaduras (`ﬁ`→`fi`, `ﬂ`→`fl`, `ﬀ`→`ff`, `ﬃ`→`ffi`, `ﬄ`→`ffl`), reparo pontual de mojibake UTF-8-como-Latin-1 e tabela `BROKEN_CHAR_REPLACEMENTS` para caracteres quebrados (`U+FFFD` / `\ufffd`) em termos de cabeçalho e nomes parlamentares (`Cláudia`, `Márcio`, `Nádia`, `SESSÃO`, `SÉTIMA`, `presença`, etc.).
  - Remoção de rodapés de quebra de página do SEI (`Ata de Sessão Plenária ... SEI ... / pg. N` e `Referência: Processo nº ... SEI nº ...`) que cortam frases entre páginas.
  - Junção de quebras de linha hifenizadas em palavras minúsculas (`moti-\nvo` → `motivo`) preservando próclise/ênclise verbal (`afastou-\nse` → `afastou-se`).
- Saídas em Parquet (`data/extracted/sessoes/{entidade}/part-{sha256[:12]}.parquet`, com colunas de linhagem `_raw_sha256`, `_source_url`, `_parser_version`, `_extracted_at`):
  - `sessao`: `sessao_id, numero, tipo, data, sessao_legislativa, sessao_legislativa_tipo, legislatura, declaratoria, url_relatorio_presenca`
  - `presenca_bruta`: `sessao_id, nome_encontrado, ordem, momento` (`chamada` ou `durante_sessao`)
- Padrões reais verificados nos PDFs (Fases 1 e 3):
  - **2021–2025 (XVIII e início da XIX Legislatura):** cabeçalho em maiúsculas com ou sem o bloco institucional `@3220-4100@` (ausente em atas como `84608` de 08/12/2025): `ATA DA <ORDINAL> SESSÃO <TIPO> [HÍBRIDA|VIRTUAL|PRESENCIAL] DA <ORDINAL> SESSÃO LEGISLATIVA <TIPO> DA <ORDINAL> LEGISLATURA, EM <D>-<M>-<AAAA>.`. Suporta ordinais compostos acima de 100 (ex.: `CENTÉSIMA DÉCIMA SEXTA` = `116` em 08/12/2025) e dia com ordinal (`1º-01-2025`).
  - **Blocos de chamada (2021–2025):**
    - `na qual registraram presença <nomes>.` (ou `registrou presença`, no início da sessão, podendo haver variação `o Presidente` ou `a Presidente`).
    - `Ainda, durante a [sS]essão, registraram presença <nomes>.` (chegadas tardias ao longo da sessão).
    - **Armadilha — abreviações com ponto:** nomes como `Prof. Alex Fraga` e `Engº Comassetto` aparecem na lista; o delimitador de fim de frase ignora pontos após títulos (`Prof.`, `Dr.`, `Sr.`, `Ver.`, etc.).
    - **Armadilha — mandato coletivo:** `Giovani Culau e Coletivo` contém a conjunção `" e "` dentro do nome; o separador de lista protege `e [Mandato ]Coletivo` antes de quebrar por vírgula e pelo `" e "` final.
  - **Sessão de Instalação (ex.: `84406`, 1º-01-2025):** cabeçalho próprio `ATA DA SESSÃO DE INSTALAÇÃO DA DÉCIMA NONA LEGISLATURA, EM 1º-01-2025.` sem número de sessão nem sessão legislativa (`numero=None`, `tipo="instalacao"`), e na listagem HTML apresenta apenas 2 tags `<dd>` em vez de 4.
  - **Sessão Solene (ex.: `84571`, 22-5-2025):** segue o cabeçalho clássico (`ATA DA NONA SESSÃO SOLENE...`), mas sem parágrafo nominal de chamada.
  - **Ata Declaratória (ex.: `84176` em 13-5-2024 e `84477` em 22-5-2025):** título `ATA DECLARATÓRIA DA ...` indicando que `deixou de se reunir a Câmara Municipal`; marca `declaratoria=True`, não possui chamada e não deve gerar ausências.
  - **2026 (XIX Legislatura, layout compacto SEI):** cabeçalho em Title Case `Ata da <N>ª Sessão <Tipo> da <N>ª Sessão Legislativa <Tipo> da <ROMANO> Legislatura. No dia <D> de <mês> de <AAAA>,`; não traz lista nominal no texto (apenas `com <N> presentes em segunda chamada` e a URL `https://votacoes.camarapoa.rs.gov.br/assiduidades?sessao_plenaria_id={sessao_id}`, extraída em `url_relatorio_presenca`).

### `anais_pdf.py`
- Coleta incremental em `src/cmpa/sources/sessoes.py`: aproveita a varredura de `/sessoes_plenarias` e `/sessoes_plenarias/{id}` para baixar PDFs de anais ainda ausentes do manifesto (`source="sessoes_anais"`). Uma sessão que já teve ata baixada continua sendo checada enquanto não houver registro de anais no manifesto.
- Saída `fala_partido` (`data/extracted/sessoes/fala_partido/part-{sha256[:12]}.parquet`, com colunas de linhagem `_raw_sha256`, `_source_url`, `_parser_version`, `_extracted_at`): `sessao_id, data, ordem, nome_encontrado, partido_sigla, cargo` (`vereador`/`vereadora`/`presidente`).
- Reutiliza `extract_pdf_text`, `normalize_text` (com reparo de `U+FFFD` também em nomes em CAIXA ALTA), `extract_sessao_id` e `parse_header` (case-insensitive para cabeçalhos SEI em CAIXA ALTA de 2026) de `ata_pdf.py`.
- Padrão real verificado nas Fases 1 e 3 (`PARSER_VERSION = "1.0.1"`):
  - Cabeçalhos de fala em CAIXA ALTA e Title Case, siglas mistas (`PCdoB`, `Cidadania`, `SOLIDARIEDADE`, `REPUBLICANOS`, `Novo`, `Republicanos`), anotações opcionais antes ou depois da sigla (ex.: `Vereador Roberto Robaina (Requerimento) (PSOL):` na sessão `84685`, `Vereador Jonas Reis (PT) (Requerimento):`, `PRESIDENTE MÁRCIO BINS ELY (PDT) – às 15h34min):`) e erro taquigráfico `PREIDENTE` (`84705`, normalizado para `presidente`).
  - Erro taquigráfico de sigla `PSBD` (`PRESIDENTE MOISÉS BARBOZA (PSBD):` na sessão `84639`) é corrigido para `PSDB` na macro dbt `padronizar_sigla_partido`.
- Filtrar falas de não parlamentares (`SR.`, `SRA.`, `Diretor Legislativo`, `Mestre de Cerimônias`, `(Lê.):`) exigindo o prefixo `VEREADOR`, `VEREADORA` ou `PRES?IDENTE`.
- Só interessa o par nome + partido + cargo + data, não o conteúdo da fala. Anais de atas declaratórias (ex.: `84176`) produzem `0` falas e são marcados como extraídos sem gerar Parquet vazio.

### `assiduidade_html.py`
- Coleta incremental em `src/cmpa/sources/sessoes.py`: durante a varredura de `/sessoes_plenarias`, para cada sessão de 2026+ que não seja `solene` nem `especial`, busca `https://votacoes.camarapoa.rs.gov.br/assiduidades?sessao_plenaria_id={sessao_id}` (`source="sessoes_assiduidade"`), rechecando sessões dos últimos 14 dias sem duplicar brutos em `raw/` quando apenas o timestamp `(gerado em ...)` muda.
- Parser puro em `src/cmpa/parsers/assiduidade_html.py` (`PARSER_VERSION = "1.1.0"`):
  - Entrada: HTML de `/assiduidades?sessao_plenaria_id={sessao_id}` (`Accept: text/html...`).
  - Extrai `sessao_id` (da URL ou do nome `assiduidade_{id}`), `numero`, `tipo` e `data` de `div.ui.small.header`, e apenas as linhas de `table.votacao tbody tr` pertencentes ao `div.ui.list > div.item` cujo `div.titulo_votacao` começa com `"Relatório de Comparecimento"` (`nome_encontrado`, `partido_sigla`, `situacao`, `presente`).
  - Saída `assiduidade_portal` (`data/extracted/sessoes/assiduidade_portal/part-{sha256[:12]}.parquet`, com colunas de linhagem `_raw_sha256`, `_source_url`, `_parser_version`, `_extracted_at`). Arquivos com `tbody` vazio (ex.: `84667`) são marcados como extraídos sem gerar Parquet vazio.

### `processo_html.py`
- Coleta incremental em `src/cmpa/sources/proposicoes.py` (`source="proposicoes"`):
  - **Modo `historico` (execução inicial / `--full` / `--since`):** quando o manifesto ainda não possui registros de `proposicoes`, pagina `/processos?ultima_tramitacao={ano}` (via XHR Rails UJS) para todos os anos da XIX Legislatura (`2025..ano_corrente`), filtrando processos com `ano >= 2025` e baixando `/processos/{id}` (retomada idempotente se já estiver no manifesto).
  - **Modo `recentes` (execuções diárias subsequentes):** varre `/processos?ultima_tramitacao={ano_corrente}` e rebaixa apenas processos novos ou com `ultima_tramitacao` dentro da janela (`recent_days=14`) e `>= downloaded_at`, comparando `content_hash` (sem CSRF) para manter `raw/` imutável e registrar nova versão apenas quando a ficha muda.
- Parser puro em `src/cmpa/parsers/processo_html.py` (`PARSER_VERSION = "1.0.0"`):
  - Saída `proposicao` (`data/extracted/proposicoes/proposicao/part-{sha256[:12]}.parquet`, com colunas de linhagem `_raw_sha256`, `_source_url`, `_parser_version`, `_extracted_at`): `processo_id, numero_processo, tipo, numero, ano, ementa, data_protocolo, situacao, situacao_plenaria, localizacao_atual, data_ultima_tramitacao, autores_bruto, autores[], coautoria_resumida, norma_gerada, virou_lei`.
  - Mantém separados `numero_processo` (ex.: `00725/24`) e o trio `tipo` / `numero` / `ano` da proposição (ex.: `PLL` / `372` / `2024`).
  - `parse_authors`: trata prefixos singulares e plurais (`Ver.`, `Verª`, `Vers.`, `Veras`, `Vereadores`), protege mandatos coletivos (`Giovani Culau e Coletivo`, `Giovani e Coletiv`) e nomes institucionais contendo `"e"`, e registra `coautoria_resumida=True` quando há `"e outros"`/`"e outras"`.
  - `virou_lei` e `norma_gerada`: extraídos da aba `documentos` (`a[href*="/draco/"]`), reconhecendo `Lei nº ...`, `Lei Complementar nº ...` e PDFs `Lei_*.pdf`/`LC_*.pdf` (pois a coluna `Lei` do `/projetos.csv` vem vazia).

### `gastos_json.py`
- Formato escolhido na Fase 1: **JSON** da API `https://portal-api.camarapoa.rs.gov.br/v1/` (conferência de totais mensais via `POST /gastos/comparativos/vereadores`).
- Coleta incremental em `src/cmpa/sources/gastos.py`:
  - Varre mês a mês desde `--since` (padrão `2025-01-01`, início da XIX Legislatura) até a data corrente.
  - Meses fechados (anteriores à janela `recent_months=3`) já registrados com HTTP 200 no manifesto (`source="gastos_setores"` e `source="gastos"`) são pulados sem novas requisições HTTP; apenas os últimos 3 meses são rechecados para capturar lançamentos tardios (como indenização veicular fechada no fim do mês) e deduplicados por `sha256`/`content_hash`.
- Parser puro em `src/cmpa/parsers/gastos_json.py` (`PARSER_VERSION = "1.0.0"`):
  - `parse_br_decimal`: converte valores no formato brasileiro (`1.234,56`, `-R$ 1.496,31`, `(250,50)`) e decimais padrão para `Decimal(12, 2)`, utilizando `formatado.valor` como fallback quando `valor` vier ausente.
  - Saída `gasto_lancamento` (`data/extracted/gastos/gasto_lancamento/part-{sha256[:12]}.parquet`, com colunas de linhagem `_raw_sha256`, `_source_url`, `_parser_version`, `_extracted_at`): `lancamento_id, setor_id, setor_nome, competencia, categoria_id, categoria_codigo, categoria_nome, categoria_raiz_id, categoria_raiz_codigo, categoria_raiz_nome, servico_id, descricao, quantidade, valor, valor_formatado, quota_mes, gastos_mes, economia_mes, created_at`.
  - Valores de despesa vêm negativos em string decimal (`"-1496.31"`) e créditos/estornos positivos; `quantidade` traz quilômetros na indenização de veículo ou unidades de cópias; arquivos com `lancamentos: []` são marcados como extraídos sem gerar Parquet vazio; não há `fornecedor` estruturado.

### `votacoes_html.py` e `votacoes_csv.py`
- Coleta em `src/cmpa/sources/votacoes.py`: percorre `votacoes?filtro=nominais&page=N` (mais recentes primeiro) e para na primeira página que chega antes de `VOTACOES_DESDE` (01/08/2026). Listagens ficam no manifesto como `votacoes_listagem`; CSVs como `votacoes`.
- Só votações de proposição (título com `PROC.`) têm CSV; chamadas, verificações de quórum e eleições são contadas como `skipped_sem_csv` e não são baixadas (o CSV delas devolve erro 500).
- A listagem repete linhas entre páginas e, com isso, deixa votações de fora, sempre as mesmas. Depois de percorrê-la, a coleta abre `/votacoes/{id}` de cada número ausente entre o corte e a votação mais nova (`votacoes_detalhe` no manifesto) e baixa o CSV das nominais de proposição (`recovered` no log). Votações simbólicas usam a mesma numeração, então a maioria dos números ausentes não é perda. Página já lida não é pedida de novo, e 404 é número que não existe. Uma votação perdida acima do maior número listado só aparece na coleta seguinte.
- CSVs com mais de 14 dias já baixados não são pedidos de novo; os recentes são rechecados e só geram nova versão se o conteúdo mudar.
- `votacoes_csv.py` (`PARSER_VERSION = "1.0.0"`) lê o cabeçalho embutido na 3ª coluna (projeto, data, autoria, resultado, horários, link do processo) e uma linha por vereador. Saídas `extracted/votacoes/votacao/` e `extracted/votacoes/voto/` com as colunas de linhagem de sempre. O voto é normalizado para slug (`Não votou` → `nao_votou`).

### `efetividade_pdf.py`
- Coleta em `src/cmpa/sources/efetividade.py`: lê a listagem e verifica todos os PDFs desde 2025 a cada execução (cerca de 30), porque a Câmara pode trocar um relatório já publicado.
- `parse_report` devolve vereadores, registros e sessões. Recusa o PDF se o total de sessões declarado não fechar com as datas ou se houver falta em dia sem sessão.
- `parse_amendment` só guarda o texto do adendo. Adendo novo: ler o PDF, lançar as linhas em `seed_efetividade_adendos.csv` e rodar o dbt. Enquanto isso, `assert_efetividade_adendos_revisados` avisa.
- `parse_report` também guarda as notas de rodapé (desde a versão 1.1.0 do parser). Nota nova, ou com texto diferente, faz `assert_efetividade_notas_revisadas` avisar. Para conferir:
  1. Ver as pendentes: `cd transform && uv run dbt show -s assert_efetividade_notas_revisadas --output json`
  2. Se alguém assumiu ou deixou o mandato no meio do mês, lançar os dias em `seed_efetividade_exercicio.csv`.
  3. Se for licença para cargo público ou fim de mandato, lançar em `seed_afastamentos.csv`. Num retorno, preencher `data_fim` e `arquivo_fim` da linha aberta.
  4. Acrescentar o `nota_hash` em `seed_efetividade_notas_revisadas.csv`, sem copiar o texto da nota.
- Saídas em `extracted/efetividade/{vereador,registro,sessao,nota,adendo}/`.

## Testes

- `tests/fixtures/{fonte}/`: arquivos reais salvos na Fase 1
- Para cada fixture, um `expected.json` com a saída esperada (revisada à mão)
- `pytest` compara `parse(fixture)` com o esperado
- Incluir fixtures com problemas conhecidos: PDF com caractere quebrado, mandato coletivo, nome com apelido, PDF antigo com layout diferente
