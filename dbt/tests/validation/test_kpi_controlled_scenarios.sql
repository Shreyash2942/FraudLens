{{ config(tags=['quality', 'quality_critical', 'gold', 'kpi', 'tier_1_critical']) }}

-- Independent date grains prevent fanout and do not imply an alert/transaction cohort.
with transaction_daily as (
    select transaction_date as metric_date, count(*) as transactions
    from {{ ref('fact_transactions') }}
    where transaction_date is not null
    group by transaction_date
), alert_daily as (
    select alert_created_date as metric_date, count(*) as alerts
    from {{ ref('fact_fraud_alerts') }}
    where alert_created_date is not null
    group by alert_created_date
), dates as (
    select metric_date from transaction_daily
    union select metric_date from alert_daily
    union select payment_event_date from {{ ref('fact_payment_events') }} where payment_event_date is not null
), expected as (
    select d.metric_date, coalesce(t.transactions, 0) as transactions, coalesce(a.alerts, 0) as alerts
    from dates d
    left join transaction_daily t on d.metric_date = t.metric_date
    left join alert_daily a on d.metric_date = a.metric_date
), daily_failures as (
    select 'daily_source_counts_or_rate' as check_name,
        cast(coalesce(k.metric_date, e.metric_date) as string) as grain_id
    from {{ ref('kpi_daily_fraud_operations') }} k
    full outer join expected e on k.metric_date = e.metric_date
    where k.metric_date is null or e.metric_date is null
       or k.total_transactions is null or k.total_fraud_alerts is null or k.alert_rate_pct is null
       or k.total_transactions <> e.transactions or k.total_fraud_alerts <> e.alerts
       or abs(k.alert_rate_pct - {{ fraudlens_pct('e.alerts', 'e.transactions') }}) > 0.0001
), snapshot_components as (
    select 'events' as metric, count(*) as expected, cast(0 as bigint) as actual
    from {{ ref('fact_payment_events') }}
    union all
    select 'alerts', count(*), cast(0 as bigint) from {{ ref('fact_fraud_alerts') }}
    union all
    select 'events', cast(0 as bigint), total_payment_events from {{ ref('kpi_portfolio_risk_snapshot') }}
    union all
    select 'alerts', cast(0 as bigint), total_fraud_alerts from {{ ref('kpi_portfolio_risk_snapshot') }}
), snapshot_failures as (
    select 'snapshot_source_counts' as check_name, metric as grain_id
    from snapshot_components
    group by metric
    having sum(expected) <> sum(actual)
), all_failures as (
    select * from daily_failures
    union all select * from snapshot_failures
)
select * from all_failures
