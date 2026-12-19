with casos as (
    select '1.234,56' as entrada, cast(1234.56 as decimal(12, 2)) as esperado
    union all
    select '-R$ 1.496,31', cast(-1496.31 as decimal(12, 2))
    union all
    select 'R$ 13.903,32', cast(13903.32 as decimal(12, 2))
    union all
    select '-R$ 0,43', cast(-0.43 as decimal(12, 2))
    union all
    select '(250,50)', cast(-250.50 as decimal(12, 2))
    union all
    select '-1496.31', cast(-1496.31 as decimal(12, 2))
    union all
    select '1.234.567,89', cast(1234567.89 as decimal(12, 2))
)

select
    entrada,
    esperado,
    {{ converter_valor_br('entrada') }} as obtido
from casos
where {{ converter_valor_br('entrada') }} != esperado
