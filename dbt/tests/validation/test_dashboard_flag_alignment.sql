{{ config(tags=['quality', 'quality_critical', 'gold', 'tier_1_critical']) }}

-- Persisted Gold flags must agree with the existing fact-model definitions.
-- This is warehouse validation, not a second classification implementation in BI.
with violations as (
    select 'transaction_reversal_definition' as check_name, payment_transaction_id as grain_id
    from {{ ref('fact_transactions') }}
    where is_reversal is null or is_reversal <> case
        when transaction_status = 'REVERSED' or reversal_reason_code is not null then true else false end
    union all
    select 'alert_severity_definition', fraud_alert_id from {{ ref('fact_fraud_alerts') }}
    where is_high_severity_alert is null or is_high_severity_alert <> case
        when alert_severity in ('HIGH', 'CRITICAL') then true else false end
    union all
    select 'payment_risk_definition', payment_instruction_id from {{ ref('fact_payment_events') }}
    where is_high_risk_payment_event is null or is_high_risk_payment_event <> case
        when coalesce(high_risk_signal_count, 0) > 0 or coalesce(high_severity_alert_count, 0) > 0 then true else false end
    union all
    select 'case_opening_sla_definition', fraud_alert_id from {{ ref('fact_fraud_alerts') }}
    where ((case_opened_at is null or service_level_due_at is null) and is_sla_breached is not null)
       or (case_opened_at is not null and service_level_due_at is not null
           and (is_sla_breached is null or is_sla_breached <> case when case_opened_at > service_level_due_at then true else false end))
    union all
    select 'payment_cross_border_attribution', t.payment_transaction_id
    from {{ ref('fact_transactions') }} t
    inner join {{ ref('fact_payment_events') }} p on t.payment_instruction_id = p.payment_instruction_id
    where (t.is_cross_border is null and p.is_cross_border is not null)
       or (t.is_cross_border is not null and p.is_cross_border is null)
       or t.is_cross_border <> p.is_cross_border
    union all
    select 'uncapped_activity_macro', 'controlled_200_percent'
    where abs({{ fraudlens_pct('2.0', '1.0') }} - 200.0) > 0.0001
    union all
    select 'zero_denominator_macro', 'controlled_zero'
    where {{ fraudlens_pct('1.0', '0') }} <> 0
)
select * from violations
