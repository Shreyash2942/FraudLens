# KPI Glossary

Canonical KPI definitions for Issue `#53`.

## Daily Fraud Operations KPIs

- `alert_rate_pct`
  - formula: `total_fraud_alerts / total_transactions * 100`
  - grain: day
  - activity proxy using independent transaction/alert dates, not confirmed fraud incidence; may exceed 100%
- `high_severity_alert_rate_pct`
  - formula: `high_severity_alert_count / total_fraud_alerts * 100`
  - grain: day
- `fraud_case_open_rate_pct`
  - formula: `alerts_with_cases_count / total_fraud_alerts * 100`
  - grain: day
- `recovery_rate_pct`
  - formula: `total_recovered_amount / total_loss_amount * 100`
  - grain: day
- `reversal_rate_pct`
  - formula: `reversed_transaction_count / total_transactions * 100`
  - grain: day

## Portfolio Risk Snapshot KPIs

- `high_risk_payment_event_rate_pct`
  - formula: `high_risk_payment_event_count / total_payment_events * 100`
  - grain: snapshot
- `open_alert_backlog_rate_pct`
  - formula: `open_alert_count / total_fraud_alerts * 100`
  - grain: snapshot
- `open_case_backlog_rate_pct`
  - formula: `open_case_count / fraud_case_count * 100`
  - grain: snapshot
- `cross_border_transaction_rate_pct`
  - formula: `cross_border_transaction_count / total_transactions * 100`
  - grain: snapshot

## Calculation Contract

- zero or null denominator yields `0` (not null) in percentage KPIs
- percentages are expressed as numeric values in `[0, 100]` where applicable
- monetary aggregates do not acquire a common currency by aggregation; their dashboard publication remains blocked without a qualified currency/cohort contract

## Executive periods (#95)

`kpi_executive_periods` aggregates disjoint daily counts at ALL/calendar-month grain, then uses the same percentage macro for alert activity, high-severity share and linked-case share. Never average daily percentages or add overlapping ALL/month rows. The dashboard shows zero-denominator activity rates as not applicable. See the [executive guide](../../../../analytics/executive-dashboard.md) for coverage and publication limits.

## Published-slice contract (#98)

`fraud_case_open_rate_pct` measures linked-case presence among alerts, not investigation completion. Statuses are current recorded context, not historical as-of backlog. Snapshot context remains whole-build and period ratios use disjoint counts. The [alignment guide](../../../../analytics/kpi-alignment.md) records live macro/flag/count/filter qualification and publication limits; no confirmed-fraud, financial or source freshness certification is implied.
