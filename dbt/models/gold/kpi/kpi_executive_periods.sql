{{ config(alias='gold_kpi_executive_periods', tags=['gold', 'kpi']) }}

-- Reuse disjoint daily counts; never average daily percentages in the client.
with period_membership as (
    select 'ALL' as period_key, d.* from {{ ref('kpi_daily_fraud_operations') }} d
    union all
    select substr(cast(d.metric_date as string), 1, 7) as period_key, d.*
    from {{ ref('kpi_daily_fraud_operations') }} d
), totals as (
    select period_key,
        min(metric_date) as period_start, max(metric_date) as period_end,
        count(*) as observed_days,
        sum(total_transactions) as total_transactions,
        sum(total_fraud_alerts) as total_fraud_alerts,
        sum(high_severity_alert_count) as high_severity_alert_count,
        sum(alerts_with_cases_count) as alerts_with_cases_count,
        max(ingestion_batch_id) as ingestion_batch_id,
        max(source_file_name) as source_file_name,
        max(ingested_at_utc) as ingested_at_utc,
        max(pipeline_run_id) as daily_pipeline_run_id
    from period_membership group by period_key
)
select t.*,
    {{ fraudlens_pct('t.total_fraud_alerts', 't.total_transactions') }} as alert_rate_pct,
    {{ fraudlens_pct('t.high_severity_alert_count', 't.total_fraud_alerts') }} as high_severity_alert_rate_pct,
    {{ fraudlens_pct('t.alerts_with_cases_count', 't.total_fraud_alerts') }} as fraud_case_open_rate_pct,
    current_timestamp as pipeline_processed_at_utc,
    '{{ invocation_id }}' as pipeline_run_id,
    '{{ invocation_id }}' as lineage_run_id,
    current_timestamp as created_at_utc,
    current_timestamp as updated_at_utc,
    '{{ fraudlens_source_system_name() }}' as source_system
from totals t
