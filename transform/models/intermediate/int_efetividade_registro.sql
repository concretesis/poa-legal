with

import_registro as (
    select
        nome_normalizado,
        registro,
        data,
        quantidade,
        _source_url
    from {{ ref('stg_efetividade_registro') }}
),

nomes_resolvidos as (
    select
        nome_normalizado,
        vereador_id
    from {{ ref('int_nomes_resolvidos') }}
),

correcoes as (
    select
        s.vereador_id,
        cast(s.data_inicio as date) as data_inicio,
        cast(s.data_fim as date) as data_fim,
        s.registro_cancelado,
        s.registro_novo,
        a._source_url
    from {{ ref('seed_efetividade_adendos') }} as s
    inner join {{ ref('stg_efetividade_adendo') }} as a
        on s.arquivo = a.arquivo
),

originais as (
    select
        n.vereador_id,
        r.registro,
        r.data,
        r.quantidade,
        r._source_url,
        false as corrigido_por_adendo
    from import_registro as r
    inner join nomes_resolvidos as n
        on r.nome_normalizado = n.nome_normalizado
    -- O adendo tira o registro; "falta" vale para qualquer tipo de falta.
    where not exists (
        select 1
        from correcoes as c
        where c.vereador_id = n.vereador_id
            and r.data between c.data_inicio and c.data_fim
            and starts_with(r.registro, c.registro_cancelado)
    )
),

novos as (
    select
        c.vereador_id,
        c.registro_novo as registro,
        cast(unnest(generate_series(c.data_inicio, c.data_fim, interval 1 day)) as date) as data,
        1 as quantidade,
        c._source_url,
        true as corrigido_por_adendo
    from correcoes as c
    where c.registro_novo is not null
),

unidos as (
    select * from originais
    union all
    select * from novos
),

-- Suplente que substitui duas pessoas no mês aparece em duas linhas, às vezes com dias repetidos.
logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['vereador_id', 'data', 'registro']) }} as registro_sk,
        vereador_id,
        {{ dbt_utils.generate_surrogate_key(['vereador_id']) }} as vereador_sk,
        data,
        registro,
        quantidade,
        corrigido_por_adendo,
        _source_url
    from unidos
    qualify row_number() over (
        partition by vereador_id, data, registro
        order by quantidade desc, corrigido_por_adendo desc
    ) = 1
),

final as (
    select * from logical
)

select * from final
