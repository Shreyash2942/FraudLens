# Fraud operations dashboard

For current setup, workspace navigation, filters, detail limits and refresh instructions, start with the [dashboard guide](dashboard-guide.md) and [published metric reference](metric-reference.md). This page retains its dated implementation/evidence context; earlier pending #98-#100 references describe that delivery stage. Current documentation is delivered in draft PR #130; parent #92 remains under owner review.

Issue [#96](https://github.com/Shreyash2942/FraudLens/issues/96) implements the operations page for reporting questions Q04/Q05 and recorded suspicious-pattern review. Start the [local client](connection-guide.md), open `http://127.0.0.1:8501`, select **Fraud operations**, then **Load operational dashboard**. The portfolio uses the existing Docker Hive container and synthetic Gold data; no paid resources, additional containers or warehouse writes are required.

## Views and operational use

| View | Question and source meaning |
| --- | --- |
| Alert volume | Daily alert-created-date counts, severity and queue mix. Each validated alert contributes once; missing dates remain gaps. Daily bars remain visible for a single selected day. This is activity, not historical backlog or confirmed fraud incidence. |
| Recorded status and resolution context | Alert-status counts; distinct linked case-status counts; linked/unlinked coverage; available case timestamps and decision/disposition-record presence. Repeated case identifiers are deduplicated, and conflicting case attributes block the load. No missing closure time, outcome or resolution duration is invented. |
| Case-opening SLA coverage | Counts of Gold `is_sla_breached` true, false and unknown. The source flag compares case opening with its due time. Unknown is not compliant; the flag is not a live overdue-alert or resolution SLA. |
| Suspicious-pattern breakdowns | Alert counts by recorded signal type, risk level, alert type and alert source; risk/severity cross-tab. Counts describe alert associations, not unique signals, causality, confirmed fraud or model accuracy. Full category labels and counts are available in the expandable table. |
| Alert context | Up to 100 selected synthetic alerts with source classifications, owning organization and case context; a selected-alert view shows recorded case fields. Charts use the complete filtered population, not the preview subset. No account/customer/payment browsing or write-back is added. |

All classifications come from `gold.gold_fact_fraud_alerts`. The presentation performs additive row counts and distinct-case coverage only; it introduces no fraud rule, threshold, ratio, currency conversion or business outcome. Global executive KPIs are not reused as operational filtered rates.

## Filters, grain and unknown ownership

The default is complete loaded coverage. Choose an inclusive alert-created-date range, then optionally severity, alert status, queue, owning business unit, owning analyst team and owning business-unit region, plus recorded signal type, risk level, alert type and alert source. Empty multiselects include all values. The same filtered alert population feeds every chart, case view and detail panel. Case counts describe distinct cases linked to selected alerts, not all cases in the platform or cases opened during the chosen dates.

Filters use existing Gold dimensions through unique keys:

- Alert `owning_business_unit_id` to `gold_dim_business_unit.business_unit_id`.
- Alert `owning_analyst_team_id` to `gold_dim_analyst_team.analyst_team_id`.
- Owning business-unit `region_id` to `gold_dim_region.region_id`.

Team-region metadata is not substituted for business-unit region. Operational region is neither transaction origin nor customer residency. All lookups are validated many-to-one left joins; duplicate/null lookup keys or row-count changes fail the load. Unassigned identifiers, unmapped identifiers, unnamed dimensions and unknown region remain explicit, retaining every source alert. Labels include organization identifiers to keep similarly named entities distinct. No currency or batch filter is implied.

A filtered-out result, empty source and failed load have different messages. Failed refresh removes previous operational cards; it never retains stale totals or fabricates zero activity. Successful refresh resets date/category controls to the newly loaded coverage. Filters/drill-through operate on the loaded validated data and issue no user-supplied warehouse SQL.

## Read boundary and provenance

The connection selects 28 reviewed alert columns with a 10,001-row sentinel, accepting at most 10,000 alerts. Each of the three ownership lookups accepts at most 1,000 rows with an extra sentinel. Exceeding a limit or returning malformed rows fails explicitly. The bounded reads reuse fresh sessions, fixed identifiers, deadlines, cleanup and sanitized errors. A warehouse sort is unnecessary; the client orders dates/previews. This is application-enforced read access over local Hive NONE transport, not authenticated warehouse RBAC.

The source panel records load time, lineage-identifier coverage and the latest available processing timestamp. These do not prove current-source build freshness. Existing physical Gold facts are read without rebuilding or altering them; some current-source audit columns remain absent from the older runtime. The operations slice does not certify a full upstream pipeline rebuild, Snowflake deployment or all-dashboard reconciliation. Those gates remain #98; cross-page usability/performance and final handoff remain #99/#100.

## Live qualification

```text
python -m analytics.validate_operations --report .ci-artifacts/issue96-operations.json
python -m pytest tests/analytics -q
```

The validator independently queries the Gold row/distinct/null alert-key counts, checks complete bounded-read coverage, validates lookup uniqueness and before/after counts, compares category breakdowns with raw source records, and checks date/status/queue/ownership/region filter scenarios. It records aggregate counts and LF-normalized source fingerprints, not banking records or private provider errors. Offline regression fixtures test failure states and case deduplication separately from actual Hive access.

The December 2 qualification found 70 unique alerts and 34 distinct linked cases; 36 alerts have no linked case. All 34 cases have recorded status `CLOSED`, but **none has a closure timestamp**. All 70 case-opening SLA flags are **unknown**. Twenty-eight linked cases have disposition records; record presence does not identify their outcome. These gaps remain visible; no duration, completed-investigation percentage, live-overdue count or financial headline is published.

See the [sanitized delivery evidence](evidence/issue-96-operations-dashboard.json) for actual source counts, filter results and desktop/mobile checks. Screenshots are local operator artifacts under ignored `.ci-artifacts/`. Hosted CI is warehouse-free and is separate from live Docker/browser qualification. The four task commits cover volume (`644a8f9`), status/resolution (`1ed3e45`), suspicious patterns (`ecc69c0`) and operational analysis/qualification in the containing fourth commit.

## Published metric qualification (#98)

See the [KPI alignment contract and evidence](kpi-alignment.md) for the current published-slice qualification and explicit blocked-feature decisions. Earlier #98 gate references in this document describe the pre-qualification scope. Financial/outcome/duration/event-time/freshness features remain unavailable until new governed contracts and evidence exist; their absence is not a completed production capability. The [usability guide](usability-performance.md) and [dashboard guide](dashboard-guide.md) provide the subsequent review and documentation.

## Current usability review (#99)

The [usability and performance guide](usability-performance.md) supersedes earlier pending #99 references for the supported local slice. Named tabs, clearer headline coverage, page-local population controls and measured browser/load behavior are qualified there. Existing monetary/outcome/freshness publication limits remain; the [dashboard guide](dashboard-guide.md) provides the completed #100 usage documentation.
