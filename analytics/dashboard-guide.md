# FraudLens dashboard guide

This is the starting point for reviewers and stakeholders using the Phase 9 analytics layer. FraudLens presents **synthetic banking activity**, recorded fraud alerts and operational context from governed dbt Gold models. It supports a local portfolio demonstration; it is not a live bank monitoring service or a production fraud decision system.

## Choose a workspace

| Sidebar workspace | Audience and purpose | Structure |
| --- | --- | --- |
| Executive overview | Review global transaction/alert activity and separate whole-build risk/backlog context. | Reporting period, four activity cards, independent portfolio-context cards, daily count/rate trends and definitions. |
| Fraud operations | Explore recorded alert workload, linked-case coverage, source patterns and owning organization. | Headline coverage cards; Overview, Cases and SLA, Patterns, and Alert context tabs. |
| Transaction and channel analysis | Explore transaction activity by recorded rail, channel, device and branch origin, with separate linked-payment context. | Transaction/flag cards; Overview, Channels, Branches, Payments, and Context tabs. |
| Gold connection | Diagnose access to curated model metadata and small synthetic samples. | Connection check, model visibility, model selection and a five-row sample. This is an inspector, not a fourth business dashboard or a reconciliation result. |

The [executive](executive-dashboard.md), [operations](operations-dashboard.md) and [transaction/channel](transactions-dashboard.md) guides retain implementation and build details. The [business scope](use-cases-dashboard-scope.md) explains the original audiences and reporting questions. These are read-only analysis pages: they do not create alerts, change cases, approve payments or record an investigation outcome.

## Start the existing local portfolio

Use Python 3.11 or newer on the host machine and the existing `fraudlens` Docker runtime with populated Gold relations. Do not replace the container's Python/Airflow environment. An empty warehouse is not seeded automatically by the client, and starting the app does not build missing models.

From the repository root, an existing analytics virtual environment can run:

```text
python -m pip install -r requirements-analytics.txt
python -m streamlit run analytics/app.py
```

Here `python` must be the analytics environment's interpreter. To create a separate environment in the already ignored `.ci-artifacts/` directory on Windows, without activating a PowerShell script:

```powershell
py -m venv .ci-artifacts/analytics-env
.\.ci-artifacts\analytics-env\Scripts\python.exe -m pip install -r requirements-analytics.txt
.\.ci-artifacts\analytics-env\Scripts\python.exe -m streamlit run analytics/app.py
```

Open `http://127.0.0.1:8501` on that machine. The URL is local, not a hosted portfolio link. The checked-in configuration binds to loopback and disables usage telemetry. Stop a foreground launch with Ctrl+C; stop a managed background launch only through its recorded owner process. Installing client packages may download dependencies but provisions no paid service or additional container.

The [connection guide](connection-guide.md) documents the four supported connection settings and transport. Defaults are loopback host `127.0.0.1`, host port `10004`, username `datalab` and a 60-second per-query timeout. Check the existing container's published mapping with `docker port fraudlens 10000/tcp` if the port differs. Set the documented environment variables and restart the client when connection settings change. Do not publish private environment values or raw provider errors.

## A short stakeholder walkthrough

1. Select **Executive overview**, then **Load Gold dashboard**. After success, the button becomes **Refresh Gold data**. Read the selected period and observed coverage before interpreting the activity cards.
2. Choose a calendar month in **Reporting period**. Daily activity and period cards follow that period. **Whole-build portfolio context** stays unchanged; it has a different population and clock. **All observed dates** restores the global observed period.
3. Open **Fraud operations** and **Load operational dashboard**. Review recorded alerts and distinct linked cases. Explore **Cases and SLA** for timestamp/flag coverage, **Patterns** for recorded classifications and **Alert context** for bounded synthetic detail.
4. Open **Transaction and channel analysis** and **Load transaction dashboard**. Use its tabs to distinguish transaction counts, recorded device/branch context and the distinct instructions linked to selected transactions. Payment-event dates are independent of transaction dates.
5. Reset the page's filters and refresh explicitly before presenting newly built source data. Explain unavailable or unknown results directly; do not substitute demo values or interpret missing coverage as zero risk.

Each workspace loads only after its explicit action. Switching pages reuses that session's previously loaded population where available; it does not trigger an automatic source refresh. Native tabs group views of the same selected population and compute their content eagerly. The [usability guide](usability-performance.md) records the measured desktop/mobile behavior and local performance targets.

## Refresh and interpret data state

| State | Meaning and action |
| --- | --- |
| Not loaded | Choose the page's load button. The app has not queried that dashboard automatically. |
| Loaded | The page uses its validated in-session population. Filters and tabs do not fetch newer source data. Load time identifies the observation, not source freshness. |
| No observed rows | The source was readable but supplied no population. This is not a measured zero-fraud or zero-risk result. |
| No matches | The loaded population exists, but the current controls select no rows. Reset the filters or widen the date window. |
| Failed refresh | Previous dashboard results are cleared. Inspect local source/build availability and retry explicitly. Provider details remain suppressed; do not present prior cards as current. |
| Missing KPI or lookup dependency | Use the inspector/connection guide to diagnose the source. A successful ping or larger timeout does not create a missing model or certify valid grain. |

Refresh is a read of existing Gold output, not a generator run, ingestion run or dbt build. If an owner intentionally rebuilds the derived KPI models, use the [executive build instructions](executive-dashboard.md) and [alignment procedure](kpi-alignment.md), then refresh. Those build commands write selected derived tables; they are not part of an ordinary read-only walkthrough. No rebuild, infrastructure change or runtime restart is required to read this documentation.

