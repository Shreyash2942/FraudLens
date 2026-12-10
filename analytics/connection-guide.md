# Local Gold BI connection

For current setup, workspace navigation, filters, detail limits and refresh instructions, start with the [dashboard guide](dashboard-guide.md) and [published metric reference](metric-reference.md). This page retains its dated implementation/evidence context; earlier pending #98-#100 references describe that delivery stage. Current documentation is delivered in draft PR #130; parent #92 remains under owner review.

Issue [#94](https://github.com/Shreyash2942/FraudLens/issues/94), Phase 9. The client is local Streamlit with a custom Hive connection and fixed read operations. It connects directly to the existing `fraudlens` Docker HiveServer2; no Snowflake account, paid connector, new container or cloud service is provisioned.

## Setup and transport

Use Python 3.11+ on the owner machine (the existing Data-Lab runtime uses Python 3.10; do not replace its Airflow environment). From the repository root, create a virtual environment and install `requirements-analytics.txt`, then:

```text
python -m streamlit run analytics/app.py
```

The project config binds the app only to `127.0.0.1:8501`, enables CORS/XSRF protection, disables usage telemetry and suppresses raw provider error details. Open `http://127.0.0.1:8501` locally. Do not override the listener to a public interface. Stop with Ctrl+C in a foreground launch; a managed local background launch must retain its own PID/logs and stop only that process.

| Setting | Default | Meaning |
| --- | --- | --- |
| `FRAUDLENS_BI_HOST` | `127.0.0.1` | Only loopback hosts accepted. |
| `FRAUDLENS_BI_PORT` | `10004` | Host-side published Hive port for the current container. Inspect `docker port fraudlens 10000/tcp`; do not confuse it with container-internal port 10000. |
| `FRAUDLENS_BI_USER` | `datalab` | Existing local Hive username, not a new authenticated service account. |
| `FRAUDLENS_BI_TIMEOUT_SECONDS` | `60` | Bounded client/server read timeout, maximum 120 seconds. Cold local Hive queries can be slow. |

Schema is fixed to `gold`. The live runtime uses Hive `auth=NONE`, which is SASL PLAIN username-only transport; `NOSASL` is a different transport and failed against this service. This sandbox does not provide production authentication/RBAC. Read-only here means the application only generates reviewed `SELECT`/metadata operations and exposes no arbitrary SQL, write operation or connection URL. It is not a claim of server-enforced SELECT-only credentials or of security isolation from other direct Hive clients.

The connection facade caches configuration only. Each read opens and closes its own Hive session, with bounded socket/query timeouts and cancellation on a query deadline. Dashboard results remain in page-local session state until explicit refresh or session loss; the facade adds no cross-user result cache. A successful ping alone does not prove data visibility or dashboard correctness. Exception detail is suppressed instead of being copied into public logs.

## Implementation references

- [Streamlit](https://pypi.org/project/streamlit/) is Apache-2.0 licensed; the pinned client requires Python 3.11+.
- [Custom Streamlit connection API](https://docs.streamlit.io/develop/api-reference/connections/st.connection) explains `BaseConnection` integration.
- [Streamlit configuration](https://docs.streamlit.io/develop/api-reference/configuration/config.toml) documents loopback/listener and telemetry settings.
- [PyHive transport implementation](https://github.com/dropbox/PyHive/blob/v0.7.0/pyhive/hive.py) distinguishes SASL NONE from NOSASL.

## Curated models

[`gold-models.json`](gold-models.json) now registers 14 curated models: the original ten required connection models (four facts and six dimensions), three KPI dependencies and the device dimension. The latter four are optional for inspector visibility, but each dashboard requires all its own dependencies. Keys and permitted sample columns follow [the source mapping](gold-model-mapping.md). Selected device-profile fields are exposed for the transaction page and inspector; raw customer/account/card/merchant tables and session/IP fields remain excluded. Sample requests are bounded to 100 rows (the UI uses five); table/column identifiers come only from the reviewed registry. Metadata, samples and grain counts are fixed SQL templates, never user-supplied SQL.

Both canonical KPI nodes and the executive period model are registered as optional connection dependencies so their absence is explicit. They are required to render the executive dashboard. Initial live metadata showed 18 Gold objects, including a dbt temporary table which is **not** selected; the two KPI tables were absent. Do not invent the missing metrics in Streamlit or call their dashboards ready. Current physical tables also do not prove an exact current-source build: selected-column compatibility is checked explicitly and source/build reconciliation remains #98.

Connection success, readable rows and the declared-grain check are separate outcomes. Missing required columns, null/duplicate keys, empty data, query errors and optional missing KPIs must be visible. No financial headline or full dashboard is certified by #94.

## Validate visibility and access

```text
python -m analytics.validate_connection --report .ci-artifacts/issue94-access.json
```

This queries live metadata, a two-row bounded sample and row/distinct/null-key counts for each selected present model. It fails on missing required models/columns, unexpected key types, empty required data, read errors or invalid grain. The two absent optional KPI dependencies are recorded explicitly. `--skip-grain` performs only metadata/sample access checks and does not establish unique keys. Reports contain column types, counts/timings and source-file fingerprints, not sample row values or private provider messages.

The [November 30 live access evidence](evidence/issue-94-schema-access.json) records ten required models with all selected columns, nonempty data and unique/non-null keys: 1,400 transaction rows, 70 alert rows, 1,400 payment-event rows, 91 daily rows; date/channel/business-unit/team/branch/region dimension counts 91/1,400/6/8/16/4. The two KPI tables were not built. Row grain checks took roughly 20–25 seconds each on local Hive; bounded samples were sub-second in the initial probe. An earlier diagnostic with a 25-second server budget timed out on a cold count; the configured 60-second audit completed. This is observed local performance, not a benchmark/SLA or full KPI reconciliation.

`checkout_commit` is the checked-out Git revision at test time; `tracked_changes_present=true` means staged task implementation was also tested. The `source_file_sha256` values identify the actual code/configuration used. Do not interpret the checkout SHA alone as an immutable tested-tree claim. Downstream #98 still owns metric semantics, cross-model coverage, currencies, fan-out/filter reconciliation and freshness.

## Repeated checks and recovery

```text
python -m analytics.validate_connection --stage stability --attempts 3 --report .ci-artifacts/issue94-stability.json
```

Each attempt reads live metadata and bounded samples for all ten required models, without repeating the expensive full grain scan. Every operation gets a new session. A failed attempt or changing selected-column type fingerprint fails the overall check; optional missing KPI dependencies remain explicit. This is a short local stability sample, not a long-term availability guarantee or bulk-query performance qualification.

[Connection/stability evidence](evidence/issue-94-connection-stability.json) records three passing attempts, the initial schema/key audit, a closed-loopback-port failure followed by a successful fresh connection and sample, and application rejection of a write-operation request before any network access. The actual Hive service was not stopped. Offline tests exercise deadline cancellation, cleanup, malformed model/column/target rejection, missing/incompatible data, intermittent failures and rendered UI states. A live Streamlit AppTest separately exercised real Hive connection and five-row display; HTTP health was `ok` and the listener was verified at loopback only. No screenshot or browser-based visual review is claimed.

Full local regression passed 155 tests/1,471 subtests with two Linux-only skips. These include 34 analytics tests; unit UI/data-provider fixtures are distinct from the separately recorded live access/AppTest checks. The source audit's query/access functions are unchanged in the final follow-up; added stability/CLI behavior and failed-handshake cleanup have their own tests. Evidence distinguishes these source snapshots and uses LF-normalized hashes matching Git blobs.

If connection variables change, restart the local client to refresh the cached configuration. On schema/read failure inspect the report state and local Hive/build configuration; do not dump provider exceptions or private environment values. Cold full counts can exceed a short budget; use the documented bounded timeout, record the failure and retry explicitly. Missing KPI relations require a reviewed Gold build, not a fake metric or a larger query timeout.

The four #94 task commits cover connection (`6e7f08c`), curated models (`6d848ce`), schema/data/grain evidence (`7e7a06a`) and stability/recovery/evidence in the containing fourth commit. Required PR CI covers the implementation; its tests do not contact the owner's local Hive. Source/BI access is now established for the selected subset; dashboard completion, canonical KPI availability/parity, source currency/coverage and actual pipeline freshness remain downstream gates.

## Executive dashboard follow-up (#95)

The historical #94 evidence above remains unchanged. Issue #95 subsequently materialized both canonical KPI tables and the new ALL/month period model, then added the [executive dashboard](executive-dashboard.md). Choose **Gold connection** in the workspace navigation to use this inspector. Current availability is checked live; the earlier missing-KPI finding is not a claim about the later build. Selected derived KPI tables were written by #95, while #94 performed only reads.

## Transaction/channel follow-up (#97)

The [transaction dashboard](transactions-dashboard.md) adds fixed bounded reads for transaction/payment facts and channel/device/branch/region lookups. The device dimension is an optional inspector dependency and required by that page; the original ten required connection models are unchanged. No raw account/customer/card/session/IP fields or arbitrary SQL are exposed. Current Gold availability and the page-specific evidence remain separate from historical #94 connection findings.

## Published metric qualification (#98)

See the [KPI alignment contract and evidence](kpi-alignment.md) for the current published-slice qualification and explicit blocked-feature decisions. Earlier #98 gate references in this document describe the pre-qualification scope. Financial/outcome/duration/event-time/freshness features remain unavailable until new governed contracts and evidence exist; their absence is not a completed production capability. The [usability guide](usability-performance.md) and [dashboard guide](dashboard-guide.md) provide the subsequent review and documentation.
