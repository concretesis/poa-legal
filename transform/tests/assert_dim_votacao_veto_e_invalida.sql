-- Votação de veto não aprova nem rejeita a matéria, e votação anulada ou chamada para a ordem
-- do dia não é voto: a primeira tem categoria própria e a segunda fica fora de fct_voto.
select
    d.votacao_id,
    d.titulo,
    d.resultado,
    d.resultado_categoria
from {{ ref('dim_votacao') }} as d
where
    (regexp_matches(d.titulo, '\bVETO\b', 'i') and d.resultado_categoria in ('aprovado', 'rejeitado', 'outro'))
    or (regexp_matches(d.titulo, '\bVETO\b', 'i') and d.e_emenda)
    or (
        regexp_matches(d.resultado, '\bNULA\b|PARA OD$', 'i')
        and exists (select 1 from {{ ref('fct_voto') }} as f where f.votacao_id = d.votacao_id)
    )
