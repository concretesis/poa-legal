{% macro normalizar_nome(column_name) %}
    trim(
        regexp_replace(
            regexp_replace(
                regexp_replace(
                    lower(strip_accents(cast({{ column_name }} as varchar))),
                    '\([^)]*\)',
                    '',
                    'g'
                ),
                '^\s*(?:(?:gabinete|gab\.?)\s+(?:(?:vereadores|vereadoras|vereadora|vereador|presidente|vers\.?|veras\.?|ver\.?\s*[ªº]\.?|ver\.\s*a\.?|ver\.)\s+)?|(?:vereadores|vereadoras|vereadora|vereador|presidente|vers\.?|veras\.?|ver\.?\s*[ªº]\.?|ver\.\s*a\.?|ver\.)\s+)',
                ''
            ),
            '\s+',
            ' ',
            'g'
        )
    )
{% endmacro %}
