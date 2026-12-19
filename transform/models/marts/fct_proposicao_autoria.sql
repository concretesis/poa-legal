with

import_autores as (
    select
        proposicao_sk,
        processo_id,
        nome_normalizado,
        ordem_autor,
        autor_principal,
        tipo_autor,
        _raw_sha256
    from {{ ref('int_proposicao_autores') }}
    where tipo_autor = 'vereador'
),

import_nomes_resolvidos as (
    select
        nome_normalizado,
        vereador_id,
        vereador_sk
    from {{ ref('int_nomes_resolvidos') }}
),

import_proposicao as (
    select
        proposicao_sk,
        data_sk
    from {{ ref('dim_proposicao') }}
),

deduplicado as (
    select
        a.proposicao_sk,
        r.vereador_sk,
        p.data_sk,
        cast(bool_or(a.autor_principal) as boolean) as autor_principal,
        cast(min(a.ordem_autor) as integer) as ordem_autor,
        min(a._raw_sha256) as _raw_sha256
    from import_autores as a
    inner join import_nomes_resolvidos as r
        on a.nome_normalizado = r.nome_normalizado
    inner join import_proposicao as p
        on a.proposicao_sk = p.proposicao_sk
    group by a.proposicao_sk, r.vereador_sk, p.data_sk
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['proposicao_sk', 'vereador_sk']) }} as proposicao_autoria_sk,
        proposicao_sk,
        vereador_sk,
        data_sk,
        autor_principal,
        ordem_autor,
        _raw_sha256
    from deduplicado
),

final as (
    select
        proposicao_autoria_sk,
        proposicao_sk,
        vereador_sk,
        data_sk,
        autor_principal,
        ordem_autor,
        _raw_sha256
    from logical
)

select
    proposicao_autoria_sk,
    proposicao_sk,
    vereador_sk,
    data_sk,
    autor_principal,
    ordem_autor,
    _raw_sha256
from final
