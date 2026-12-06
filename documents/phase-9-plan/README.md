# Phase 9: Analytics & Dashboard

Parent: [#92](https://github.com/Shreyash2942/FraudLens/issues/92). Branch: `92-phase-9-analytics-dashboard`, based on validated main merge `9080111`.

Start with [analytics use cases and dashboard scope](../../analytics/use-cases-dashboard-scope.md), the issue #93 design. The owner requires a no-spend portfolio: reuse local Docker Spark/Hive Gold and synthetic data. Snowflake is an architectural target, not a provisioned or qualified BI source. Do not mark the original Snowflake wording complete based on a local demo.

The [Gold mapping](../../analytics/gold-model-mapping.md) records actual dbt aliases/grains and known definition/filter/currency gaps. In particular, current KPI schema descriptions and rate guardrails require reconciliation with SQL before affected panels can be published.

| Order | Issue | Delivery |
| --- | --- | --- |
| P0 | #93 | Audience, reporting questions, scope/controls and source-model mapping; four task commits. |
| P0 | #94 | [Streamlit/Hive connection](../../analytics/connection-guide.md): ten required facts/dimensions read live, column/key checks pass and three repeated access checks pass. Application query allowlist; no server-enforced read-only account is claimed. |
| P0 alongside build | #98 | [Published KPI alignment](../../analytics/kpi-alignment.md): live dbt/count parity, centralized logic, filter/grain and dimension checks; unsupported financial/outcome/freshness claims blocked. |
| P1 | #95 | [Executive overview](../../analytics/executive-dashboard.md): live activity cards, daily trends, governed ALL/month ratios and separate whole-build context. |
| P1 | #96 | [Fraud operations](../../analytics/operations-dashboard.md): live alert volume, recorded status/case coverage, source patterns, validated ownership/date filters and bounded detail. |
| P1 | #97 | [Transaction/channel analysis](../../analytics/transactions-dashboard.md): transaction volume, device/channel context, branch-origin activity and distinct linked-payment insights. |
| P1 | #99 | [Usability and performance](../../analytics/usability-performance.md): focused tabs, source-population controls, readable coverage and measured local responsiveness. |
| P1 | #100 | Analytics connection/usage/refresh/provenance documentation and portfolio handoff. |

Issue #93 identifies gates; it does not silently amend KPI SQL or tests. #98 may begin before dependent panels are published, despite its later issue number. Parent #92 remains open until actual access, dashboards, reconciliation, usability and documentation evidence exist. The separate Phase 8 documentation PR #129 is not merged by this phase's scope work.

Live #94 metadata found the two canonical KPI tables absent. They must be materialized/qualified before dependent KPI visuals are called ready; the client exposes that gap instead of duplicating formulas. Physical tables also need current-source/build/freshness reconciliation under #98. No Gold tables were created or altered by the connection work.

Issue #95 materialized and narrowly qualified the canonical KPIs plus a new executive period model. The activity-proxy definition and conflicting rate bound/schema prose are aligned for this page; no confirmed-fraud or monetary headline is published. Source-count and period-ratio SQL tests, build-aware bundle checks and desktop/mobile browser evidence qualify this slice. Full upstream build freshness and remaining dashboards/currencies/joins still belong to #98.

Issue #96 reads existing Gold facts and unique ownership dimensions without warehouse writes. The selected operations slice preserves alert counts before/after joins and reports unknown SLA/closure-time coverage explicitly: recorded CLOSED cases do not acquire invented resolution durations. Parent #92 and #97-#100 remain open; broader source freshness and cross-dashboard reconciliation are not completed by this page.

Issue #97 retains transaction grain across channel/device/branch/region lookups and counts payment measures once per linked instruction. Device profiles are recorded context, branch origin has no customer-residency fallback, and missing payment context stays explicit. No monetary headline, new fraud definition or full source-freshness claim is added. Parent #92 and #98-#100 remain open.

Issue #98 qualifies the currently published synthetic local views under the [metric contract](../../analytics/metric-contract.json). Unsupported monetary, confirmed-outcome, event-time and production freshness claims remain explicitly blocked, requiring new source contracts before expansion. Four warehouse tests, stable-data-window proof, 89 observed filter scenarios, source-key/dimension checks and policy tests supply the scoped evidence. Parent #92 and #99-#100 remain open. Earlier #98 gate references describe the pre-qualification design state.

Issue #99 refines workspace navigation, source-population controls, visual hierarchy and local performance. Its [qualification guide](../../analytics/usability-performance.md) defines bounded review targets, reproducible checks and current evidence. Earlier pending #99 references describe historical delivery state. Parent #92 and final usage/handoff documentation #100 remain open.
