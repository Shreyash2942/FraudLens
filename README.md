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

Phase 9, **Analytics & Dashboard**, provides three local synthetic portfolio workspaces over existing Docker Spark/Hive Gold: Executive overview, Fraud operations, and Transaction/channel analysis. Start with the [dashboard guide](analytics/dashboard-guide.md) for setup, purpose, filters, bounded detail navigation and refresh behavior, then the [published metric reference](analytics/metric-reference.md) for source definitions. The [analytics index](analytics/README.md) links implementation guides, dated evidence and publication limits. The [delivery plan](documents/phase-9-plan/README.md) records the workstreams; [PR #130](https://github.com/Shreyash2942/FraudLens/pull/130) merged the Phase 9 changes into main. No paid resources, public hosting, live Snowflake qualification or production freshness is implied.

Phase 10, **Finalization & Professionalization**, has started on `101-phase-10-finalization-professionalization`. The [prioritized delivery plan](documents/phase-10-plan/README.md) begins with actual end-to-end pipeline validation (#102), then final documentation, diagrams, operational guidance, repository organization, reproducibility, the portfolio demo and final review. Kickoff does not establish new execution or reproducibility evidence; all Phase 10 workstreams remain open.
