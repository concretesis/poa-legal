select
    processo_id,
    data_protocolo
from {{ ref('dim_proposicao') }}
where data_protocolo < date '2017-01-01'
   or data_protocolo > current_date
