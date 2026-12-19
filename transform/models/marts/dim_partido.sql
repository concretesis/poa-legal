with

import as (
    select
        sigla,
        nome,
        observacoes
    from {{ ref('seed_partidos') }}
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['sigla']) }} as partido_sk,
        sigla,
        nome,
        nullif(trim(observacoes), '') as observacoes
    from import
),

final as (
    select
        partido_sk,
        sigla,
        nome,
        observacoes
    from logical
)

select
    partido_sk,
    sigla,
    nome,
    observacoes
from final
