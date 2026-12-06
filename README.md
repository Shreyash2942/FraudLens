# FraudLens

FraudLens is a standards-first banking fraud analytics project built around a realistic operating model for payments, accounts, fraud risk, and case management.

Phase 0 established the repository foundation. Phase 1 adds the platform integration contract that connects FraudLens to an external Docker runtime instead of duplicating the stack inside this repo.

## Platform Position

- FraudLens treats `Shreyash2942/Data-Lab` as the canonical runtime source for local platform services in Phase 1.
- This repository does not vendor Docker Compose files or service images for the platform in this phase.
- The repo documents how FraudLens depends on Airflow, PostgreSQL, MinIO, Prometheus, Grafana, and Marquez/OpenLineage as platform capabilities.
- Those capabilities may run inside one local all-in-one container for development and portfolio use.
- Local configuration is represented with safe example files only.

The external runtime source:

- `https://github.com/Shreyash2942/Data-Lab.git`

## Warehouse Strategy

- Snowflake remains the intended analytical and portfolio target platform.
- Spark and Hive in Data-Lab are used as local, cost-saving stand-ins for development, prototyping, and selected test flows.
- Only the necessary subset of work needs to run against real Snowflake for credibility and final validation.
- The local sandbox is a practical developer environment, not a claim of production deployment topology.

## Design Principles

- ISO 20022-inspired semantic structure for payments, accounts, and transactions
- BIAN-inspired domain grouping and business naming
- Purpose-built fraud operations resources for alerts, cases, investigations, and decisions
- Strong traceability, ownership, and control design aligned to SOX-style expectations

## Repository Layout

- `.github/` GitHub templates, workflow conventions, and code ownership
- `documents/` charter, roadmap, architecture, governance, and project management docs
- `specs/` versioned structured contracts and relationship definitions
- `standards/` naming, modeling, controls, and auditability standards
- `airflow/`, `dbt/`, `warehouse/`, `monitoring/`, `analytics/`, `data/`, `platform/` integration and future implementation roots

## Architecture Diagram

![FraudLens Project Architecture](documents/assets/fraudlens-project-architecture-diagram.png)

## Getting Started

Start with these documents:

1. `documents/project-charter.md`
2. `documents/implementation-roadmap.md`
3. `documents/architecture-overview.md`
4. `documents/platform-foundation-guide.md`
5. `documents/platform-validation-runbook.md`
6. `specs/README.md`
7. `standards/README.md`
8. `documents/phase-7-observability-lineage.md`

## Current Status

Phase 0 is implemented as a repo baseline. Phase 1 is implemented as an external-runtime integration layer with documentation, service contracts, and local configuration examples. Phase 2 adds a deterministic synthetic dataset generator with mixed and blueprint-curated batch modes, seeded Faker-backed realism, 21 governed CSV datasets, batch-style landing/control/quality outputs, validation reporting, organization-aware dashboard controls, and optional MinIO upload for local data-foundation work.

Phases 3–6 add warehouse loading, dbt transformations, quality/governance, and Airflow orchestration. Phase 7 delivers monitoring, dashboards, structured logs, and OpenLineage/Marquez integration. See [the Phase 7 handoff](documents/phase-7-observability-lineage.md) for validation evidence and local-runtime boundaries. Phase 8 covers CI/CD.

Phase 9, **Analytics & Dashboard**, starts with [business use cases and dashboard scope](analytics/use-cases-dashboard-scope.md) and the [delivery plan](documents/phase-9-plan/README.md). It uses existing local Docker Spark/Hive Gold for the no-spend portfolio; the [local BI connection](analytics/connection-guide.md) and [executive dashboard](analytics/executive-dashboard.md) now read live Gold outputs. The [fraud operations dashboard](analytics/operations-dashboard.md) adds alert/status/pattern views and operational filters. The [transaction/channel dashboard](analytics/transactions-dashboard.md) adds device/branch activity and distinct linked-payment context. The [KPI alignment qualification](analytics/kpi-alignment.md) reconciles published views to Gold and enforces their publication limits. The [usability and local performance review](analytics/usability-performance.md) adds focused navigation, population shortcuts and measured responsiveness. Final usage/handoff documentation remains #100.
