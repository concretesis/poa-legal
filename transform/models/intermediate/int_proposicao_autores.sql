with

import as (
    select
        proposicao_sk,
        processo_id,
        data_protocolo,
        autores,
        _raw_sha256
    from {{ ref('stg_proposicao') }}
),

explodido as (
    select
        proposicao_sk,
        processo_id,
        data_protocolo,
        unnest(autores) as autor_encontrado,
        generate_subscripts(autores, 1) as ordem_autor,
        _raw_sha256
    from import
),

normalizado as (
    select
        proposicao_sk,
        processo_id,
        data_protocolo,
        trim(cast(autor_encontrado as varchar)) as autor_encontrado,
        {{ normalizar_nome('autor_encontrado') }} as nome_normalizado,
        cast(ordem_autor as integer) as ordem_autor,
        cast(ordem_autor = 1 as boolean) as autor_principal,
        _raw_sha256
    from explodido
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['processo_id', 'ordem_autor']) }} as proposicao_autor_bruto_sk,
        proposicao_sk,
        processo_id,
        data_protocolo,
        autor_encontrado,
        nome_normalizado,
        ordem_autor,
        autor_principal,
        case
            when nome_normalizado in (
                'governo municipal',
                'executivo municipal',
                'prefeito municipal',
                'poder executivo',
                'mesa diretora',
                'plenario',
                'iniciativa popular',
                'cece',
                'uniao das associacoes de moradores de porto alegre'
            )
            or regexp_matches(
                nome_normalizado,
                '(^|\b)(comissao|bancada|lideranca|frente parlamentar|procuradoria|corregedoria|ouvidoria|tribunal|conselho municipal|cpi)\b'
            )
            then 'institucional'
            else 'vereador'
        end as tipo_autor,
        _raw_sha256
    from normalizado
),

final as (
    select
        proposicao_autor_bruto_sk,
        proposicao_sk,
        processo_id,
        data_protocolo,
        autor_encontrado,
        nome_normalizado,
        ordem_autor,
        autor_principal,
        tipo_autor,
        _raw_sha256
    from logical
)

select * from final
