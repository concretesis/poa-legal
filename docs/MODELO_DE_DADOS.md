# Modelo de dados

Modelo dimensional (Kimball). Chaves substitutas (`*_sk`) são hashes gerados com `dbt_utils.generate_surrogate_key`. Chaves naturais (`*_id`) vêm da fonte.

## Diagrama

```
                  dim_legislatura
                        │
 dim_partido ── dim_vereador_partido (SCD2) ── dim_vereador
                                                │
        ┌───────────────┬───────────────────────┼──────────────┐
        │               │                       │              │
  fct_presenca    fct_proposicao_autoria    fct_gasto     fct_voto
  fct_efetividade
        │               │
   dim_sessao     dim_proposicao
        │
     dim_data  (usada por todos os fatos)
```

## Dimensões

### `dim_vereador`
Uma linha por pessoa que exerceu mandato.

| Coluna | Tipo | Descrição |
|---|---|---|
| vereador_sk | varchar | Chave substituta |
| vereador_id | varchar | ID da CMPA (ou slug do nome, se não houver ID) |
| nome_parlamentar | varchar | Nome usado na Câmara ("Moisés Maluco do Bem") |
| nome_normalizado | varchar | Minúsculo, sem acento, para joins |
| mandato_coletivo | boolean | Se é mandato coletivo |
| url_perfil | varchar | Página na CMPA |
| url_foto | varchar | |
| email | varchar | e-mail institucional do gabinete; nulo quando não há perfil coletado ou o perfil não traz o endereço |
| primeira_aparicao | date | Primeira sessão em que aparece |
| ultima_aparicao | date | |

### `dim_partido`
| Coluna | Tipo | Descrição |
|---|---|---|
| partido_sk | varchar | |
| sigla | varchar | "PSOL", "MDB" |
| nome | varchar | Seed manual |

### `dim_vereador_partido` (SCD tipo 2)
Histórico de filiação. Montada a partir de: (1) snapshots da página de vereadores, (2) partido declarado nas falas dos anais.

| Coluna | Tipo | Descrição |
|---|---|---|
| vereador_sk | varchar | |
| partido_sk | varchar | |
| valido_de | date | Primeira evidência nesse partido |
| valido_ate | date | Null se atual |
| atual | boolean | |
| fonte_evidencia | varchar | `snapshot_site` ou `anais` |

### `dim_vereador_afastamento`
Licenças para cargo público e fins de mandato que explicam a falta de sessões no perfil. Colunas: afastamento_sk, vereador_sk, vereador_id, data_inicio, data_fim (nula quando nenhum relatório informa o retorno), tipo, cargo (só quando a nota informa), mes_relatorio_inicio, url_inicio, mes_relatorio_fim, url_fim. Vem de `seed_afastamentos.csv`, lançada à mão. O tipo `nota_relatorio` só leva ao PDF: serve para notas que o site não deve resumir, como as de processo judicial. Licença de saúde não entra.

### `dim_sessao`
| Coluna | Tipo | Descrição |
|---|---|---|
| sessao_sk | varchar | |
| sessao_id | varchar | ID na URL do PDF (`84398`) |
| numero | int | 36 |
| tipo | varchar | `ordinaria`, `extraordinaria`, `solene`, `especial` |
| data | date | |
| sessao_legislativa | int | |
| legislatura | int | Ex.: 18 (XVIII) |
| url_ata | varchar | |
| url_anais | varchar | |

### `dim_proposicao`
| Coluna | Tipo | Descrição |
|---|---|---|
| proposicao_sk | varchar | |
| processo_id | varchar | ID em `/processos/{id}` |
| numero_processo | varchar | "1118/23" |
| tipo_sigla | varchar | `PLL`, `PLCL`, `PLE`, `IND`, `REQ`... |
| tipo_nome | varchar | Seed de tipos |
| numero | int | |
| ano | int | |
| ementa | varchar | |
| data_protocolo | date | |
| situacao | varchar | Situação na listagem mais recente; nula para quem não está nela. Titular citado em `substituindo` vira `licenciado` já em `stg_vereador_snapshot` |
| virou_lei | boolean | |

