# Qualidade de dados

Três níveis: testes de parser (pytest), testes de modelo (dbt) e checagens de volume (dbt + resumo da execução).

## 1. Parsers (pytest)

Ver `INGESTAO.md`. Fixture real + saída esperada para cada parser.

## 2. Modelos (dbt)

### Obrigatórios em todo modelo
- `unique` + `not_null` na chave
- `relationships` de toda FK para sua dimensão

### Regras de negócio
| Teste | Modelo | Severidade |
|---|---|---|
| Sessão tem data entre 2017-01-01 e hoje | `dim_sessao` | error |
| Sessão ordinária tem ao menos 1 presente | `fct_presenca` | error |
| Presentes por sessão ≤ número de cadeiras (36) | `fct_presenca` | error |
| Presentes por sessão ≥ 5 (abaixo disso, o parser provavelmente falhou) | `fct_presenca` | warn |
| Nenhuma falta do relatório se perde no mart (`assert_efetividade_faltas_preservadas`) | `mart_efetividade_vereador` | error |
| Todo adendo está na seed (`assert_efetividade_adendos_revisados`) | `seed_efetividade_adendos` | warn |
| Toda troca no meio do mês está na seed (`assert_efetividade_trocas_revisadas`) | `seed_efetividade_exercicio` | warn |
| Toda nota de rodapé foi conferida, e todo relatório tem nota lida (`assert_efetividade_notas_revisadas`) | `seed_efetividade_notas_revisadas` | warn |
| Ninguém tem sessão em mês inteiro de licença para cargo público ou depois do fim do mandato (`assert_afastamento_sem_sessao`) | `dim_vereador_afastamento` | warn |
| Períodos de partido não se sobrepõem para o mesmo vereador | `dim_vereador_partido` | error |
| Um único período `atual = true` por vereador | `dim_vereador_partido` | error |
| `int_nomes_nao_resolvidos` vazio | intermediate | warn |
| Valor de gasto > 0 | `fct_gasto` | error |
| Meses com débito iguais nos dois marts de gastos | `mart_cota_vereador` | error |
| Gasto mensal do vereador < 5× a mediana dele (outlier) | `mart_gastos_vereador` | warn |
| Sigla de partido existe na seed | staging | error |

### Volume e atualização
- `source freshness` em todas as sources
- Contagem de sessões por mês dentro do esperado (`dbt_expectations.expect_table_row_count_to_be_between` agrupado), para pegar meses que sumiram

## 3. Resumo da execução

Ao fim de `cmpa run`, gerar `data/run_summary.json`:

```json
{
  "started_at": "...",
  "downloaded": 12,
  "unchanged": 340,
  "extracted": 12,
  "extract_errors": 1,
  "unresolved_names": 3,
  "dbt_status": "pass_with_warnings"
}
```

O workflow publica esse resumo no `$GITHUB_STEP_SUMMARY` e abre uma issue automática se `extract_errors > 0` ou se algum teste `error` falhar.
