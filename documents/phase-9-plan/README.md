# Phase 9: Analytics & Dashboard

Parent: [#92](https://github.com/Shreyash2942/FraudLens/issues/92). Delivery branch: `92-phase-9-analytics-dashboard`, based on validated main merge `9080111`; [PR #130](https://github.com/Shreyash2942/FraudLens/pull/130) remains draft for owner review. Implementation and documentation are available on this branch; this page does not assert they are merged to main or close the parent issue.

## Current delivered scope

Reviewers should start with the [dashboard guide](../../analytics/dashboard-guide.md), [published metric reference](../../analytics/metric-reference.md) and [analytics evidence index](../../analytics/README.md). The owner's no-spend requirement governs delivery: reuse existing local Docker Spark/Hive and synthetic Gold. Snowflake is an architectural target, not a provisioned or qualified BI endpoint.

| Issue | Delivered work and review entry |
| --- | --- |
| #93 | [Audiences/reporting questions](../../analytics/use-cases-dashboard-scope.md) and [source mapping](../../analytics/gold-model-mapping.md). Original design gates are historical context; current dispositions are recorded under #98. |
| #94 | [Local connection](../../analytics/connection-guide.md), curated metadata/samples and repeated access evidence. Ten required inspector models plus four optional registry models; the actual page dependencies remain mandatory for each dashboard. Application read allowlist, not server-enforced read-only RBAC. |
| #95 | [Executive overview](../../analytics/executive-dashboard.md), derived canonical KPI materialization, ALL/month weighted summaries and separate whole-build context. Existing facts/dimensions were not fully rebuilt. |
| #96 | [Operations](../../analytics/operations-dashboard.md), recorded alert/case/pattern views, distinct case coverage and unique ownership lookups. Missing SLA/closure timestamps remain unknown. |
| #97 | [Transaction/channel analysis](../../analytics/transactions-dashboard.md), preserved transaction grain, recorded device/branch-origin context and distinct linked-payment insights. |
| #98 | [Published KPI alignment](../../analytics/kpi-alignment.md), warehouse/count parity, centralized logic and filter/dimension qualification, with explicit unsupported-feature dispositions. |
| #99 | [Usability/performance](../../analytics/usability-performance.md), focused tabs, source-population controls, clearer coverage and measured local desktop/mobile behavior. |
| #100 | [Usage/structure/refresh/filter guide](../../analytics/dashboard-guide.md), [published source definitions](../../analytics/metric-reference.md), current README/index and documentation review. |

Each issue has four task commits. The final #100 issue record links the exact-head CI and documentation delivery. Earlier source/browser evidence retains its recorded hashes and dates; #100 is a documentation review and does not claim a new runtime test. Parent #92 and the draft PR remain available for owner review; no merge, release or next-phase activation is performed here.

## Qualification and remaining boundaries

#94 initially found the two canonical KPI tables absent. #95 subsequently built those and the period model. #98 qualified the supported published slice through four warehouse tests and a stable-data observation window; #99 expanded current filter checks to 104 scenarios and measured local responsiveness. These are distinct dated qualifications, not a claim of an end-to-end current-source pipeline rebuild.

The [publication contract](../../analytics/metric-contract.json) blocks financial/FX/profitability headlines without currency/cohort contracts, confirmed fraud outcomes, measured resolution duration, live-overdue SLA, qualified event-time device/organization histories and production freshness claims. Missing timestamps, unknown flags and unmapped dimensions remain explicit. These limits are part of the delivered local portfolio scope, not permission to publish unsupported features.

The existing local runtime is the accepted no-spend surrogate for this phase. Live Snowflake, warehouse RBAC, public hosting, cold-engine/concurrency qualification and production/test environment rollout are not established by this delivery. The separate Phase 8 documentation PR #129 remains outside this change; neither PR is merged here.