## Filtering, reset and detail views

| Workspace | Date control | Category controls and effect |
| --- | --- | --- |
| Executive overview | **Reporting period** selects an existing Gold `ALL` or calendar-month row; **All observed dates** restores ALL. | No channel, organization, region, currency or batch slicer applies to these global aggregates. Whole-build context ignores the period selection. |
| Fraud operations | **Alert-created date range**, inclusive. | Severity, Alert status, Queue, Owning business unit, Owning analyst team, Owning business-unit region, Signal type, Recorded risk level, Alert type and Alert source. All tabs select alerts; case views deduplicate their linked cases. |
| Transaction and channel analysis | **Transaction date range**, inclusive. | Transaction status, Payment rail, Channel, Device operating system, Recorded device status, Recorded device risk band, Recorded channel branch, Branch-origin region, Reversal flag and Cross-border flag. All tabs select transactions; payment panels select distinct matching instruction rows. |

On the two detail pages, open **Operational filters** or **Transaction filters** to choose categories. Empty selections include every recorded value. Multiple values within one control mean **either** value; different controls and the date range apply **together**. Available options come from the full loaded page population, so they do not disappear as other controls narrow the selection. Contradictory choices can validly produce **No matches**. Unknown/unmapped categories stay selectable; they do not silently become known values.

**Last 7 days** and **Last 30 days** set an inclusive calendar window ending on that page's latest loaded activity date, not today's date. For example, a latest loaded date of March 1, 2026 gives February 23 through March 1 for Last 7 days, limited by the earliest loaded date. This selects observed rows in that window; it does not fill missing dates or switch to a rolling business-day measure. Choose both endpoints when entering a custom date range; incomplete ranges prompt for completion before charts render.

**Reset filters** restores the page's full loaded date coverage and clears its category selections. It does not query Hive, refresh source data or reset another workspace's loaded population. A successful **Refresh Gold data** reads new source outputs and resets that page's population controls. Loaded data can survive a page return within the session, but widget selections are not a saved report: recheck dates and the active-filter summary after navigation. Reloading/closing the browser session or restarting the client is not a durable bookmark or shared saved view. There is no global cross-page filter.

### How to narrow and inspect

1. In Operations, select an observed **Alert status** such as OPEN, then review **Recorded alerts** and **Linked cases (distinct)**. These are different units; a case may appear on more than one alert. Select a recorded signal/risk category only when it is available in the source, rather than assuming a fixed vocabulary.
2. Open **Cases and SLA** to inspect recorded state and timestamp/flag coverage for that same selected alert population. Unknown SLA values are not compliant values, and case statuses do not establish confirmed fraud outcomes.
3. Open **Alert context**. The preview shows up to the latest 100 selected synthetic alerts, ordered by alert-created date descending and identifier ascending. **Inspect synthetic alert** offers only that preview's IDs and displays recorded case fields. To locate an alert outside those 100 rows, first narrow the date/category population. There is no case mutation or drill-through to a live investigation system.
4. In Transactions, choose a recorded status or source flag and review **Channels**, **Branches** and **Payments**. A REVERSED status selection can differ from a true reversal-flag selection. Payment panels count a referenced instruction once, even when multiple selected transactions reference it. A payment's event date may fall outside the transaction window.
5. Open **Context** for up to the latest 100 selected synthetic transactions, ordered by transaction date descending and identifier ascending. This is a bounded table, without an individual transaction-detail page or customer/account/payment write-back. Reset the population before presenting a different question.

Charts and headline totals always use the complete validated selection, not the first 100 detail rows. Native tabs navigate between views; chart clicks, table-row clicks and table-local sorting/search are not implemented as dashboard-wide cross-filtering or arbitrary drill-through. The executive definitions panel explains its source metrics but does not expose raw customer or account detail. The Gold inspector's separate five-row sample action is a fresh access diagnostic, not a drilldown that inherits dashboard filters.

## Design decisions and boundaries

- **Local Hive for a no-spend portfolio.** Spark/Hive is the existing local surrogate. Snowflake remains an architectural target, without a claim of live Snowflake qualification, paid hosting or test/prod rollout.
- **dbt owns business logic.** Executive percentages are source values from Gold; period rates are not averages of daily percentages. Operations/transaction pages use reviewed counts, distinct populations and source flags, not new fraud rules or BI ratio formulas.
- **Different clocks stay separate.** Transaction date, alert-created date, linked payment-event date and whole-build snapshot are distinct concepts. No matched activity cohort or historical as-of backlog is implied.
- **Read-only application boundary.** Fixed, bounded reads and curated columns prevent arbitrary SQL through the app. Hive's username-only local transport does not establish warehouse-enforced read-only RBAC or production account isolation.
- **Explicit publication limits.** Financial/FX headlines, confirmed fraud outcomes, measured resolution duration, live-overdue SLA, event-time organization/device history and production freshness claims remain unavailable under the [publication contract](metric-contract.json). Raw inspector samples are access diagnostics, not approved financial KPIs.

Read the [published metric reference](metric-reference.md) for each card's source, unit, population and missing-data meaning.

Use the current [KPI alignment](kpi-alignment.md) and [usability evidence](usability-performance.md) to assess what was qualified. Reports retain their original dates and source fingerprints; sample counts and timings in those reports are observations, not today's guaranteed values. No source data or production capability is created by completing the usage documentation.
