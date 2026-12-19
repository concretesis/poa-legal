{{ config(severity = 'warn') }}

select
    nome_normalizado,
    exemplo_nome_encontrado,
    total_ocorrencias,
    ocorrencias_presenca,
    ocorrencias_fala,
    ocorrencias_proposicao,
    primeira_sessao_id,
    primeiro_processo_id
from {{ ref('int_nomes_nao_resolvidos') }}
