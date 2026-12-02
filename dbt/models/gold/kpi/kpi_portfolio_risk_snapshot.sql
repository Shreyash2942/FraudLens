{{ config(alias='gold_kpi_portfolio_risk_snapshot', tags=['gold', 'kpi']) }}

with components as (
    select
        count(*) as total_payment_events,
        sum(coalesce(pe.high_risk_signal_count, 0)) as total_high_risk_signals,
        sum(case when pe.is_high_risk_payment_event then 1 else 0 end) as high_risk_payment_event_count,
        sum(coalesce(pe.open_alert_count, 0)) as open_alert_count,
        sum(coalesce(pe.fraud_alert_count, 0)) as total_fraud_alerts,
        sum(coalesce(pe.open_case_count, 0)) as open_case_count,
        sum(coalesce(pe.fraud_case_count, 0)) as fraud_case_count,
        cast(0 as bigint) as total_transactions,
        cast(0 as bigint) as cross_border_transaction_count,
        cast(0 as decimal(38, 2)) as total_loss_amount,
        cast(0 as decimal(38, 2)) as total_recovered_amount,
        max(pe.ingestion_batch_id) as ingestion_batch_id,
        max(pe.source_file_name) as source_file_name,
        max(pe.ingested_at_utc) as ingested_at_utc
    from {{ ref('fact_payment_events') }} as pe
    union all
    select
        0, 0, 0, 0, 0, 0, 0,
        sum(coalesce(dm.total_transactions, 0)),
        sum(coalesce(dm.cross_border_transaction_count, 0)),
        sum(coalesce(dm.total_loss_amount, 0)),
        sum(coalesce(dm.total_recovered_amount, 0)),
        max(dm.ingestion_batch_id), max(dm.source_file_name), max(dm.ingested_at_utc)
    from {{ ref('fact_daily_fraud_metrics') }} as dm
),
portfolio as (
    select
        sum(coalesce(total_payment_events, 0)) as total_payment_events,
        sum(coalesce(total_high_risk_signals, 0)) as total_high_risk_signals,
        sum(coalesce(high_risk_payment_event_count, 0)) as high_risk_payment_event_count,
        sum(coalesce(open_alert_count, 0)) as open_alert_count,
        sum(coalesce(total_fraud_alerts, 0)) as total_fraud_alerts,
        sum(coalesce(open_case_count, 0)) as open_case_count,
        sum(coalesce(fraud_case_count, 0)) as fraud_case_count,
        sum(coalesce(total_transactions, 0)) as total_transactions,
        sum(coalesce(cross_border_transaction_count, 0)) as cross_border_transaction_count,
        sum(coalesce(total_loss_amount, 0)) as total_loss_amount,
        sum(coalesce(total_recovered_amount, 0)) as total_recovered_amount,
        max(ingestion_batch_id) as ingestion_batch_id,
        max(source_file_name) as source_file_name,
        max(ingested_at_utc) as ingested_at_utc
    from components
)
select
    current_timestamp as snapshot_at_utc,
    pe.total_payment_events,
    pe.total_high_risk_signals,
    pe.high_risk_payment_event_count,
    pe.total_fraud_alerts,
    pe.open_alert_count,
    pe.fraud_case_count,
    pe.open_case_count,
    pe.total_transactions,
    pe.cross_border_transaction_count,
    pe.total_loss_amount,
    pe.total_recovered_amount,
    {{ fraudlens_pct('pe.high_risk_payment_event_count', 'pe.total_payment_events') }} as high_risk_payment_event_rate_pct,
    {{ fraudlens_pct('pe.open_alert_count', 'pe.total_fraud_alerts') }} as open_alert_backlog_rate_pct,
    {{ fraudlens_pct('pe.open_case_count', 'pe.fraud_case_count') }} as open_case_backlog_rate_pct,
    {{ fraudlens_pct('pe.cross_border_transaction_count', 'pe.total_transactions') }} as cross_border_transaction_rate_pct,
    {{ fraudlens_pct('pe.total_recovered_amount', 'pe.total_loss_amount') }} as portfolio_recovery_rate_pct,
    {{ fraudlens_kpi_build_audit('pe') }}
from portfolio as pe