### `dim_legislatura`, `dim_data`
Seeds/geradas. `dim_data` com dia, mês, ano, dia da semana e flag de dia útil.

## Fatos

### `fct_efetividade`
Grão: um registro oficial de um vereador em um dia (falta em sessão ou comissão, licença, justificativa). Colunas: efetividade_sk, vereador_sk, data_sk, data, registro, quantidade (registros iguais no mesmo dia), corrigido_por_adendo, url_fonte (PDF do relatório ou do adendo). É a fonte das faltas do site.

### `dim_relatorio_efetividade`
Grão: um mês com relatório publicado. Total de sessões, ordinárias, extraordinárias, url_relatorio e url_adendo.

### `fct_presenca`
Grão: **um vereador em uma sessão**. Lista de comparecimento, mantida só no warehouse: **não mede falta** e não alimenta o site (ver `FONTES.md`, Fonte 6).

| Coluna | Tipo | Descrição |
|---|---|---|
| sessao_sk | varchar | |
| vereador_sk | varchar | |
| data_sk | varchar | |
| presente | boolean | |
| fonte | varchar | `ata` |
| _raw_sha256 | varchar | Rastreabilidade até o PDF |

Ausências são inferidas: vereadores em exercício na data que não aparecem na chamada. Por isso depende de saber quem estava em exercício (`int_vereadores_em_exercicio`). Documentar a regra no YAML.

### `fct_proposicao_autoria`
Grão: **um autor em uma proposição** (proposições podem ter coautoria).

| Coluna | Tipo |
|---|---|
| proposicao_sk | varchar |
| vereador_sk | varchar |
| data_sk | varchar |
| autor_principal | boolean |

### `fct_gasto`
Grão: **um lançamento de débito de gasto na QBM** (`tipo_lancamento = 'despesa'`, sempre com `valor > 0`). Créditos mensais e estornos/ajustes positivos permanecem em `stg_gasto` e são abatidos no agregado mensal `mart_gastos_vereador`. Os valores refletem consumos/débitos apropriados na cota mensal (`regime_contabil = 'debito_qbm'`), não empenhos ou pagamentos orçamentários; `fornecedor` é nulo porque a API não fornece campo estruturado.

| Coluna | Tipo | Descrição |
|---|---|---|
| gasto_sk | varchar | Chave substituta do lançamento |
| lancamento_id | bigint | ID do lançamento na portal-api |
| vereador_sk | varchar | FK para `dim_vereador` |
| data_sk | varchar | FK para `dim_data` (dia 1 da competência) |
| competencia | date | Dia 1 do mês de competência |
| setor_id | bigint | ID do gabinete na portal-api |
| categoria | varchar | Categoria raiz (`categoria_raiz_nome`) |
| subcategoria | varchar | Subcategoria (`categoria_nome`) |
| categoria_codigo | varchar | Código hierárquico da categoria |
| fornecedor | varchar | Nulo na fonte de QBM (sem campo estruturado) |
| descricao | varchar | Descrição livre do lançamento |
| quantidade | bigint | Quilômetros indenizados ou unidades |
| valor | decimal(12,2) | Valor positivo da despesa (`> 0`) |
| regime_contabil | varchar | `debito_qbm` |
| created_at | timestamptz | Timestamp de criação na API |
| url_origem | varchar | URL na portal-api |
| _raw_sha256 | varchar | Rastreabilidade até o JSON bruto |

