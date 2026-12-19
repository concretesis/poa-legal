with

import as (
    select
        ano,
        mes,
        ordem,
        nome_encontrado,
        suplente,
        substituido_encontrado,
        _raw_sha256,
        _source_url,
        _parser_version,
        _extracted_at
    from {{ source('extracted', 'efetividade_vereador') }}
),

-- A Câmara pode trocar o PDF de um mês: vale só a última versão extraída.
logical as (
    select
        cast(ano as integer) as ano,
        cast(mes as integer) as mes,
        cast(ordem as integer) as ordem,
        trim(cast(nome_encontrado as varchar)) as nome_encontrado,
        {{ normalizar_nome('nome_encontrado') }} as nome_normalizado,
        cast(suplente as boolean) as suplente,
        cast(substituido_encontrado as varchar) as substituido_encontrado,
        cast(_raw_sha256 as varchar) as _raw_sha256,
        cast(_source_url as varchar) as _source_url,
        cast(_parser_version as varchar) as _parser_version,
        cast(_extracted_at as timestamptz) as _extracted_at
    from import
    qualify dense_rank() over (
        partition by _source_url
        order by _extracted_at desc, _raw_sha256 desc
    ) = 1
),

final as (
    select * from logical
)

select * from final
