# Dashboard usability and local performance

For current setup, workspace navigation, filters, detail limits and refresh instructions, start with the [dashboard guide](dashboard-guide.md) and [published metric reference](metric-reference.md). This page retains its dated implementation/evidence context; earlier pending #98-#100 references describe that delivery stage. Current documentation is delivered in draft PR #130; parent #92 remains under owner review.

Issue [#99](https://github.com/Shreyash2942/FraudLens/issues/99) refines the three published synthetic portfolio workspaces. The [KPI publication contract](kpi-alignment.md) remains authoritative: these changes add navigation and source-population controls, not new ratios, fraud definitions, currency conversion or outcome claims.

## Demonstration flow

1. Start the [loopback client](connection-guide.md) and choose a workspace in the sidebar.
2. Load Gold data explicitly. The button changes to **Refresh Gold data** after success. Nothing loads automatically when opening an unused workspace.
3. Review the headline cards, then explore a named tab. Operations separates Overview, Cases and SLA, Patterns, and Alert context. Transactions separates Overview, Channels, Branches, Payments, and Context. Native tabs keep secondary charts and bounded detail off the main reading path; their content is computed eagerly for fast client-side switching, following the pinned [Streamlit tab behavior](https://docs.streamlit.io/develop/api-reference/layout/st.tabs).
4. Use the page's filters and reset before moving to another workspace. Refresh reads the current source and resets that page's population controls. A failed refresh removes the old results instead of showing stale metrics.

The executive whole-build snapshot is visually separated above period trends and is unaffected by reporting-period selection. Operations places alert, distinct-case and timestamp-coverage cards together; zero closure timestamps are coverage findings, not a measured zero resolution time. Charts use readable category names, and secondary definitions/provenance stay available. The minimal toolbar and native responsive layout support a local portfolio demonstration without exposing a deployment action.

## Population controls

| Workspace | Available controls and scope |
| --- | --- |
| Executive | Existing ALL/calendar-month Gold periods and **All observed dates** reset. Snapshot context remains independent. No dimensional/global-rate slicing is introduced. |
| Operations | Inclusive alert-created dates; severity, alert status, queue, owning business unit/team/region, recorded signal type, risk level, alert type and alert source. Ten category controls select alerts; case views deduplicate cases linked to that same selection. |
| Transactions | Inclusive transaction dates; the ten reviewed status, rail, channel, device, branch-origin and nullable source-flag controls. Payment views use distinct linked instructions with independent event dates. |

Operations and Transactions include **Last 7 days**, **Last 30 days**, **Reset filters**, and an active-selection summary. Quick windows count calendar days inclusively backward from the latest loaded activity date, never from today's date. Sparse observations remain gaps; these buttons do not fabricate missing daily activity. Reset clears that page's categories and restores its complete loaded date window. Empty category selections include all values, and unknown categories remain selectable. Region roles never substitute customer geography or a different owning entity.

## Review targets and evidence

Targets apply to this owner's existing local Hive service and current bounded synthetic slice. They are portfolio review criteria, not a service SLA or a concurrency/production scale guarantee.

| Measurement | Target |
| --- | --- |
| First browser-session data load or explicit refresh, including rendering | At most 15 seconds per workspace |
| Browser filter/reset/date-shortcut/tab action | At most 2 seconds |
| In-memory parser-prepared date selection and distinct case/payment selection | At most 0.5 seconds per sampled operation |
| Filter/navigation source reads | No automatic warehouse rereads; only explicit load/refresh reads |

The pre-performance-review first-session observations were approximately 2.34 seconds Executive, 1.34 seconds Operations and 1.83 seconds Transactions. The Hive service was already running; these are not fresh-container or cold-engine startup measurements. Final observations and local screenshot fingerprints are recorded in the [sanitized qualification evidence](evidence/issue-99-usability-performance.json). A small local sample does not establish a before/after speedup or statistical latency percentile.

Data stays within the existing source read limits and a browser session's validated population. No cross-user query cache, shared cursor, new warehouse connection pool, background polling or automatic source refresh is added. Prepared transaction payment context is reused for filter reruns, and a failed refresh clears it with the other transaction results. Session load time records an observation; it does not certify source freshness. Existing 60-second per-query network/server bounds remain independent of these measured end-to-end review targets.

## Repeat the review

```text
python -m streamlit run analytics/app.py
python -m scripts.analytics.benchmark_dashboard --repeats 3 --report .ci-artifacts/issue99-performance.json
python -m pytest tests/analytics -q
```

The benchmark performs one bounded live read per workspace bundle, validates the source frames, and repeats in-memory interactions without rereading Hive. It exports aggregate population/timing data and normalized public source hashes, without row values or connection settings. Empty/invalid data and exceeded targets do not produce a passing result. It measures load/parser/filter CPU separately from browser rendering; it does not replace the browser review.

For the browser review, use a new Chromium session, record the time through stable metric rendering, and exercise period selection, OPEN alert selection, recorded risk selection, reversal flags, both date shortcuts, reset, every tab and explicit refresh. Check executive snapshot isolation, cross-page independence and unchanged default totals after reset/refresh. Review desktop 1440px and mobile 390px widths, including all tabs, for page overflow and visible exceptions. Keep screenshots and browser diagnostics local; publish aggregate results and source fingerprints only. Refresh the running Streamlit process after source updates so the review uses current imported modules.

All work reuses the existing Docker Hive container. No paid resource, additional container, warehouse source write, external publishing or production activation is part of this qualification. Financial/outcome/freshness limitations from #98 remain in force. Parent #92 remains open for review; the [dashboard guide](dashboard-guide.md) provides the completed #100 usage documentation.
