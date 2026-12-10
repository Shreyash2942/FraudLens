# Published dashboard metric reference

This reference maps the metrics actually presented by the three workspaces to governed Gold sources. It is a consumption guide, not a new calculation specification. The [publication contract](metric-contract.json), [canonical glossary](../dbt/models/gold/kpi/KPI_GLOSSARY.md), [KPI lineage](../dbt/models/gold/kpi/KPI_LINEAGE.md) and linked SQL remain authoritative. See the [dashboard guide](dashboard-guide.md) for the reviewer walkthrough.

All table names below are in the fixed `gold` database. Logical model names resolve to their `gold_...` aliases through the [curated registry](gold-models.json). Executive rates are supplied by dbt; the BI layer does not recalculate, cap or average them. The other pages use reviewed source counts, distinct populations and recorded flags.

## Executive overview

| Visible card or chart | Gold source and fields | Unit, population and interpretation |
| --- | --- | --- |
| Fraud-alert activity rate | `gold_kpi_executive_periods.alert_rate_pct`; daily rate line uses `gold_kpi_daily_fraud_operations.alert_rate_pct` | Percent for selected ALL/calendar month or observed day. Gold defines alert count / transaction count * 100 using independent activity dates. It is an activity proxy, not confirmed fraud incidence or a matched cohort; values above 100% are valid. |
| Transactions | `gold_kpi_executive_periods.total_transactions`; daily chart uses the same field in `gold_kpi_daily_fraud_operations` | Transaction count for the selected period or observed transaction date. |
| Fraud alerts | `gold_kpi_executive_periods.total_fraud_alerts`; daily chart uses the daily model's field | Alert count for the selected period or alert-created date. Alerts are not confirmed fraud cases. |
| High-severity alerts | `gold_kpi_executive_periods.high_severity_alert_count` | Count of recorded HIGH/CRITICAL alerts in the selected period. This is a count, not a filtered severity percentage. |
| High-risk payment events | `gold_kpi_portfolio_risk_snapshot.high_risk_payment_event_count` | Count across the whole build. The persisted payment-event flag reflects existing Gold risk/alert classifications; it is not model accuracy or a new BI threshold. |
| Open alerts | `gold_kpi_portfolio_risk_snapshot.open_alert_count` | Whole-build recorded alert backlog count from the existing Gold rollup. It does not follow the reporting period and is not historical as-of backlog. |

The [daily KPI SQL](../dbt/models/gold/kpi/kpi_daily_fraud_operations.sql) consumes [daily facts](../dbt/models/gold/facts/fact_daily_fraud_metrics.sql). The [period SQL](../dbt/models/gold/kpi/kpi_executive_periods.sql) aggregates disjoint daily counts into `ALL` and `YYYY-MM`, then calculates each period's rates through the shared [percentage macro](../dbt/macros/kpi_metrics.sql). Never sum overlapping ALL/month rows or average the daily percentages. The [snapshot SQL](../dbt/models/gold/kpi/kpi_portfolio_risk_snapshot.sql) consumes payment-event and daily facts for a single build.

Gold's shared percentage macro returns zero when the denominator is zero or null. The executive activity display instead labels a zero-transaction denominator **Not applicable** and leaves a gap in the rate line; it does not introduce a different rate formula. Missing daily observations remain gaps, while a measured count of zero remains a source value. Model availability alone does not establish complete source coverage.

`high_severity_alert_rate_pct` uses alerts as denominator; `fraud_case_open_rate_pct` measures alerts with linked cases / alerts; `reversal_rate_pct` uses transactions. These governed fields and snapshot percentage fields are not additional visible headline cards in the current app. Linked-case presence is not investigation completion. Monetary recovery fields in the wider warehouse glossary are not approved dashboard headlines.

## Fraud operations

Source: [fact_fraud_alerts](../dbt/models/gold/facts/fact_fraud_alerts.sql), physical alias `gold_fact_fraud_alerts`, validated at one row per `fraud_alert_id`. All views use the selected alert-created-date population.

| Visible measure | Source fields and permitted presentation | Interpretation |
| --- | --- | --- |
| Recorded alerts; daily, severity, queue, status and pattern counts | Count selected alert rows; classify by `alert_created_date`, `alert_severity`, `queue_code`, `alert_status`, `signal_type_code`, `risk_level`, `alert_type_code` or `alert_source_code` | Existing recorded activity/classifications. Unknown categories stay included; associations are not confirmed fraud, causality or model accuracy. |
| Linked cases (distinct); case-status chart | Distinct non-null `fraud_case_id`, with consistent repeated case attributes; group by `case_status` | Cases linked to the selected alerts, not all platform cases or cases opened during the selected dates. |
| Alerts without linked case | Count selected rows with missing `fraud_case_id` | Link coverage, not a case-opening failure rate. |
| Cases with closure timestamp | Distinct linked cases whose `case_closed_at` is present | Timestamp coverage. A CLOSED label without a timestamp does not yield a measured duration. |
| Recorded case-context coverage | Distinct linked cases with `case_opened_at`, `case_closed_at`, `decision_count > 0` or `disposition_count > 0` | Presence of records; not confirmed outcomes, recoveries or an investigation completion rate. |
| Case-opening SLA flag coverage | Counts of `is_sla_breached` true, false and unknown over selected alerts | Gold compares case opening with `service_level_due_at`; missing inputs remain unknown. This is not a live overdue-alert or resolution SLA. |

