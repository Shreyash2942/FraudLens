{{ config(tags=['quality', 'quality_critical', 'gold', 'kpi', 'tier_1_critical']) }}

-- Published KPI reconciliation stays in dbt and reuses its percentage macro.
with transaction_daily as (
    select transaction_date as metric_date, count(*) as transactions,
        sum(case when is_reversal then 1 else 0 end) as reversals,
        sum(case when is_cross_border then 1 else 0 end) as cross_border
    from {{ ref('fact_transactions') }} where transaction_date is not null group by transaction_date
), alert_daily as (
    select alert_created_date as metric_date, count(*) as alerts,
        sum(case when is_high_severity_alert then 1 else 0 end) as high_severity,
        sum(case when fraud_case_id is not null then 1 else 0 end) as with_cases
    from {{ ref('fact_fraud_alerts') }} where alert_created_date is not null group by alert_created_date
), observed_dates as (
    select metric_date from transaction_daily
    union select metric_date from alert_daily
    union select payment_event_date from {{ ref('fact_payment_events') }} where payment_event_date is not null
), expected_daily as (
    select d.metric_date, coalesce(t.transactions, 0) as transactions,
        coalesce(t.reversals, 0) as reversals, coalesce(t.cross_border, 0) as cross_border,
        coalesce(a.alerts, 0) as alerts, coalesce(a.high_severity, 0) as high_severity,
        coalesce(a.with_cases, 0) as with_cases
    from observed_dates d
    left join transaction_daily t on d.metric_date = t.metric_date
    left join alert_daily a on d.metric_date = a.metric_date
), daily_failures as (
    select 'daily_source_counts_and_rates' as check_name,
        cast(coalesce(k.metric_date, e.metric_date) as string) as grain_id
    from {{ ref('kpi_daily_fraud_operations') }} k
    full outer join expected_daily e on k.metric_date = e.metric_date
    where k.metric_date is null or e.metric_date is null
        or k.total_transactions is null or k.total_fraud_alerts is null
        or k.high_severity_alert_count is null or k.alerts_with_cases_count is null
        or k.reversed_transaction_count is null or k.cross_border_transaction_count is null
        or k.total_transactions <> e.transactions or k.total_fraud_alerts <> e.alerts
        or k.high_severity_alert_count <> e.high_severity or k.alerts_with_cases_count <> e.with_cases
        or k.reversed_transaction_count <> e.reversals or k.cross_border_transaction_count <> e.cross_border
        or k.alert_rate_pct is null or k.high_severity_alert_rate_pct is null
        or k.fraud_case_open_rate_pct is null or k.reversal_rate_pct is null
        or abs(k.alert_rate_pct - {{ fraudlens_pct('e.alerts', 'e.transactions') }}) > 0.0001
        or abs(k.high_severity_alert_rate_pct - {{ fraudlens_pct('e.high_severity', 'e.alerts') }}) > 0.0001
        or abs(k.fraud_case_open_rate_pct - {{ fraudlens_pct('e.with_cases', 'e.alerts') }}) > 0.0001
        or abs(k.reversal_rate_pct - {{ fraudlens_pct('e.reversals', 'e.transactions') }}) > 0.0001
), snapshot_components as (
    select 0 as actual_rows, count(*) as expected_events, cast(0 as bigint) as actual_events,
        sum(case when is_high_risk_payment_event then 1 else 0 end) as expected_high_risk,
        cast(0 as bigint) as actual_high_risk,
        sum(coalesce(fraud_alert_count, 0)) as expected_alerts, cast(0 as bigint) as actual_alerts,
        sum(coalesce(open_alert_count, 0)) as expected_open_alerts, cast(0 as bigint) as actual_open_alerts,
        sum(coalesce(fraud_case_count, 0)) as expected_cases, cast(0 as bigint) as actual_cases,
        sum(coalesce(open_case_count, 0)) as expected_open_cases, cast(0 as bigint) as actual_open_cases,
        {{ fraudlens_pct('sum(case when is_high_risk_payment_event then 1 else 0 end)', 'count(*)') }} as expected_risk_rate,
        cast(0 as double) as actual_risk_rate,
        {{ fraudlens_pct('sum(open_alert_count)', 'sum(fraud_alert_count)') }} as expected_alert_rate,
        cast(0 as double) as actual_alert_rate,
        {{ fraudlens_pct('sum(open_case_count)', 'sum(fraud_case_count)') }} as expected_case_rate,
        cast(0 as double) as actual_case_rate,
        sum(case when fraud_alert_count is null or open_alert_count is null
            or fraud_case_count is null or open_case_count is null then 1 else 0 end) as invalid_rows
    from {{ ref('fact_payment_events') }}
    union all
    select 1, 0, total_payment_events, 0, high_risk_payment_event_count,
        0, total_fraud_alerts, 0, open_alert_count, 0, fraud_case_count, 0, open_case_count,
        0, high_risk_payment_event_rate_pct, 0, open_alert_backlog_rate_pct, 0, open_case_backlog_rate_pct,
        case when total_payment_events is null or high_risk_payment_event_count is null
            or total_fraud_alerts is null or open_alert_count is null or fraud_case_count is null
            or open_case_count is null or high_risk_payment_event_rate_pct is null
            or open_alert_backlog_rate_pct is null or open_case_backlog_rate_pct is null then 1 else 0 end
    from {{ ref('kpi_portfolio_risk_snapshot') }}
), snapshot_failures as (
    select 'snapshot_source_counts_and_rates' as check_name, 'whole_build' as grain_id
    from snapshot_components
    having sum(actual_rows) <> 1 or sum(invalid_rows) > 0
        or coalesce(sum(expected_events), 0) <> coalesce(sum(actual_events), 0)
        or coalesce(sum(expected_high_risk), 0) <> coalesce(sum(actual_high_risk), 0)
        or coalesce(sum(expected_alerts), 0) <> coalesce(sum(actual_alerts), 0)
        or coalesce(sum(expected_open_alerts), 0) <> coalesce(sum(actual_open_alerts), 0)
        or coalesce(sum(expected_cases), 0) <> coalesce(sum(actual_cases), 0)
        or coalesce(sum(expected_open_cases), 0) <> coalesce(sum(actual_open_cases), 0)
        or abs(sum(expected_risk_rate) - sum(actual_risk_rate)) > 0.0001
        or abs(sum(expected_alert_rate) - sum(actual_alert_rate)) > 0.0001
        or abs(sum(expected_case_rate) - sum(actual_case_rate)) > 0.0001
), failures as (
    select * from daily_failures
    union all select * from snapshot_failures
)
select * from failures
