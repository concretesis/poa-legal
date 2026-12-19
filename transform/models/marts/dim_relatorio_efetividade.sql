with

sessoes as (
    select
        ano,
        mes,
        _source_url,
        sum(quantidade) as total_sessoes,
        sum(quantidade) filter (where tipo = 'ordinaria') as sessoes_ordinarias,
        sum(quantidade) filter (where tipo = 'extraordinaria') as sessoes_extraordinarias
    from {{ ref('stg_efetividade_sessao') }}
    group by ano, mes, _source_url
),

adendos as (
    select
        ano,
        mes,
        max(_source_url) as url_adendo
    from {{ ref('stg_efetividade_adendo') }}
    group by ano, mes
),

final as (
    select
        s.ano,
        s.mes as mes_numero,
        make_date(s.ano, s.mes, 1) as mes,
        cast(s.total_sessoes as integer) as total_sessoes,
        cast(coalesce(s.sessoes_ordinarias, 0) as integer) as sessoes_ordinarias,
        cast(coalesce(s.sessoes_extraordinarias, 0) as integer) as sessoes_extraordinarias,
        s._source_url as url_relatorio,
        a.url_adendo
    from sessoes as s
    left join adendos as a
        on s.ano = a.ano
        and s.mes = a.mes
)

select * from final
