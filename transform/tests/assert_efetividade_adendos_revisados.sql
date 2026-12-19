{{ config(severity = 'warn') }}

-- O texto dos adendos é livre: cada novo adendo precisa ser lido e lançado no seed.
select
    a.arquivo,
    a.texto
from {{ ref('stg_efetividade_adendo') }} as a
left join {{ ref('seed_efetividade_adendos') }} as s
    on a.arquivo = s.arquivo
where s.arquivo is null
