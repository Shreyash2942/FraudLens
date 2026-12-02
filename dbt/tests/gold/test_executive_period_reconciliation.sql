{{ config(tags=['quality', 'quality_critical', 'gold', 'kpi', 'tier_1_critical']) }}

with membership as (
    select 'ALL' as period_key, d.* from {{ ref('kpi_daily_fraud_operations') }} d
    union all
    select substr(cast(metric_date as string), 1, 7), d.* from {{ ref('kpi_daily_fraud_operations') }} d
), expected as (
    select period_key, min(metric_date) as period_start, max(metric_date) as period_end,
        count(*) as observed_days, sum(total_transactions) as transactions,
        sum(total_fraud_alerts) as alerts, sum(high_severity_alert_count) as high_severity,
        sum(alerts_with_cases_count) as with_cases
    from membership group by period_key
)
select coalesce(k.period_key, e.period_key) as invalid_period
from {{ ref('kpi_executive_periods') }} k
full outer join expected e on k.period_key = e.period_key
where k.period_key is null or e.period_key is null
    or k.period_start <> e.period_start or k.period_end <> e.period_end
    or k.observed_days <> e.observed_days or k.total_transactions <> e.transactions
    or k.total_fraud_alerts <> e.alerts or k.high_severity_alert_count <> e.high_severity
    or k.alerts_with_cases_count <> e.with_cases
    or k.alert_rate_pct is null or k.high_severity_alert_rate_pct is null or k.fraud_case_open_rate_pct is null
    or abs(k.alert_rate_pct - {{ fraudlens_pct('e.alerts', 'e.transactions') }}) > 0.0001
    or abs(k.high_severity_alert_rate_pct - {{ fraudlens_pct('e.high_severity', 'e.alerts') }}) > 0.0001
    or abs(k.fraud_case_open_rate_pct - {{ fraudlens_pct('e.with_cases', 'e.alerts') }}) > 0.0001
