with

import as (
    select
        vereador_id,
        nome_parlamentar,
        nome_normalizado,
        nome_civil,
        partido_sigla,
        situacao,
        substituindo,
        mandato_coletivo,
        url_perfil,
        url_foto,
        email,
        origem_html,
        coletado_em,
        data_coleta,
        _extracted_at
    from {{ ref('stg_vereador_snapshot') }}
),

nomes_resolvidos as (
    select
        nome_normalizado,
        vereador_id
    from {{ ref('int_nomes_resolvidos') }}
),

apelidos as (
    select
        vereador_id,
        min(nome_encontrado) as nome_apelido
    from {{ ref('seed_vereador_apelidos') }}
    group by vereador_id
),

presenca_bruta as (
    select
        r.vereador_id,
        p.nome_encontrado,
        s.data
    from {{ ref('stg_presenca_bruta') }} as p
    inner join nomes_resolvidos as r
        on p.nome_normalizado = r.nome_normalizado
    inner join {{ ref('stg_sessao') }} as s
        on p.sessao_id = s.sessao_id

    union all

    select
        r.vereador_id,
        ap.nome_encontrado,
        ap.data
    from {{ ref('stg_assiduidade_portal') }} as ap
    inner join nomes_resolvidos as r
        on ap.nome_normalizado = r.nome_normalizado
    where ap.presente
),

fala_partido as (
    select
        r.vereador_id,
        f.nome_encontrado,
        f.partido_sigla,
        f.data,
        f.ordem,
        f._extracted_at
    from {{ ref('stg_fala_partido') }} as f
    inner join nomes_resolvidos as r
        on f.nome_normalizado = r.nome_normalizado
),

proposicao_autores as (
    select
        r.vereador_id,
        a.autor_encontrado as nome_encontrado,
        a.data_protocolo as data
    from {{ ref('int_proposicao_autores') }} as a
    inner join nomes_resolvidos as r
        on a.nome_normalizado = r.nome_normalizado
    where a.tipo_autor = 'vereador'
),

gastos_gabinete as (
    select
        r.vereador_id,
        g.setor_nome as nome_encontrado,
        g.competencia as data
    from {{ ref('stg_gasto') }} as g
    inner join nomes_resolvidos as r
        on g.nome_normalizado = r.nome_normalizado
),

substituicoes as (
    select
        r.vereador_id,
        e.data
    from {{ ref('stg_efetividade_registro') }} as e
    inner join nomes_resolvidos as r
        on e.nome_normalizado = r.nome_normalizado
    where e.registro = 'substituicao'
),

latest_listagem as (
    select
        vereador_id,
        nome_parlamentar,
        nome_normalizado,
        partido_sigla,
        situacao,
        substituindo,
        url_perfil,
        url_foto,
        -- Quem saiu da listagem mantém nome e partido, mas não a situação.
        coletado_em = (select max(coletado_em) from import where origem_html = 'listagem') as na_listagem_atual
    from import
    where origem_html = 'listagem'
    qualify row_number() over (
        partition by vereador_id
        order by coletado_em desc, _extracted_at desc
    ) = 1
),

latest_perfil as (
    select
        vereador_id,
        nome_parlamentar,
        nome_normalizado,
        nome_civil,
        partido_sigla,
        url_perfil,
        url_foto,
        email
    from import
    where origem_html = 'perfil'
    qualify row_number() over (
        partition by vereador_id
        order by coletado_em desc, _extracted_at desc
    ) = 1
),

latest_fala as (
    select
        vereador_id,
        partido_sigla
    from fala_partido
    qualify row_number() over (
        partition by vereador_id
        order by data desc, ordem desc, _extracted_at desc
    ) = 1
),

latest_assiduidade as (
    select
        r.vereador_id,
        ap.partido_sigla
    from {{ ref('stg_assiduidade_portal') }} as ap
    inner join nomes_resolvidos as r
        on ap.nome_normalizado = r.nome_normalizado
    where ap.partido_sigla is not null
    qualify row_number() over (
        partition by r.vereador_id
        order by ap.data desc, ap.ordem desc, ap._extracted_at desc
    ) = 1
),

