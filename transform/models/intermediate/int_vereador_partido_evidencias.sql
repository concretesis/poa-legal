with

import_snapshot as (
    select
        vereador_id,
        partido_sigla,
        data_coleta
    from {{ ref('stg_vereador_snapshot') }}
),

import_fala as (
    select
        nome_normalizado,
        partido_sigla,
        data
    from {{ ref('stg_fala_partido') }}
),

nomes_resolvidos as (
    select
        nome_normalizado,
        vereador_id
    from {{ ref('int_nomes_resolvidos') }}
),

evidencias_snapshot as (
    select
        vereador_id,
        partido_sigla,
        data_coleta as data,
        'snapshot_site' as fonte,
        cast(count(*) as integer) as qtd_ocorrencias
    from import_snapshot
    group by vereador_id, partido_sigla, data_coleta
),

evidencias_anais as (
    select
        r.vereador_id,
        f.partido_sigla,
        f.data,
        'anais' as fonte,
        cast(count(*) as integer) as qtd_ocorrencias
    from import_fala as f
    inner join nomes_resolvidos as r
        on f.nome_normalizado = r.nome_normalizado
    group by r.vereador_id, f.partido_sigla, f.data
),

uniao as (
    select
        vereador_id,
        partido_sigla,
        data,
        fonte,
        qtd_ocorrencias
    from evidencias_snapshot

    union all

    select
        vereador_id,
        partido_sigla,
        data,
        fonte,
        qtd_ocorrencias
    from evidencias_anais
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['vereador_id', 'partido_sigla', 'data', 'fonte']) }} as evidencia_sk,
        vereador_id,
        {{ dbt_utils.generate_surrogate_key(['vereador_id']) }} as vereador_sk,
        partido_sigla,
        {{ dbt_utils.generate_surrogate_key(['partido_sigla']) }} as partido_sk,
        data,
        fonte,
        qtd_ocorrencias
    from uniao
),

final as (
    select
        evidencia_sk,
        vereador_id,
        vereador_sk,
        partido_sigla,
        partido_sk,
        data,
        fonte,
        qtd_ocorrencias
    from logical
)

select * from final
