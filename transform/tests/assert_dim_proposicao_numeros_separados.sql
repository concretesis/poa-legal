select
    processo_id,
    numero_processo,
    numero,
    ano
from {{ ref('dim_proposicao') }}
where numero <= 0
   or ano < 2017
   or ano > 2028
   or not regexp_matches(numero_processo, '^\d+/\d{2,4}$')
