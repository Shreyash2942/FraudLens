{% macro hive__get_test_sql(main_sql, fail_calc, warn_if, error_if, limit) -%}
    {# Apply session settings on the test's worker connection, preserving dbt's test SQL and severity. #}
    {% if execute %}
        {% do run_query('SET mapreduce.framework.name=local') %}
        {% do run_query('SET hive.exec.mode.local.auto=true') %}
    {% endif %}
    {{ return(dbt.default__get_test_sql(main_sql, fail_calc, warn_if, error_if, limit)) }}
{%- endmacro %}
