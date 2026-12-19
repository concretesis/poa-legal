select
    {{ normalizar_nome('nome_encontrado') }} as nome_normalizado,
    count(*) as qtd
from {{ ref('seed_vereador_apelidos') }}
group by 1
having count(*) > 1
