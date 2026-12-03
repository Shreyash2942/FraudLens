# Analytics

Phase 9 defines the business-facing consumption layer over governed dbt Gold outputs. Start with the [analytics use cases and dashboard scope](use-cases-dashboard-scope.md).

Use the [Gold model/metric/filter mapping](gold-model-mapping.md) before designing a visual, and the [Phase 9 delivery plan](../documents/phase-9-plan/README.md) for workstream dependencies and acceptance. Known definition, grain and currency gaps are explicit gates for downstream reconciliation.

Issue #94 implements a [local Streamlit/Hive connection](connection-guide.md) at `http://127.0.0.1:8501`, with a reviewed read-only query allowlist, live access to ten selected Gold facts/dimensions and repeated connection evidence. Run the client locally as described in that guide; the URL is not a hosted public service. Issue #95 adds the [executive dashboard](executive-dashboard.md), materializes the previously missing canonical KPIs and adds governed ALL/month summaries.

The portfolio reuses local Docker Spark/Hive and synthetic data, with no paid cloud resources or new containers. Snowflake remains a target architecture; local connectivity is not a Snowflake qualification or warehouse-RBAC claim. The [fraud operations dashboard](operations-dashboard.md) adds recorded status/case/pattern views and validated ownership filters (#96). Transaction/channel analysis #97 and broader reconciliation #98 remain separate work; issue #93 itself is the scope design.
