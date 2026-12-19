with

import as (
    select
        vereador_id,
        partido_sigla,
        data,
        fonte,
        qtd_ocorrencias
    from {{ ref('int_vereador_partido_evidencias') }}
),

totais_vereador_partido as (
    select
        vereador_id,
        partido_sigla,
        sum(qtd_ocorrencias) as total_historico,
        bool_or(fonte = 'snapshot_site') as confirmado_snapshot
    from import
    group by vereador_id, partido_sigla
),

agregado_dia as (
    select
        vereador_id,
        data,
        partido_sigla,
        bool_or(fonte = 'snapshot_site') as tem_snapshot,
        sum(qtd_ocorrencias) as ocorrencias_dia,
        case
            when bool_or(fonte = 'snapshot_site') then 'snapshot_site'
            else 'anais'
        end as fonte_dia
    from import
    group by vereador_id, data, partido_sigla
),

partido_por_dia as (
    select
        ad.vereador_id,
        ad.data,
        ad.partido_sigla,
        ad.ocorrencias_dia,
        ad.fonte_dia
    from agregado_dia as ad
    inner join totais_vereador_partido as tvp
        on ad.vereador_id = tvp.vereador_id
        and ad.partido_sigla = tvp.partido_sigla
    qualify row_number() over (
        partition by ad.vereador_id, ad.data
        order by
            ad.tem_snapshot desc,
            ad.ocorrencias_dia desc,
            tvp.confirmado_snapshot desc,
            tvp.total_historico desc,
            ad.partido_sigla asc
    ) = 1
),

evidencias_vizinhas as (
    select
        vereador_id,
        data,
        partido_sigla,
        ocorrencias_dia,
        fonte_dia,
        lag(partido_sigla) over (partition by vereador_id order by data) as prev_partido,
        lead(partido_sigla) over (partition by vereador_id order by data) as next_partido
    from partido_por_dia
),

evidencias_suavizadas as (
    select
        vereador_id,
        data,
        case
            when fonte_dia = 'anais'
                and prev_partido is not null
                and prev_partido = next_partido
                and partido_sigla <> prev_partido
                then prev_partido
            else partido_sigla
        end as partido_sigla,
        ocorrencias_dia,
        fonte_dia
    from evidencias_vizinhas
),

marcacao_ilhas as (
    select
        vereador_id,
        data,
        partido_sigla,
        ocorrencias_dia,
        fonte_dia,
        lag(partido_sigla) over (partition by vereador_id order by data) as partido_anterior
    from evidencias_suavizadas
),

ilhas as (
    select
        vereador_id,
        data,
        partido_sigla,
        ocorrencias_dia,
        fonte_dia,
        sum(
            case
                when partido_anterior is null or partido_anterior <> partido_sigla then 1
                else 0
            end
        ) over (partition by vereador_id order by data) as periodo_seq
    from marcacao_ilhas
),

periodos_agregados as (
    select
        vereador_id,
        periodo_seq,
        partido_sigla,
        min(data) as valido_de,
        max(data) as ultima_evidencia,
        cast(count(*) as integer) as dias_com_evidencia,
        cast(sum(ocorrencias_dia) as integer) as total_evidencias,
        case
            when bool_or(fonte_dia = 'snapshot_site') then 'snapshot_site'
            else 'anais'
        end as fonte_evidencia
    from ilhas
    group by vereador_id, periodo_seq, partido_sigla
),

periodos_scd2 as (
    select
        vereador_id,
        partido_sigla,
        valido_de,
        lead(valido_de) over (partition by vereador_id order by valido_de) as prox_valido_de,
        ultima_evidencia,
        dias_com_evidencia,
        total_evidencias,
        fonte_evidencia
    from periodos_agregados
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['vereador_id', 'partido_sigla', 'valido_de']) }} as vereador_partido_sk,
        vereador_id,
        {{ dbt_utils.generate_surrogate_key(['vereador_id']) }} as vereador_sk,
        partido_sigla,
        {{ dbt_utils.generate_surrogate_key(['partido_sigla']) }} as partido_sk,
        valido_de,
        cast(
            case
                when prox_valido_de is not null then prox_valido_de - interval 1 day
                else null
            end as date
        ) as valido_ate,
        cast(prox_valido_de is null as boolean) as atual,
        fonte_evidencia,
        ultima_evidencia,
        dias_com_evidencia,
        total_evidencias
    from periodos_scd2
),

final as (
    select
        vereador_partido_sk,
        vereador_id,
        vereador_sk,
        partido_sigla,
        partido_sk,
        valido_de,
        valido_ate,
        atual,
        fonte_evidencia,
        ultima_evidencia,
        dias_com_evidencia,
        total_evidencias
    from logical
)

select * from final
