# KPI Lineage

## `kpi_daily_fraud_operations`

- upstream facts:
  - `fact_daily_fraud_metrics`
- metric groups:
  - alert volume and severity
  - linked-case coverage (not investigation completion)
  - reversal activity; recovery fields remain currency-gated

## `kpi_portfolio_risk_snapshot`

- upstream facts:
  - `fact_payment_events`
  - `fact_daily_fraud_metrics`
- metric groups:
  - high-risk event concentration
  - alert/case backlog posture
  - cross-border activity; recovery fields remain currency-gated

## Operational Notes

- expected grain:
  - daily model: one row per `metric_date`
  - snapshot model: one row per build invocation
- percentage metrics are standardized using shared KPI macros.

## Executive period and dashboard lineage (#98)

`kpi_executive_periods` consumes `kpi_daily_fraud_operations` at ALL/calendar-month grain; overlapping period rows are never summed together. Three local dashboard exposures now declare the exact consumed models and low portfolio maturity. The [publication contract](../../../../analytics/metric-contract.json) and [qualification](../../../../analytics/kpi-alignment.md) distinguish supported counts/source rates from blocked financial, confirmed-outcome, event-time and production freshness claims.
