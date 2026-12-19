with casos as (
    select '  Ver. Pedro Ruas  ' as entrada, 'pedro ruas' as esperado
    union all
    select 'Ver.ª Cláudia Araújo (PSD)', 'claudia araujo'
    union all
    select 'VER.A MÔNICA LEAL', 'monica leal'
    union all
    select 'VEREADOR GIOVANI CULAU E COLETIVO (PCdoB)', 'giovani culau e coletivo'
    union all
    select 'PRESIDENTE MÁRCIO BINS ELY (PDT)', 'marcio bins ely'
    union all
    select 'Vera Armando', 'vera armando'
    union all
    select 'Psicóloga Tanise Sabino', 'psicologa tanise sabino'
    union all
    select 'Vers. Pedro Ruas', 'pedro ruas'
    union all
    select 'Veras Vera Armando', 'vera armando'
    union all
    select 'Ver. ª Grazi Oliveira', 'grazi oliveira'
    union all
    select 'Verº Ramiro Rosário', 'ramiro rosario'
    union all
    select 'Gab. Ver(a). Aldacir Oliboni', 'aldacir oliboni'
    union all
    select 'Gab. Ver(a). Giovani e Coletivo', 'giovani e coletivo'
    union all
    select 'Gabinete Pedro Ruas', 'pedro ruas'
)

select
    entrada,
    esperado,
    {{ normalizar_nome('entrada') }} as obtido
from casos
where {{ normalizar_nome('entrada') }} != esperado
