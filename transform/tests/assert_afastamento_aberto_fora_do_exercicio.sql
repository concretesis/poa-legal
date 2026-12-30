{{ config(severity = 'warn') }}

-- Afastamento sem data de fim e, ao mesmo tempo, em exercício na listagem: ou a pessoa voltou e
-- falta preencher data_fim em seed_afastamentos, ou a listagem da Câmara está desatualizada.
select
    a.vereador_id,
    a.tipo,
    a.data_inicio,
    v.situacao_atual
from {{ ref('dim_vereador_afastamento') }} as a
inner join {{ ref('dim_vereador') }} as v
    on a.vereador_sk = v.vereador_sk
where a.data_fim is null
    and a.tipo in ('licenca_cargo_publico', 'mandato_encerrado')
    and v.situacao_atual in ('titular', 'suplente_em_exercicio')