### `dim_votacao`
Grão: uma votação nominal de proposição (projeto ou emenda) a partir de 01/08/2026. Colunas principais: votacao_sk, votacao_id, data, titulo, tipo_sigla, numero, numero_processo, emenda, e_emenda, ementa e tipo_nome (de `dim_proposicao`), autoria, resultado, resultado_categoria (`aprovado`, `rejeitado`, `veto`, `invalida` para votação anulada ou chamada para a ordem do dia, `outro` para texto não reconhecido), hora_inicio, hora_fim, processo_id, proposicao_sk, contagens (votos_sim, votos_nao, votos_abstencao, votos_nao_votou, votos_ausente, votos_outros, total_registros), url_votacao, url_processo. Chamadas, verificações de quórum e eleições internas ficam de fora (não têm exportação CSV).

### `fct_voto`
Grão: um vereador em uma votação válida (as `invalida` de `dim_votacao` ficam de fora). Colunas: voto_sk, votacao_sk, vereador_sk (resolvido por `int_nomes_resolvidos`), votacao_id, data, nome_encontrado, partido_sigla, voto (`sim`, `nao`, `abstencao`, `nao_votou`, `ausente`, `justificado`, `representacao_externa`...), voto_original, votou_com_resultado (sim em aprovada ou não em rejeitada; nulo fora de sim/não, em veto ou em resultado `outro`).

### `mart_votos_vereador`
Grão: um vereador. Contagens por tipo de voto, taxa_participacao (sim, não ou abstenção sobre as votações em que o nome aparece) e taxa_alinhamento_resultado.

## Marts para o dashboard

| Modelo | Grão | Uso |
|---|---|---|
| `mart_efetividade_vereador` | vereador × mês | Sessões do período, em licença, justificadas e devidas; faltas em ordinárias, extraordinárias e comissões |
| `mart_producao_legislativa` | vereador × ano × tipo | Contagem de proposições e % que virou lei |
| `mart_gastos_vereador` | vereador × mês × categoria | Evolução de gastos (`valor_bruto`, `valor_estornos`, `valor_total`, `total_mes_vereador`, `gastos_mes_portal`, `quota_mes`) |
| `mart_cota_vereador` | vereador × mês | Cota e gasto informados pela Câmara, com os meses sem débito (`quota_mes`, `gastos_mes_portal`, `qtd_debitos`): separa gasto zero de falta de registro |
| `mart_perfil_vereador` | vereador | Página de perfil com todos os indicadores |

## Seeds

| Seed | Conteúdo |
|---|---|
| `seed_vereador_apelidos.csv` | `nome_encontrado, vereador_id`: todas as grafias vistas nos PDFs apontando para o vereador certo. **Peça central da resolução de nomes.** |
| `seed_partidos.csv` | sigla, nome, observações (fusões: ex. PTB + PROS → PRD) |
| `seed_tipos_proposicao.csv` | sigla, nome, descrição |
| `seed_legislaturas.csv` | número, início, fim |
| `seed_efetividade_adendos.csv` | Correções dos adendos aos relatórios de efetividade, lançadas à mão a partir de cada PDF |
| `seed_efetividade_exercicio.csv` | Trocas de titular e suplente no meio do mês, descritas nas notas de rodapé dos relatórios |
| `seed_efetividade_notas_revisadas.csv` | Notas de rodapé já conferidas, pelo hash do texto (nunca o texto: ver `FONTES.md`) |
| `seed_afastamentos.csv` | Licenças para cargo público e fins de mandato, com o PDF que informa cada data |
| `seed_meses_pt.csv` | `JAN`→1 ... `DEZ`→12 |

## Resolução de nomes (o problema mais difícil)

1. Normalizar: minúsculo, sem acento, sem prefixos (`ver.`, `ver.ª`, `vereador`, `vereadora`, `presidente`), sem partido entre parênteses.
2. Buscar na `seed_vereador_apelidos`.
3. Se não achar, tentar match aproximado (`rapidfuzz`, score ≥ 92) contra os vereadores em exercício na data.
4. O que não casar vai para `int_nomes_nao_resolvidos`. Um teste falha (severidade `warn`) se essa tabela tiver linhas. Resolver = adicionar a grafia na seed.