Ownership labels use unique left lookups through `dim_business_unit`, `dim_analyst_team` and `dim_region`. Operational region follows the **owning business unit**, not team-region metadata, customer residency or transaction origin. Unassigned/unmapped ownership remains visible. No ownership percentage is computed in BI.

## Transaction and channel analysis

Source: [fact_transactions](../dbt/models/gold/facts/fact_transactions.sql), alias `gold_fact_transactions`, one validated row per `payment_transaction_id`. Channel/device/branch/region lookups preserve that transaction population.

| Visible measure | Source fields and permitted presentation | Interpretation |
| --- | --- | --- |
| Transactions; daily/status/rail/channel/device/branch distributions | Count selected transaction rows at `transaction_date`, grouped by reviewed recorded fields | Activity counts, not money, profitability, confirmed fraud or device inventory. |
| Reversal flag true | Count `is_reversal == true` | Gold sets this for REVERSED status **or** a non-null reversal reason. Filtering status REVERSED can therefore differ from filtering the broader reversal flag. |
| Cross-border flag true | Count `is_cross_border == true` | Recorded instruction-derived source flag, not a fraud classification or computed geography rule. Unknown flags are reported separately. |
| Distinct recorded device IDs | Distinct non-null `device_id` on selected transactions | Referenced IDs, not the number of device profiles in `gold_dim_device`. |
| Transactions without matched device profile | Count selected rows without a matching unique device lookup | Lookup coverage. Recorded profiles are not qualified event-time device histories. |
| Linked payment instructions | Distinct referenced `payment_instruction_id` values with matching [fact_payment_events](../dbt/models/gold/facts/fact_payment_events.sql) rows (`gold_fact_payment_events`) | Each instruction is selected once, even if several transactions reference it. |
| High-risk payment flag true | Count `is_high_risk_payment_event == true` over selected instruction rows | Existing Gold flag: at least one HIGH/CRITICAL risk signal or high-severity alert. No BI risk score or fraud confirmation is introduced. |
| Recorded payment alert count | Sum `fraud_alert_count` once per selected instruction | Existing per-instruction Gold rollup; never sum repeated payment measures on transaction rows. |
| Missing payment context | Count selected transactions with a missing or unmatched instruction reference | Transaction link coverage, not a count of missing unique payments or a measured zero-risk population. |

Payment status and daily payment charts use the same distinct instruction population, at its own `payment_event_date`. They may extend outside the transaction-date window. When no payment row matches, linked instructions is zero and missing context is shown; risk and alert cards read **Not available** rather than implying observed zero risk.

Transaction region follows `channel_event_id -> branch_id -> region_id`, using channel-event, branch and region dimensions. It is **branch-origin region**, without customer-geography fallback. Recorded device attributes are joined by `device_id`. Unknown, unmapped and no-recorded-branch populations remain in totals.

## Supporting lookup lineage

| Governed dimension | Physical alias and lookup key | Published role |
| --- | --- | --- |
| [dim_channel](../dbt/models/gold/dimensions/dim_channel.sql) | `gold_dim_channel`, `channel_event_id` | Recorded transaction channel and branch reference; channel code alone is not the join key. |
| [dim_device](../dbt/models/gold/dimensions/dim_device.sql) | `gold_dim_device`, `device_id` | Recorded operating system, device status and risk band; not qualified event-time history. |
| [dim_branch](../dbt/models/gold/dimensions/dim_branch.sql) | `gold_dim_branch`, `branch_id` | Recorded channel branch and its region reference. |
| [dim_region](../dbt/models/gold/dimensions/dim_region.sql) | `gold_dim_region`, `region_id` | Branch-origin region on Transactions; owning-business-unit region on Operations. These roles are separate. |
| [dim_business_unit](../dbt/models/gold/dimensions/dim_business_unit.sql) | `gold_dim_business_unit`, `business_unit_id` | Recorded Operations owning business unit and its region reference. |
| [dim_analyst_team](../dbt/models/gold/dimensions/dim_analyst_team.sql) | `gold_dim_analyst_team`, `analyst_team_id` | Recorded Operations owning analyst team; team geography does not replace business-unit geography. |

Each lookup is checked for unique/non-null keys and preserves its source fact population. The registry and exposure dependencies identify the selected columns/models; no customer/account lookup or implicit ownership/geography substitution is added by this documentation.

## Publication and verification boundaries

Monetary/FX/profitability headlines require a qualified currency/cohort contract; mixed-currency aggregates do not acquire a common currency. Confirmed outcomes, resolution duration, live-overdue SLA and effective-dated device/organization history require additional governed source contracts. Build/load timestamps do not certify pipeline freshness. The connection inspector's bounded raw samples are diagnostics, not approved business KPIs.

The [alignment guide](kpi-alignment.md) records the SQL, source-count, flag, filter and dimension qualification, including its stable-data observation window. [Dashboard exposures](../dbt/models/gold/gold_exposures.yml) declare the three actual local consumers and dependencies at low portfolio maturity. The [publication guard](metric_policy.py) and regression checks supplement that evidence; metadata validation or a passing warehouse-free CI run alone is not a new live warehouse reconciliation.
