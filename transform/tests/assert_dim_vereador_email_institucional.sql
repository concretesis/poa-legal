-- O site monta links de e-mail com este campo: só aceita endereço da própria Câmara.
select
    vereador_id,
    email
from {{ ref('dim_vereador') }}
where email is not null
    and not regexp_full_match(email, '[A-Za-z0-9._-]+@camarapoa\.rs\.gov\.br')
