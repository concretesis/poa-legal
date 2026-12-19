with

import as (
    select
        registro_sk,
        vereador_sk,
        data,
        registro,
        quantidade,
        corrigido_por_adendo,
        _source_url
    from {{ ref('int_efetividade_registro') }}
    -- O período do suplente define quem estava em exercício; não é uma ocorrência.
    where registro != 'substituicao'
),

final as (
    select
        registro_sk as efetividade_sk,
        vereador_sk,
        {{ dbt_utils.generate_surrogate_key(['data']) }} as data_sk,
        data,
        registro,
        quantidade,
        corrigido_por_adendo,
        _source_url as url_fonte
    from import
)

select * from final
