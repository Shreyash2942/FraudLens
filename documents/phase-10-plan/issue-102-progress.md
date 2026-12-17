# Issue #102 execution checkpoint

Checkpoint date: December 14, 2026 (America/New_York). Execution timestamps below use UTC on December 15. Issue: [#102](https://github.com/Shreyash2942/FraudLens/issues/102), under Phase 10 [#101](https://github.com/Shreyash2942/FraudLens/issues/101).

**Status: paused, incomplete.** The master and validation DAGs failed. This checkpoint preserves completed implementation and narrower passing checks; it does not certify a successful end-to-end run or close the issue. No pipeline restart is part of saving these commits.

## Completed work

- Replaced local scaffold-only ingestion with verified Hive loads, including CSV header/count checks, UTC timestamp normalization and persisted batch/count verification.
- Added shared parent/child run identity, ordered completion gates, per-task dbt result directories and strict checks against empty, missing or mismatched evidence.
- Corrected named dbt selector usage, Hive schema casing and local worker execution settings. Parent wait limits now follow the DAG run limit; retries can reconnect to an exact existing child without clearing its work.
- Implemented read-only layer reconciliation and a separate full-run evidence exporter. The exporter must reject unfinished or failed execution.

The observed run is `issue102_acceptance_20261215T012132Z`, with logical date `2026-12-15T01:21:35+00:00` and batch `fraudlens_synthetic_mixed_small_fast_20260502T015543Z_seed42`.

| Surface | Observed result |
| --- | --- |
| Ingestion child | All 28 tasks succeeded; 21 datasets, 6,000 source rows loaded. |
| Transformation child | All 14 tasks succeeded; 62 unique models rebuilt. The four build invocations include a second build of the three KPI models. |
| Layer reconciliation | 83 relations passed: 21 raw Bronze tables, 21 dbt Bronze views, 21 Silver tables and 20 Gold models. |
| Analytics data path | Gold reader and presentation transforms reconciled 1,400 transactions, 1,400 payments, 70 alerts and 34 cases. |
| Validation child | Failed: the serial Bronze gate logged 26 passing tests out of 28 before `AirflowTaskTimeout`. Later gates were not completed. |
| Master run | Failed; no accepted terminal pipeline summary was produced. |

The reviewed public evidence contains aggregate counts and source hashes, without generated business records or connection settings:

- [Layer reconciliation](../evidence/phase-10/issue-102-layer-reconciliation.json): the native collector exited successfully; its read window was `02:13:25`–`02:16:25` UTC. Counts, keys, audit fields and batch identity passed within that scope.
- [Analytics data path](../evidence/phase-10/issue-102-analytics-path.json): reads at `02:07:19`–`02:07:22` UTC passed the existing presentation transforms and count reconciliation. This is not a fresh browser qualification.

Both reports explicitly retain `pipeline_acceptance: not_qualified`. Layer counts and analytics consumption do not replace the outstanding dbt quality suite.

## Reviewed failures and control changes

The initial runtime exhausted filesystem inodes despite available disk space. Only inactive Hadoop extraction scratch directories were removed; warehouse checkpoints and existing project data were preserved. The affected scheduler and MongoDB processes were recovered. A preliminary failed trial was retired without marking its failed tasks successful.

The acceptance attempt also exposed the parent's short infrastructure wait timeout while its transformation child continued running. The corrected parent retry reconnected to that existing child and proceeded to validation after transformation completed. It did not restart completed data tasks.

A first read-only reconciliation attempt encountered a Hive MapReduce execution error. The same validation SQL subsequently passed all 83 relations, including a native process exit-code check. The first error's underlying cause was not established.

Changes were applied during the development run before affected tasks ran or retried. The attempt began with one dbt thread. A live parent configuration update did not persist, and the actual Bronze test invocation remained serial. A dedicated `validation_threads` parameter now defaults to four and rendered commands were checked, but the stopped attempt did not reach those later invocations. Do not describe the attempt as an uninterrupted run of one immutable source snapshot or as four-thread runtime validation.

The code preserves dbt test SQL, failure calculation and configured severity; the workflow's additional acceptance check requires passing results. Raw Airflow/dbt logs, server diagnostics, local manifests and generated data remain outside tracked evidence.

## Remaining work, in priority order

1. Review validation time limits and actual worker configuration, then retry or rerun through an explicit recovery procedure. Preserve failed attempts and verify that parent retries retain matching child configuration.
2. Complete the intended validation selections. Offline selection resolved 189 unique tests across eight overlapping groups, totaling 623 selected executions; those counts describe planned coverage, not completed passing tests.
3. Obtain a successful master run with all 71 master/child tasks and matching summaries. Run the [execution exporter](../../scripts/export_pipeline_run.py) against that actual result and inspect retained manifests/results.
4. Complete the final log/evidence review, update the operating guidance and graph, push the phase branch, verify required CI on its exact head and close #102 only after acceptance succeeds.

Use the [local qualification procedure](../pipeline-validation.md) when resuming. The existing local Docker/Hive runtime remains the no-spend scope. Paid services, new containers and production/test activation are outside this checkpoint. Clean setup reproducibility remains a separate #107 task; Phase 10 is not complete.
