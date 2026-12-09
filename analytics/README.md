# Analytics

Start with the [dashboard guide](dashboard-guide.md) for setup, workspace purpose, a stakeholder walkthrough, refresh states, filters and bounded detail navigation. Use the [published metric reference](metric-reference.md) to interpret each card and chart against its governed Gold source.

## Reading paths

| Need | Document |
| --- | --- |
| Run a local demonstration or understand page behavior | [Dashboard guide](dashboard-guide.md) |
| Identify displayed metric sources, units and missing-data meaning | [Published metric reference](metric-reference.md) |
| Configure host-side Hive access or diagnose model visibility | [Connection guide](connection-guide.md) |
| Review executive KPI builds and period/snapshot separation | [Executive dashboard](executive-dashboard.md) |
| Review recorded alert/case/pattern and ownership behavior | [Fraud operations dashboard](operations-dashboard.md) |
| Review transaction/channel/device/branch and distinct-payment behavior | [Transaction and channel dashboard](transactions-dashboard.md) |
| Review metric ownership, SQL parity and blocked publications | [KPI alignment](kpi-alignment.md) and [machine-readable publication contract](metric-contract.json) |
| Review local usability and performance observations | [Usability/performance](usability-performance.md) |
| Review original business questions and source grain decisions | [Use cases and scope](use-cases-dashboard-scope.md), [Gold mapping](gold-model-mapping.md) and [delivery plan](../documents/phase-9-plan/README.md) |

The client runs at `http://127.0.0.1:8501` using the existing local Docker Spark/Hive runtime and synthetic Gold data. It provisions no paid resources, additional containers or public hosting. Snowflake remains an architectural target; local application read restrictions are not warehouse-enforced read-only RBAC or production authentication. Follow the setup guide before launching `python -m streamlit run analytics/app.py`.

## Evidence and review state

| Delivery | Versioned evidence and interpretation |
| --- | --- |
| #94 source access | [Schema/key access](evidence/issue-94-schema-access.json) and [connection stability](evidence/issue-94-connection-stability.json); historical initial connection slice, including then-missing KPIs. |
| #95 Executive | [Executive evidence](evidence/issue-95-executive-dashboard.json); subsequent derived KPI materialization and page qualification. |
| #96 Operations | [Operations evidence](evidence/issue-96-operations-dashboard.json); recorded alert/case/ownership slice and explicit missing SLA/closure coverage. |
| #97 Transactions | [Transaction evidence](evidence/issue-97-transactions-dashboard.json); preserved transaction grain and distinct linked-payment context. |
| #98 published metric alignment | [Alignment evidence](evidence/issue-98-kpi-alignment.json); four passing warehouse tests and source/data-window qualification for that report's snapshot. |
| #99 local usability/performance | [Usability evidence](evidence/issue-99-usability-performance.json); subsequent 104-filter review and desktop/mobile timing sample. |
| #100 documentation | Current dashboard/metric guides and this index; source-reviewed documentation, not a new live warehouse, browser or performance run. Exact-head CI is linked in the GitHub issue/PR delivery record. |

Evidence keeps its original source hashes, dates and scope. Earlier missing-model findings are not rewritten as current failures; later browser/count findings are not retroactive evidence for older sources. Samples are not today's guaranteed row counts, latency or source freshness. Screenshots and operator logs remain local; public reports contain aggregate observations and source fingerprints.

The Phase 9 implementation and documentation are delivered on `92-phase-9-analytics-dashboard` in [draft PR #130](https://github.com/Shreyash2942/FraudLens/pull/130). Parent [#92](https://github.com/Shreyash2942/FraudLens/issues/92) remains open for owner review; this documentation does not merge the PR or provision the next phase. Unsupported financial/FX, confirmed-outcome, duration, live-SLA, event-time-history and production freshness claims remain blocked by the publication contract.
