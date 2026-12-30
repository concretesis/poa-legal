{{ config(severity = 'warn') }}

-- O resultado é texto livre no portal. Um texto novo cai em "outro" e precisa ser lido: se não for
-- uma votação válida, acrescentar o padrão em dim_votacao.
select
    votacao_id,
    data,
    titulo,
    resultado,
    url_votacao
from {{ ref('dim_votacao') }}
where resultado_categoria = 'outro'
