with

import as (
    select
        vereador_partido_sk,
        vereador_sk,
        vereador_id,
        partido_sk,
        partido_sigla,
        valido_de,
        valido_ate,
        atual,
        fonte_evidencia
    from {{ ref('int_vereador_partido_periodos') }}
),

logical as (
    select
        vereador_partido_sk,
        vereador_sk,
        vereador_id,
        partido_sk,
        partido_sigla,
        valido_de,
        valido_ate,
        atual,
        fonte_evidencia
    from import
),

final as (
    select
        vereador_partido_sk,
        vereador_sk,
        vereador_id,
        partido_sk,
        partido_sigla,
        valido_de,
        valido_ate,
        atual,
        fonte_evidencia
    from logical
)

select
    vereador_partido_sk,
    vereador_sk,
    vereador_id,
    partido_sk,
    partido_sigla,
    valido_de,
    valido_ate,
    atual,
    fonte_evidencia
from final
