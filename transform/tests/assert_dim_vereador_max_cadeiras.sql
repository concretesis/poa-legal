-- A Câmara tem 35 cadeiras. Passar disso indica titular licenciado contado junto do suplente, ou
-- alguém que saiu da listagem e ficou com a situação antiga.
select count(*) as em_exercicio
from {{ ref('dim_vereador') }}
where situacao_atual in ('titular', 'suplente_em_exercicio')
having count(*) > 35