fallback_nomes as (
    select
        r.vereador_id,
        coalesce(
            a.nome_apelido,
            min(p.nome_encontrado),
            min(f.nome_encontrado),
            min(pa.nome_encontrado),
            min(gg.nome_encontrado),
            r.vereador_id
        ) as nome_parlamentar
    from (select distinct vereador_id from nomes_resolvidos) as r
    left join apelidos as a
        on r.vereador_id = a.vereador_id
    left join presenca_bruta as p
        on r.vereador_id = p.vereador_id
    left join fala_partido as f
        on r.vereador_id = f.vereador_id
    left join proposicao_autores as pa
        on r.vereador_id = pa.vereador_id
    left join gastos_gabinete as gg
        on r.vereador_id = gg.vereador_id
    group by r.vereador_id, a.nome_apelido
),

todas_aparicoes as (
    select
        vereador_id,
        data_coleta as data_aparicao,
        mandato_coletivo
    from import

    union all

    select
        vereador_id,
        data as data_aparicao,
        false as mandato_coletivo
    from presenca_bruta

    union all

    select
        vereador_id,
        data as data_aparicao,
        false as mandato_coletivo
    from fala_partido

    union all

    select
        vereador_id,
        data as data_aparicao,
        false as mandato_coletivo
    from proposicao_autores

    union all

    select
        vereador_id,
        data as data_aparicao,
        false as mandato_coletivo
    from gastos_gabinete

    union all

    -- Suplentes que só aparecem nos relatórios de efetividade, por substituições curtas.
    select
        vereador_id,
        data as data_aparicao,
        false as mandato_coletivo
    from substituicoes
),

aparicoes as (
    select
        vereador_id,
        min(data_aparicao) as primeira_aparicao,
        max(data_aparicao) as ultima_aparicao,
        bool_or(mandato_coletivo) as mandato_coletivo
    from todas_aparicoes
    group by vereador_id
),

logical as (
    select
        {{ dbt_utils.generate_surrogate_key(['aparicoes.vereador_id']) }} as vereador_sk,
        aparicoes.vereador_id,
        coalesce(
            latest_listagem.nome_parlamentar,
            latest_perfil.nome_parlamentar,
            fallback_nomes.nome_parlamentar
        ) as nome_parlamentar,
        coalesce(
            latest_listagem.nome_normalizado,
            latest_perfil.nome_normalizado,
            {{ normalizar_nome('fallback_nomes.nome_parlamentar') }}
        ) as nome_normalizado,
        latest_perfil.nome_civil,
        coalesce(
            latest_listagem.partido_sigla,
            latest_perfil.partido_sigla,
            latest_fala.partido_sigla,
            latest_assiduidade.partido_sigla
        ) as partido_sigla_atual,
        case when latest_listagem.na_listagem_atual then latest_listagem.situacao end as situacao_atual,
        case when latest_listagem.na_listagem_atual then latest_listagem.substituindo end as substituindo,
        cast(
            aparicoes.mandato_coletivo
            or coalesce(
                latest_listagem.nome_normalizado,
                latest_perfil.nome_normalizado,
                {{ normalizar_nome('fallback_nomes.nome_parlamentar') }}
            ) like '%coletiv%'
            as boolean
        ) as mandato_coletivo,
        coalesce(latest_listagem.url_perfil, latest_perfil.url_perfil) as url_perfil,
        coalesce(latest_listagem.url_foto, latest_perfil.url_foto) as url_foto,
        latest_perfil.email,
        aparicoes.primeira_aparicao,
        aparicoes.ultima_aparicao
    from aparicoes
    left join latest_listagem
        on aparicoes.vereador_id = latest_listagem.vereador_id
    left join latest_perfil
        on aparicoes.vereador_id = latest_perfil.vereador_id
    left join latest_fala
        on aparicoes.vereador_id = latest_fala.vereador_id
    left join latest_assiduidade
        on aparicoes.vereador_id = latest_assiduidade.vereador_id
    left join fallback_nomes
        on aparicoes.vereador_id = fallback_nomes.vereador_id
),

final as (
    select
        vereador_sk,
        vereador_id,
        nome_parlamentar,
        nome_normalizado,
        nome_civil,
        partido_sigla_atual,
        situacao_atual,
        substituindo,
        mandato_coletivo,
        url_perfil,
        url_foto,
        email,
        primeira_aparicao,
        ultima_aparicao
    from logical
)

select
    vereador_sk,
    vereador_id,
    nome_parlamentar,
    nome_normalizado,
    nome_civil,
    partido_sigla_atual,
    situacao_atual,
    substituindo,
    mandato_coletivo,
    url_perfil,
    url_foto,
    email,
    primeira_aparicao,
    ultima_aparicao
from final
