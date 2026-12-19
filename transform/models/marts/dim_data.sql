with

import as (
    select cast(range as date) as data
    from range(date '2017-01-01', date '2029-01-01', interval 1 day)
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['data']) }} as data_sk,
        data,
        cast(extract(year from data) as integer) as ano,
        cast(extract(month from data) as integer) as mes,
        cast(extract(day from data) as integer) as dia,
        cast(date_trunc('month', data) as date) as ano_mes,
        cast(extract(quarter from data) as integer) as trimestre,
        cast(extract(isodow from data) as integer) as dia_semana,
        case extract(isodow from data)
            when 1 then 'segunda'
            when 2 then 'terca'
            when 3 then 'quarta'
            when 4 then 'quinta'
            when 5 then 'sexta'
            when 6 then 'sabado'
            else 'domingo'
        end as dia_semana_nome,
        cast(extract(isodow from data) between 1 and 5 as boolean) as dia_util
    from import
),

final as (
    select
        data_sk,
        data,
        ano,
        mes,
        dia,
        ano_mes,
        trimestre,
        dia_semana,
        dia_semana_nome,
        dia_util
    from logical
)

select
    data_sk,
    data,
    ano,
    mes,
    dia,
    ano_mes,
    trimestre,
    dia_semana,
    dia_semana_nome,
    dia_util
from final
