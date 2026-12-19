{% macro converter_valor_br(column_name) %}
    (
        case
            when nullif(trim(cast({{ column_name }} as varchar)), '') is null then null
            else cast(
                (
                    case
                        when (
                            left(trim(replace(cast({{ column_name }} as varchar), chr(160), ' ')), 1) = '('
                            and right(trim(replace(cast({{ column_name }} as varchar), chr(160), ' ')), 1) = ')'
                        )
                        or strpos(cast({{ column_name }} as varchar), '-') > 0
                            then '-'
                        else ''
                    end
                    || (
                        case
                            when strpos(
                                regexp_replace(cast({{ column_name }} as varchar), '(?i)r\$|\s|\(|\)|\+|\-|' || chr(160), '', 'g'),
                                ','
                            ) > 0
                            and strpos(
                                regexp_replace(cast({{ column_name }} as varchar), '(?i)r\$|\s|\(|\)|\+|\-|' || chr(160), '', 'g'),
                                '.'
                            ) > 0
                                then case
                                    when strpos(reverse(regexp_replace(cast({{ column_name }} as varchar), '(?i)r\$|\s|\(|\)|\+|\-|' || chr(160), '', 'g')), ',')
                                         < strpos(reverse(regexp_replace(cast({{ column_name }} as varchar), '(?i)r\$|\s|\(|\)|\+|\-|' || chr(160), '', 'g')), '.')
                                        then replace(
                                            replace(
                                                regexp_replace(cast({{ column_name }} as varchar), '(?i)r\$|\s|\(|\)|\+|\-|' || chr(160), '', 'g'),
                                                '.',
                                                ''
                                            ),
                                            ',',
                                            '.'
                                        )
                                    else replace(
                                        regexp_replace(cast({{ column_name }} as varchar), '(?i)r\$|\s|\(|\)|\+|\-|' || chr(160), '', 'g'),
                                        ',',
                                        ''
                                    )
                                end
                            when strpos(
                                regexp_replace(cast({{ column_name }} as varchar), '(?i)r\$|\s|\(|\)|\+|\-|' || chr(160), '', 'g'),
                                ','
                            ) > 0
                                then replace(
                                    regexp_replace(cast({{ column_name }} as varchar), '(?i)r\$|\s|\(|\)|\+|\-|' || chr(160), '', 'g'),
                                    ',',
                                    '.'
                                )
                            when length(regexp_replace(cast({{ column_name }} as varchar), '(?i)r\$|\s|\(|\)|\+|\-|' || chr(160), '', 'g'))
                                 - length(replace(regexp_replace(cast({{ column_name }} as varchar), '(?i)r\$|\s|\(|\)|\+|\-|' || chr(160), '', 'g'), '.', '')) > 1
                                then replace(
                                    regexp_replace(cast({{ column_name }} as varchar), '(?i)r\$|\s|\(|\)|\+|\-|' || chr(160), '', 'g'),
                                    '.',
                                    ''
                                )
                            else regexp_replace(cast({{ column_name }} as varchar), '(?i)r\$|\s|\(|\)|\+|\-|' || chr(160), '', 'g')
                        end
                    )
                )
                as decimal(12, 2)
            )
        end
    )
{% endmacro %}
