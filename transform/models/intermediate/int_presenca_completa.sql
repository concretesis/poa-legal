with

import_sessao as (
    select
        sessao_sk,
        sessao_id,
        tipo,
        data,
        declaratoria,
        _raw_sha256
    from {{ ref('stg_sessao') }}
),

import_presenca_ata as (
    select
        sessao_id,
        nome_normalizado,
        momento,
        _raw_sha256
    from {{ ref('stg_presenca_bruta') }}
),

import_assiduidade_portal as (
    select
        sessao_id,
        nome_normalizado,
        presente,
        _raw_sha256
    from {{ ref('stg_assiduidade_portal') }}
),

nomes_resolvidos as (
    select
        nome_normalizado,
        vereador_id
    from {{ ref('int_nomes_resolvidos') }}
),

em_exercicio as (
    select
        data,
        data_sk,
        vereador_id,
        vereador_sk,
        fonte_exercicio
    from {{ ref('int_vereadores_em_exercicio') }}
),

sessoes_com_chamada_ata as (
    select distinct sessao_id
    from import_presenca_ata
),

sessoes_portal_validas as (
    select sessao_id
    from import_assiduidade_portal
    group by sessao_id
    having count(*) filter (where presente) >= 1
),

sessoes_elegiveis_ata as (
    select
        s.sessao_sk,
        s.sessao_id,
        s.tipo as tipo_sessao,
        s.data,
        s._raw_sha256
    from import_sessao as s
    inner join sessoes_com_chamada_ata as sc
        on s.sessao_id = sc.sessao_id
    where not s.declaratoria
),

sessoes_elegiveis_portal as (
    select
        s.sessao_sk,
        s.sessao_id,
        s.tipo as tipo_sessao,
        s.data
    from import_sessao as s
    inner join sessoes_portal_validas as sp
        on s.sessao_id = sp.sessao_id
    left join sessoes_com_chamada_ata as sc
        on s.sessao_id = sc.sessao_id
    where not s.declaratoria
        and sc.sessao_id is null
),

presencas_ata_resolvidas as (
    select
        p.sessao_id,
        r.vereador_id,
        case
            when min(case when p.momento = 'chamada' then 1 else 2 end) = 1 then 'chamada'
            else 'durante_sessao'
        end as momento,
        min(p._raw_sha256) as _raw_sha256
    from import_presenca_ata as p
    inner join nomes_resolvidos as r
        on p.nome_normalizado = r.nome_normalizado
    group by p.sessao_id, r.vereador_id
),

presencas_portal_resolvidas as (
    select
        ap.sessao_id,
        r.vereador_id,
        bool_or(ap.presente) as presente,
        min(ap._raw_sha256) as _raw_sha256
    from import_assiduidade_portal as ap
    inner join nomes_resolvidos as r
        on ap.nome_normalizado = r.nome_normalizado
    group by ap.sessao_id, r.vereador_id
),

ata_parte as (
    select
        {{ dbt_utils.generate_surrogate_key(['s.sessao_id', 'e.vereador_id']) }} as presenca_sk,
        s.sessao_sk,
        s.sessao_id,
        e.vereador_sk,
        e.vereador_id,
        s.data,
        e.data_sk,
        s.tipo_sessao,
        cast(p.vereador_id is not null as boolean) as presente,
        p.momento,
        'ata' as fonte,
        e.fonte_exercicio,
        coalesce(p._raw_sha256, s._raw_sha256) as _raw_sha256
    from sessoes_elegiveis_ata as s
    inner join em_exercicio as e
        on s.data = e.data
    left join presencas_ata_resolvidas as p
        on s.sessao_id = p.sessao_id
        and e.vereador_id = p.vereador_id
),

portal_parte as (
    select
        {{ dbt_utils.generate_surrogate_key(['s.sessao_id', 'e.vereador_id']) }} as presenca_sk,
        s.sessao_sk,
        s.sessao_id,
        e.vereador_sk,
        e.vereador_id,
        s.data,
        e.data_sk,
        s.tipo_sessao,
        pr.presente,
        cast(null as varchar) as momento,
        'portal_assiduidade' as fonte,
        e.fonte_exercicio,
        pr._raw_sha256
    from sessoes_elegiveis_portal as s
    inner join em_exercicio as e
        on s.data = e.data
    inner join presencas_portal_resolvidas as pr
        on s.sessao_id = pr.sessao_id
        and e.vereador_id = pr.vereador_id
),

logical as (
    select * from ata_parte
    union all
    select * from portal_parte
),

final as (
    select
        presenca_sk,
        sessao_sk,
        sessao_id,
        vereador_sk,
        vereador_id,
        data,
        data_sk,
        tipo_sessao,
        presente,
        momento,
        fonte,
        fonte_exercicio,
        _raw_sha256
    from logical
)

select * from final
