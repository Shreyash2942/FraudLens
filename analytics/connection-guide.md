# Local Gold BI connection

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

The connection facade caches configuration only. Each read opens and closes its own Hive session, with bounded socket/query timeouts and cancellation on a query deadline. Results are not indefinitely cached; a successful ping alone does not prove data visibility or dashboard correctness. Exception detail is suppressed instead of being copied into public logs.

## Implementation references

- [Streamlit](https://pypi.org/project/streamlit/) is Apache-2.0 licensed; the pinned client requires Python 3.11+.
- [Custom Streamlit connection API](https://docs.streamlit.io/develop/api-reference/connections/st.connection) explains `BaseConnection` integration.
- [Streamlit configuration](https://docs.streamlit.io/develop/api-reference/configuration/config.toml) documents loopback/listener and telemetry settings.
- [PyHive transport implementation](https://github.com/dropbox/PyHive/blob/v0.7.0/pyhive/hive.py) distinguishes SASL NONE from NOSASL.

## Curated models

[`gold-models.json`](gold-models.json) selects four facts and six conformed dimensions for the first connection slice. Keys and permitted sample columns follow [the source mapping](gold-model-mapping.md). Customer/account/card/device/merchant tables and raw session/IP fields are not exposed by this client. Sample requests are bounded to 100 rows (the UI uses five); table/column identifiers come only from the reviewed registry. Metadata, samples and grain counts are fixed SQL templates, never user-supplied SQL.

Both canonical KPI nodes are also registered as optional dependencies so their absence is explicit. Initial live metadata showed 18 Gold objects, including a dbt temporary table which is **not** selected; the two KPI tables were absent. Do not invent the missing metrics in Streamlit or call their dashboards ready. Current physical tables also do not prove an exact current-source build: selected-column compatibility is checked explicitly and source/build reconciliation remains #98.

Connection success, readable rows and the declared-grain check are separate outcomes. Missing required columns, null/duplicate keys, empty data, query errors and optional missing KPIs must be visible. No financial headline or full dashboard is certified by #94.
