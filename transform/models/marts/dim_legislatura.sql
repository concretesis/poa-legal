with

import as (
    select
        legislatura,
        romano,
        data_inicio,
        data_fim
    from {{ ref('seed_legislaturas') }}
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['legislatura']) }} as legislatura_sk,
        cast(legislatura as integer) as legislatura,
        cast(romano as varchar) as romano,
        cast(data_inicio as date) as data_inicio,
        cast(data_fim as date) as data_fim
    from import
),

final as (
    select
        legislatura_sk,
        legislatura,
        romano,
        data_inicio,
        data_fim
    from logical
)

select
    legislatura_sk,
    legislatura,
    romano,
    data_inicio,
    data_fim
from final
