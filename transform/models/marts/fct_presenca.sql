with

import as (
    select
        presenca_sk,
        sessao_sk,
        vereador_sk,
        data_sk,
        presente,
        momento,
        fonte,
        _raw_sha256
    from {{ ref('int_presenca_completa') }}
),

logical as (
    select
        presenca_sk,
        sessao_sk,
        vereador_sk,
        data_sk,
        presente,
        momento,
        fonte,
        _raw_sha256
    from import
),

final as (
    select
        presenca_sk,
        sessao_sk,
        vereador_sk,
        data_sk,
        presente,
        momento,
        fonte,
        _raw_sha256
    from logical
)

select
    presenca_sk,
    sessao_sk,
    vereador_sk,
    data_sk,
    presente,
    momento,
    fonte,
    _raw_sha256
from final
