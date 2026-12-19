with

relacionados as (
    select
        e.ano,
        e.mes,
        e.suplente,
        n.vereador_id
    from {{ ref('stg_efetividade_vereador') }} as e
    inner join {{ ref('int_nomes_resolvidos') }} as n
        on e.nome_normalizado = n.nome_normalizado
),

registros as (
    select
        vereador_id,
        data,
        registro,
        quantidade
    from {{ ref('int_efetividade_registro') }}
),

sessoes as (
    select
        ano,
        mes,
        tipo,
        data,
        quantidade
    from {{ ref('stg_efetividade_sessao') }}
),

exercicio_parcial as (
    select
        ano,
        mes,
        vereador_id,
        dia_inicio,
        dia_fim
    from {{ ref('seed_efetividade_exercicio') }}
),

-- Quem está na tabela I exerceu o mandato no mês inteiro, salvo as trocas listadas no seed.
exercicio_titular as (
    select distinct
        r.vereador_id,
        s.data
    from relacionados as r
    inner join sessoes as s
        on r.ano = s.ano
        and r.mes = s.mes
    where not r.suplente
        and (
            not exists (
                select 1
                from exercicio_parcial as p
                where p.vereador_id = r.vereador_id and p.ano = r.ano and p.mes = r.mes
            )
            or exists (
                select 1
                from exercicio_parcial as p
                where p.vereador_id = r.vereador_id
                    and p.ano = r.ano
                    and p.mes = r.mes
                    and extract(day from s.data) between p.dia_inicio and p.dia_fim
            )
        )
),

exercicio as (
    select vereador_id, data from exercicio_titular
    union
    select vereador_id, data from registros where registro = 'substituicao'
),

dias_licenca as (
    select distinct vereador_id, data
    from registros
    where registro in ('licenca_remunerada', 'licenca_nao_remunerada')
),

dias_justificados as (
    select distinct vereador_id, data
    from registros
    where registro = 'justificativa'
),

-- Cada sessão cai em uma situação só, nesta ordem: falta, licença, justificativa.
por_sessao as (
    select
        e.vereador_id,
        s.ano,
        s.mes,
        s.tipo,
        s.quantidade as sessoes,
        coalesce(f.quantidade, 0) as faltas,
        case when l.vereador_id is not null then s.quantidade - coalesce(f.quantidade, 0) else 0 end
            as licenca,
        case
            when l.vereador_id is null and j.vereador_id is not null
                then s.quantidade - coalesce(f.quantidade, 0)
            else 0
        end as justificadas
    from exercicio as e
    inner join sessoes as s
        on e.data = s.data
    left join registros as f
        on e.vereador_id = f.vereador_id
        and e.data = f.data
        and f.registro = 'falta_' || s.tipo
    left join dias_licenca as l
        on e.vereador_id = l.vereador_id
        and e.data = l.data
    left join dias_justificados as j
        on e.vereador_id = j.vereador_id
        and e.data = j.data
),

por_mes as (
    select
        vereador_id,
        ano,
        mes,
        sum(sessoes) as sessoes_periodo,
        sum(licenca) as sessoes_licenca,
        sum(justificadas) as sessoes_justificadas,
        sum(faltas) filter (where tipo = 'ordinaria') as faltas_ordinarias,
        sum(faltas) filter (where tipo = 'extraordinaria') as faltas_extraordinarias
    from por_sessao
    group by vereador_id, ano, mes
),

comissoes as (
    select
        vereador_id,
        cast(extract(year from data) as integer) as ano,
        cast(extract(month from data) as integer) as mes,
        sum(quantidade) as faltas_comissao
    from registros
    where starts_with(registro, 'falta_comissao')
    group by all
),

espinha as (
    select distinct
        r.vereador_id,
        v.vereador_sk,
        v.nome_parlamentar,
        v.partido_sigla_atual,
        r.ano,
        r.mes
    from relacionados as r
    inner join {{ ref('dim_vereador') }} as v
        on r.vereador_id = v.vereador_id
),

com_partido as (
    select
        e.*,
        coalesce(vp.partido_sigla, e.partido_sigla_atual) as partido_sigla
    from espinha as e
    left join {{ ref('dim_vereador_partido') }} as vp
        on e.vereador_sk = vp.vereador_sk
        and last_day(make_date(e.ano, e.mes, 1))
        between vp.valido_de and coalesce(vp.valido_ate, date '9999-12-31')
    qualify row_number() over (
        partition by e.vereador_id, e.ano, e.mes
        order by vp.valido_de desc nulls last
    ) = 1
),

final as (
    select
        {{ dbt_utils.generate_surrogate_key(['p.vereador_id', 'p.ano', 'p.mes']) }} as efetividade_mes_sk,
        p.vereador_sk,
        p.vereador_id,
        p.nome_parlamentar,
        p.partido_sigla,
        p.ano,
        p.mes as mes_numero,
        make_date(p.ano, p.mes, 1) as mes,
        cast(coalesce(m.sessoes_periodo, 0) as integer) as sessoes_periodo,
        cast(coalesce(m.sessoes_licenca, 0) as integer) as sessoes_licenca,
        cast(coalesce(m.sessoes_periodo - m.sessoes_licenca, 0) as integer) as sessoes_devidas,
        cast(coalesce(m.sessoes_justificadas, 0) as integer) as sessoes_justificadas,
        cast(coalesce(m.faltas_ordinarias, 0) as integer) as faltas_ordinarias,
        cast(coalesce(m.faltas_extraordinarias, 0) as integer) as faltas_extraordinarias,
        cast(coalesce(m.faltas_ordinarias, 0) + coalesce(m.faltas_extraordinarias, 0) as integer)
            as faltas,
        cast(coalesce(c.faltas_comissao, 0) as integer) as faltas_comissao
    from com_partido as p
    left join por_mes as m
        on p.vereador_id = m.vereador_id
        and p.ano = m.ano
        and p.mes = m.mes
    left join comissoes as c
        on p.vereador_id = c.vereador_id
        and p.ano = c.ano
        and p.mes = c.mes
)

select * from final
