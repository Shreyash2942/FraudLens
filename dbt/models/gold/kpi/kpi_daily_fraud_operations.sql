{{ config(alias='gold_kpi_daily_fraud_operations', tags=['gold', 'kpi']) }}

select
    fdm.metric_date,
    fdm.calendar_year,
    fdm.calendar_quarter,
    fdm.calendar_month,
    fdm.calendar_month_name,
    fdm.total_transactions,
    fdm.total_fraud_alerts,
    fdm.high_severity_alert_count,
    fdm.alerts_with_cases_count,
    fdm.total_loss_amount,
    fdm.total_recovered_amount,
    fdm.reversed_transaction_count,
    fdm.cross_border_transaction_count,
    {{ fraudlens_pct('fdm.total_fraud_alerts', 'fdm.total_transactions') }} as alert_rate_pct,
    {{ fraudlens_pct('fdm.high_severity_alert_count', 'fdm.total_fraud_alerts') }} as high_severity_alert_rate_pct,
    {{ fraudlens_pct('fdm.alerts_with_cases_count', 'fdm.total_fraud_alerts') }} as fraud_case_open_rate_pct,
    {{ fraudlens_pct('fdm.total_recovered_amount', 'fdm.total_loss_amount') }} as recovery_rate_pct,
    {{ fraudlens_pct('fdm.reversed_transaction_count', 'fdm.total_transactions') }} as reversal_rate_pct,
    {{ fraudlens_kpi_build_audit('fdm') }}
from {{ ref('fact_daily_fraud_metrics') }} as fdm
