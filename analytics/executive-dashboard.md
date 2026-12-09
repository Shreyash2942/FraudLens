# Executive overview

For current setup, workspace navigation, filters, detail limits and refresh instructions, start with the [dashboard guide](dashboard-guide.md) and [published metric reference](metric-reference.md). This page retains its dated implementation/evidence context; earlier pending #98-#100 references describe that delivery stage. Current documentation is delivered in draft PR #130; parent #92 remains under owner review.

Issue [#95](https://github.com/Shreyash2942/FraudLens/issues/95) delivers the first working dashboard. Start the local Streamlit client using the [connection guide](connection-guide.md), open `http://127.0.0.1:8501`, select **Executive overview**, then **Load Gold dashboard**. Refresh is manual. Period selection reuses the loaded, validated results without another warehouse query. The Gold connection workspace retains the metadata/sample inspector.

## Read the dashboard

- Four headline cards show fraud-alert activity rate, transaction count, fraud-alert count and HIGH/CRITICAL alert count for all observed dates or one calendar month.
- Separate daily transaction and alert charts retain their different activity clocks and scales. A daily activity-rate chart uses Gold percentages. Missing dates remain gaps; zero-denominator rates are not applicable. No prior-period delta or confirmed-fraud classification is invented.
- Whole-build high-risk payment-event and open-alert cards remain separate from the period selection. The build timestamp is not historical as-of backlog or source freshness. No retained snapshot trend is implied.
- Coverage, latest activity date, load time and build identities remain visible. The definitions panel explains the denominator, date/filter boundaries and unavailable financial headlines. Desktop cards stack on narrow screens; labels accompany chart colors.

**Fraud-alert activity rate = alert count / transaction count × 100.** This is the existing canonical Gold activity proxy, not confirmed fraud incidence or a matched transaction/alert cohort. It can exceed 100%. Counts use transaction date and alert-created date independently. The warehouse macro returns zero for a zero denominator; the dashboard displays **Not applicable** and a gap in the rate line instead. Daily count zero remains a measured source value, while missing/failed results never become fabricated zero metrics.

The global daily grain supports date periods only. Team/channel/region/currency filters do not apply. No all-currency loss/recovery cards, implied FX, investigation-completion rates or authenticated warehouse-RBAC claims are made. Broader classification, currency, source freshness, joins and dashboard reconciliation remain [#98](https://github.com/Shreyash2942/FraudLens/issues/98); usability/performance across pages remains #99. Snowflake is a future target; this portfolio reuses the existing Docker Hive runtime without paid resources or additional containers.

## Gold sources and local build

The fixed application query allowlist reads:

| Source | Grain and use |
| --- | --- |
| `gold.gold_kpi_daily_fraud_operations` | One observed date; daily counts and canonical rates. |
| `gold.gold_kpi_executive_periods` | `ALL` or `YYYY-MM`; disjoint daily counts rolled up in dbt, then ratios through the shared `fraudlens_pct` macro. Never sum overlapping ALL/month rows or average daily rates. |
| `gold.gold_kpi_portfolio_risk_snapshot` | One current build; independent of period selection. |

Issue #94 found the two original KPI tables absent. #95 materialized these and the new period model without rebuilding existing facts/dimensions. Existing facts lack some current-source audit columns. The KPI build projects available ingestion metadata and generates its own audit timestamps/invocation; it does not invent upstream build provenance. `FRAUDLENS_SOURCE_SYSTEM` retains the project's synthetic-generator default. Aggregated audit metadata is not a valid batch/cohort filter. The snapshot uses unioned aggregate components rather than disabling Hive's Cartesian-product protection.

From the repository root, the existing `fraudlens` container can build the three KPI models using its local profile and owned runtime artifact directories:

```text
docker exec --user datalab --workdir /home/datalab/fraudlens fraudlens /home/datalab/app/bin/dbt run --project-dir dbt --profiles-dir dbt/profiles --profile fraudlens_local_spark --target local --threads 1 --log-path /home/datalab/runtime/fraudlens/analytics/issue95/logs --target-path /home/datalab/runtime/fraudlens/analytics/issue95/target --select kpi_daily_fraud_operations kpi_portfolio_risk_snapshot kpi_executive_periods
```

This explicitly writes only selected derived Gold tables and local logs/artifacts. It assumes the existing source facts are available; it does not provision infrastructure, activate an environment, deploy publicly or rebuild the full pipeline. A repeated build must be followed by validation and a dashboard refresh.

```text
docker exec --user datalab --workdir /home/datalab/fraudlens fraudlens /home/datalab/app/bin/dbt test --project-dir dbt --profiles-dir dbt/profiles --profile fraudlens_local_spark --target local --threads 1 --log-path /home/datalab/runtime/fraudlens/analytics/issue95/logs --target-path /home/datalab/runtime/fraudlens/analytics/issue95/qualification --select test_kpi_controlled_scenarios test_executive_period_reconciliation
python -m pytest tests/analytics -q
```

The source test reconciles independent daily fact counts, missing/extra dates and activity rates, plus snapshot event/alert counts. The period test reconciles ALL/month coverage, counts and three weighted ratios against daily Gold. These live tests are distinct from warehouse-free GitHub CI. No full current-source upstream rebuild or all-dashboard qualification is implied.

## Data and failure controls

The client reads at most 3,660 daily rows, 121 period rows and one snapshot, with an extra sentinel row to detect truncation/invalid grain. Reads use fresh bounded sessions with sanitized failures. The bundle checks daily uniqueness, complete period membership, count parity, numeric values and daily/period invocation alignment before rendering. A failed refresh removes the previous dashboard instead of retaining stale cards. Empty data has an explicit no-observations state. Cold Hive reads can take a minute across the three sequential operations; no performance SLA is claimed.

The [delivery evidence](evidence/issue-95-executive-dashboard.json) records the exact tested source fingerprints, actual local Gold coverage, live dbt results and browser checks. Historic #94 evidence intentionally retains its earlier missing-KPI findings. The fourth task commit contains layout, failure/coverage regression checks, documentation and the scoped graph refresh. No credentials or detailed banking records are exported.

Presentation uses the official [Streamlit metric](https://docs.streamlit.io/develop/api-reference/data/st.metric) and [line-chart APIs](https://docs.streamlit.io/develop/api-reference/charts/st.line_chart). Local visual qualification uses [Playwright screenshots](https://playwright.dev/python/docs/screenshots); Playwright is an operator-only tool, not a runtime or CI dependency.

## Published metric qualification (#98)

See the [KPI alignment contract and evidence](kpi-alignment.md) for the current published-slice qualification and explicit blocked-feature decisions. Earlier #98 gate references in this document describe the pre-qualification scope. Financial/outcome/duration/event-time/freshness features remain unavailable until new governed contracts and evidence exist; their absence is not a completed production capability. The [usability guide](usability-performance.md) and [dashboard guide](dashboard-guide.md) provide the subsequent review and documentation.

## Current usability review (#99)

The [usability and performance guide](usability-performance.md) supersedes earlier pending #99 references for the supported local slice. Named tabs, clearer headline coverage, page-local population controls and measured browser/load behavior are qualified there. Existing monetary/outcome/freshness publication limits remain; the [dashboard guide](dashboard-guide.md) provides the completed #100 usage documentation.
