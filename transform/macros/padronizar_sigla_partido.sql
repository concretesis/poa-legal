{% macro padronizar_sigla_partido(column_name) %}
    case
        when upper(trim(cast({{ column_name }} as varchar))) = 'PCDOB' then 'PCdoB'
        when upper(trim(cast({{ column_name }} as varchar))) in ('REP', 'REPUBLICANOS') then 'REPUBLICANOS'
        when upper(trim(cast({{ column_name }} as varchar))) in ('PODE', 'PODEMOS') then 'PODE'
        when upper(trim(cast({{ column_name }} as varchar))) in ('SD', 'SOLIDARIEDADE') then 'SOLIDARIEDADE'
        when upper(trim(cast({{ column_name }} as varchar))) = 'CIDADANIA' then 'CIDADANIA'
        when upper(trim(cast({{ column_name }} as varchar))) in ('UNIÃO', 'UNIAO', 'UNIÃO BRASIL', 'UNIAO BRASIL') then 'UNIAO'
        when upper(trim(cast({{ column_name }} as varchar))) = 'PROGRESSISTAS' then 'PP'
        when upper(trim(cast({{ column_name }} as varchar))) = 'PSBD' then 'PSDB'
        when upper(trim(cast({{ column_name }} as varchar))) = 'MBD' then 'MDB'
        when upper(trim(cast({{ column_name }} as varchar))) = 'PDS' then 'PSD'
        when upper(trim(cast({{ column_name }} as varchar))) = 'REQUERIMENTO' then null
        else upper(trim(cast({{ column_name }} as varchar)))
    end
{% endmacro %}
