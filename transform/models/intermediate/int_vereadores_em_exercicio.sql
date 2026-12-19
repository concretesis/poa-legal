with

import_sessao as (
    select distinct data
    from {{ ref('stg_sessao') }}
),

import_snapshot as (
    select
        vereador_id,
        nome_normalizado,
        situacao,
        substituindo,
        origem_html,
        coletado_em,
        data_coleta,
        _extracted_at
    from {{ ref('stg_vereador_snapshot') }}
),

import_presenca as (
    select
        p.sessao_id,
        p.nome_normalizado,
        s.data
    from {{ ref('stg_presenca_bruta') }} as p
    inner join {{ ref('stg_sessao') }} as s
        on p.sessao_id = s.sessao_id
),

import_fala as (
    select
        nome_normalizado,
        data
    from {{ ref('stg_fala_partido') }}
),

import_assiduidade_portal as (
    select
        nome_normalizado,
        data
    from {{ ref('stg_assiduidade_portal') }}
    where presente
),

nomes_resolvidos as (
    select
        nome_normalizado,
        vereador_id
    from {{ ref('int_nomes_resolvidos') }}
),

snapshots_listagem as (
    select
        vereador_id,
        nome_normalizado,
        situacao,
        substituindo,
        data_coleta,
        coletado_em,
        _extracted_at
    from import_snapshot
    where origem_html = 'listagem'
    qualify row_number() over (
        partition by data_coleta, vereador_id
        order by coletado_em desc, _extracted_at desc
    ) = 1
),

snapshot_nomes as (
    select
        vereador_id,
        nome_normalizado
    from import_snapshot
    qualify row_number() over (
        partition by vereador_id
        order by coletado_em desc, _extracted_at desc
    ) = 1
),

substituicoes as (
    select distinct
        sl.vereador_id as suplente_id,
        coalesce(r.vereador_id, sn.vereador_id) as titular_id
    from snapshots_listagem as sl
    left join nomes_resolvidos as r
        on {{ normalizar_nome('sl.substituindo') }} = r.nome_normalizado
    left join snapshot_nomes as sn
        on {{ normalizar_nome('sl.substituindo') }} = sn.nome_normalizado
    where sl.substituindo is not null
        and coalesce(r.vereador_id, sn.vereador_id) is not null
),

datas_alvo as (
    select data from import_sessao
    union
    select distinct data_coleta as data from snapshots_listagem
),

atividade_direta as (
    select distinct
        r.vereador_id,
        p.data
    from import_presenca as p
    inner join nomes_resolvidos as r
        on p.nome_normalizado = r.nome_normalizado

    union

    select distinct
        r.vereador_id,
        f.data
    from import_fala as f
    inner join nomes_resolvidos as r
        on f.nome_normalizado = r.nome_normalizado

    union

    select distinct
        r.vereador_id,
        ap.data
    from import_assiduidade_portal as ap
    inner join nomes_resolvidos as r
        on ap.nome_normalizado = r.nome_normalizado

    union

    select distinct
        sl.vereador_id,
        sl.data_coleta as data
    from snapshots_listagem as sl
    where sl.situacao in ('titular', 'suplente_em_exercicio')
),

atividade_ordenada as (
    select
        vereador_id,
        data,
        lag(data) over (partition by vereador_id order by data) as data_anterior
    from atividade_direta
),

atividade_com_stint as (
    select
        vereador_id,
        data,
        sum(
            case
                when data_anterior is null or date_diff('day', data_anterior, data) > 60 then 1
                else 0
            end
        ) over (partition by vereador_id order by data) as stint_id
    from atividade_ordenada
),

periodos_ativos as (
    select
        vereador_id,
        stint_id,
        min(data) as stint_inicio,
        max(data) as stint_fim
    from atividade_com_stint
    group by vereador_id, stint_id
),

primeiro_snapshot as (
    select min(data_coleta) as min_data_snapshot
    from snapshots_listagem
),

exercicio_historico as (
    select
        d.data,
        pa.vereador_id,
        case
            when at_dir.vereador_id is not null then 'atividade_sessao'
            else 'inferido_periodo_ativo'
        end as fonte_exercicio
    from datas_alvo as d
    cross join primeiro_snapshot as ps
    inner join periodos_ativos as pa
        on d.data between pa.stint_inicio and pa.stint_fim
    left join atividade_direta as at_dir
        on pa.vereador_id = at_dir.vereador_id
        and d.data = at_dir.data
    where (ps.min_data_snapshot is null or d.data < ps.min_data_snapshot)
        and not exists (
            select 1
            from substituicoes as sub
            inner join atividade_direta as sup_at
                on sub.suplente_id = sup_at.vereador_id
                and d.data = sup_at.data
            left join atividade_direta as tit_at
                on sub.titular_id = tit_at.vereador_id
                and d.data = tit_at.data
            where sub.titular_id = pa.vereador_id
                and tit_at.vereador_id is null
        )
),

datas_snapshot_vigente as (
    select
        d.data,
        max(sc.data_coleta) as data_coleta_vigente
    from datas_alvo as d
    cross join primeiro_snapshot as ps
    inner join (select distinct data_coleta from snapshots_listagem) as sc
        on sc.data_coleta <= d.data
    where ps.min_data_snapshot is not null
        and d.data >= ps.min_data_snapshot
    group by d.data
),

exercicio_snapshot_bruto as (
    select
        dsv.data,
        sl.vereador_id,
        'snapshot_site' as fonte_exercicio
    from datas_snapshot_vigente as dsv
    inner join snapshots_listagem as sl
        on dsv.data_coleta_vigente = sl.data_coleta
    where sl.situacao in ('titular', 'suplente_em_exercicio')

    union all

    select
        ad.data,
        ad.vereador_id,
        'atividade_sessao' as fonte_exercicio
    from atividade_direta as ad
    cross join primeiro_snapshot as ps
    inner join datas_alvo as d
        on ad.data = d.data
    where ps.min_data_snapshot is not null
        and ad.data >= ps.min_data_snapshot
),

exercicio_snapshot as (
    select
        data,
        vereador_id,
        fonte_exercicio
    from exercicio_snapshot_bruto
    qualify row_number() over (
        partition by data, vereador_id
        order by case when fonte_exercicio = 'snapshot_site' then 1 else 2 end
    ) = 1
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['data', 'vereador_id']) }} as exercicio_sk,
        data,
        {{ dbt_utils.generate_surrogate_key(['data']) }} as data_sk,
        vereador_id,
        {{ dbt_utils.generate_surrogate_key(['vereador_id']) }} as vereador_sk,
        fonte_exercicio
    from (
        select data, vereador_id, fonte_exercicio from exercicio_historico
        union all
        select data, vereador_id, fonte_exercicio from exercicio_snapshot
    )
),

final as (
    select
        exercicio_sk,
        data,
        data_sk,
        vereador_id,
        vereador_sk,
        fonte_exercicio
    from logical
)

select * from final
