# Dashboard KPI alignment and publication contract

For current setup, workspace navigation, filters, detail limits and refresh instructions, start with the [dashboard guide](dashboard-guide.md) and [published metric reference](metric-reference.md). This page retains its dated implementation/evidence context; earlier pending #98-#100 references describe that delivery stage. Current documentation is delivered in draft PR #130; parent #92 remains under owner review.

Issue [#98](https://github.com/Shreyash2942/FraudLens/issues/98) qualifies the **published synthetic local dashboard slice**. The [metric contract](metric-contract.json) binds all three workspaces to dbt Gold models, selected fields, permitted presentation operations, date/filter grain and dimension roles. This is point-in-time portfolio evidence, not production acceptance, a full upstream rebuild or a freshness SLA.

## Metric ownership and reconciliation

| Workspace | Governed source and permitted consumption |
| --- | --- |
| Executive | Daily and ALL/month KPI rows supply percentages directly; no Python percentage calculation, clamping or average of daily rates. Daily counts reconcile to transaction-date, alert-created-date and payment-event-date observations independently. Whole-build snapshot counts/rates reconcile to payment facts and remain outside period filters. |
| Fraud operations | Counts at unique alert grain; case views use consistent distinct case IDs. Decision/disposition presence and missing timestamps describe coverage, not outcomes. Nullable case-opening SLA remains unknown where its inputs are missing. Severity/status/queue/pattern and ownership breakdowns retain unknown buckets. |
| Transaction/channel | Counts at unique transaction grain. Channel-event, device, branch and region lookups preserve rows. Payment measures are counted once per distinct instruction referenced by the selected transactions, displayed at independent payment-event dates. |

The shared [`fraudlens_pct`](../dbt/macros/kpi_metrics.sql) macro owns rate semantics: zero/null denominator returns zero and activity ratios are uncapped. The executive activity display instead labels a zero transaction denominator **Not applicable**; this is coverage presentation, not an alternative calculation. Warehouse tests validate daily counts, severity/case/reversal ratios, ALL/month weighted ratios and snapshot counts/backlog/risk ratios. Flag tests check persisted reversal, severity, high-risk payment, nullable case-opening SLA and cross-border attribution against the existing Gold fact definitions, including a controlled 200% activity ratio and zero denominator.

The [static guard](metric_policy.py) follows imports from the app through its eight consumption modules. It rejects known duplicate-ratio/division/scaling, normalized/averaged/clipped metric patterns and blocked financial/score-field accesses. CI tests exercise both accepted source passthrough/counts and rejected calculations. This is a regression guard, not a general proof about arbitrary Python. Live warehouse reconciliation and source review supply the value evidence; operator validators are not dashboard calculation code.

## Filter and dimensional consistency

- Executive controls select existing ALL/calendar-month Gold periods only. Snapshot context has no date/dimension filter input and is unchanged by period selection.
- Operations controls use inclusive alert-created dates and the six recorded classification/ownership filters. Case counts describe cases linked to selected alerts, not all cases opened during those dates.
- Transaction controls use inclusive transaction dates and ten status/rail/channel/device/branch/source-flag filters. Payment populations are distinct referenced instructions, not all events inside the transaction date window. Missing payment context shows **Not available** for risk/alert cards, with zero linked instructions and the missing-reference count shown separately.
- Operational region follows the owning business unit. Transaction origin follows channel event -> branch -> region. Team/device/customer metadata never substitutes a different geographic role. Unique-key left joins preserve unassigned/unmapped rows; unknown classification labels agree between filters and charts.

The live review checks every currently observed filter value plus both date boundaries: **89 scenarios** in this qualification. Distinct case/payment populations and all breakdown totals preserve their declared grain. Controlled fixtures additionally test repeated cases/instructions, unknown/no-branch references, inconsistent lookup keys, independent event dates, missing context and stale/failed loads. No unsupported global region, currency or batch control is introduced.

The three [dbt exposures](../dbt/models/gold/gold_exposures.yml) now identify the actual local workspaces and their exact published model dependencies. They use low portfolio maturity and explicit synthetic/non-production metadata, replacing placeholder internal URLs and unsupported recovery/merchant dependencies. The policy test fails if exposure dependencies or registry aliases drift from the contract.

## Explicitly blocked publication

These are reviewed publication decisions, not unfinished claims hidden behind closed issues:

| Feature | Disposition |
| --- | --- |
| Monetary loss/recovery, FX or profitability headlines | **Blocked.** Transaction data spans EUR/GBP/USD; daily/snapshot amounts lack a qualified currency/cohort grain. Instruction currency must not be inherited to justify mixed aggregates. Raw bounded inspector samples with their currency remain access diagnostics, not financial KPIs. |
| Confirmed fraud incidence or investigation completion | **Blocked.** Alert activity, CLOSED labels and decision/disposition presence do not establish a confirmed outcome classification. |
| Resolution duration or live-overdue alert SLA | **Blocked.** All 34 linked cases have recorded CLOSED status but no closure timestamps; all 70 case-opening SLA flags are unknown. No missing time or compliant/overdue conclusion is invented. |
| Event-time device/organization attribution | **Blocked.** Current/recorded unique dimensions are not qualified effective-dated histories. |
| Production source freshness/SLA or full current-source execution | **Unqualified.** Legacy physical facts lack some current audit fields. Load/build metadata and these tests do not certify a rebuilt upstream pipeline. |

These features require new governed source contracts and evidence before publication. Closing #98 qualifies the existing supported views and enforces the boundaries; it does not enable the blocked features. The [usability guide](usability-performance.md) records #99, and the [dashboard guide](dashboard-guide.md) provides #100 usage documentation. Parent #92 remains open for review.

## Reproduce a complete local qualification

Use the existing client environment and `fraudlens` container. All warehouse operations below are data-test SELECTs; generated logs/proof files are local audit artifacts, not table writes. Do not modify source data during the qualification window.

```text
python -m analytics.metric_policy
python -m analytics.reconcile --capture-state .ci-artifacts/issue98-before-state.json
docker exec --user datalab --workdir /home/datalab/fraudlens fraudlens /home/datalab/app/bin/dbt test --project-dir dbt --profiles-dir dbt/profiles --profile fraudlens_local_spark --target local --threads 1 --log-path /home/datalab/runtime/fraudlens/analytics/issue98/logs --target-path /home/datalab/runtime/fraudlens/analytics/issue98/final --select test_dashboard_kpi_alignment test_dashboard_flag_alignment test_executive_period_reconciliation test_kpi_rate_guardrails
docker exec --user datalab --workdir /home/datalab/fraudlens fraudlens /usr/bin/python3 scripts/analytics/export_alignment_proof.py --results /home/datalab/runtime/fraudlens/analytics/issue98/final/run_results.json --manifest /home/datalab/runtime/fraudlens/analytics/issue98/final/manifest.json --output /home/datalab/runtime/fraudlens/analytics/issue98/final/proof.json
docker cp fraudlens:/home/datalab/runtime/fraudlens/analytics/issue98/final/proof.json .ci-artifacts/issue98-warehouse-proof.json
python -m analytics.reconcile --before-state .ci-artifacts/issue98-before-state.json --warehouse-proof .ci-artifacts/issue98-warehouse-proof.json --report .ci-artifacts/issue98-reconciliation.json
python -m pytest tests/analytics -q
```

The exporter is stdlib-only for the container's Python 3.10/dbt environment; the Streamlit client uses Python 3.11+. It exports invocation/test status, normalized public source checksums and the two public percentage macro bodies, omitting connection settings, provider payloads and banking rows. The validator rejects missing/failed/stale SQL proof, changed model/macro sources, different invocations, and source data that changed between the before/after observations. The observed window must bracket warehouse execution. This is a stable-data observation, not a distributed database transaction or protection against an operator tampering with local proof files.

Reports record separate count, policy, filter, dimension, warehouse and data-window outcomes. A count-only pass cannot produce a complete qualification without matching SQL proof. Re-run the sequence after data or governed metric sources change. The [sanitized evidence](evidence/issue-98-kpi-alignment.json) records the actual final invocation, test timings, fingerprints, source/grain counts and browser checks. Historical #94-#97 reports retain their original source snapshots; they are not silently rewritten as current evidence. Hosted CI enforces policy/metadata/offline regression separately and does not contact the owner's Hive runtime.
