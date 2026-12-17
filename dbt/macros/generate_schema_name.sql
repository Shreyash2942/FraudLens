{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- set schema_name = target.schema if custom_schema_name is none else custom_schema_name -%}
    {# Hive metastore normalizes names; its adapter rejects uppercase approximate matches. #}
    {%- if target.type == 'hive' -%}
        {{ schema_name | trim | lower }}
    {%- else -%}
        {{ schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
