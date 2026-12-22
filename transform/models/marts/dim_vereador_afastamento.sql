-- Lançado à mão a partir das notas dos relatórios. O texto da nota não sai daqui: ela pode citar
-- saúde ou processo judicial, e o site leva ao PDF em vez de resumir.
with

import as (
    select
        vereador_id,
        data_inicio,
        data_fim,
        tipo,
        cargo,
        arquivo_inicio,
        arquivo_fim
    from {{ ref('seed_afastamentos') }}
),

relatorios as (
    select
        mes,
        url_relatorio,
        regexp_extract(url_relatorio, '[^/]+$') as arquivo
    from {{ ref('dim_relatorio_efetividade') }}
),

final as (
    select
        {{ dbt_utils.generate_surrogate_key(['i.vereador_id', 'i.data_inicio', 'i.tipo']) }}
            as afastamento_sk,
        v.vereador_sk,
        i.vereador_id,
        i.data_inicio,
        i.data_fim,
        i.tipo,
        i.cargo,
        ri.mes as mes_relatorio_inicio,
        ri.url_relatorio as url_inicio,
        rf.mes as mes_relatorio_fim,
        rf.url_relatorio as url_fim
    from import as i
    left join {{ ref('dim_vereador') }} as v
        on i.vereador_id = v.vereador_id
    left join relatorios as ri
        on i.arquivo_inicio = ri.arquivo
    left join relatorios as rf
        on i.arquivo_fim = rf.arquivo
)

select * from final
