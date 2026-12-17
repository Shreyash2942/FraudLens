# Local pipeline qualification

This procedure defines acceptance for the existing no-cost Docker/Data-Lab runtime. The [issue #102 checkpoint](phase-10-plan/issue-102-progress.md) records the stopped attempt; full pipeline acceptance is still pending. Snowflake remains the target architecture; the local dbt profile named `fraudlens_local_spark` currently uses the Hive adapter. A hosted CI pass validates source changes separately from this warehouse execution.

Current recovery commands and expected results are in the [manual test handoff](phase-10-plan/issue-102-manual-tests.md). The earlier checkpoint remains a dated record of the failed attempt.

## Execution priority

1. Check the runtime, deterministic batch and available disk space **and inodes**. Confirm Airflow scheduler/metadata health, authenticated MongoDB artifact access and writable HDFS. An open port alone is insufficient. Preserve existing data and make a checkpoint of the project's Bronze, Silver and Gold warehouse locations before a full refresh.
2. Run the master DAG with an explicit batch. Reconcile its actual persisted outputs against that batch's manifest.
3. Verify matching child identities, ordered gates, complete task states and dbt invocations. Review failures and retries before accepting the terminal summary.
4. Publish aggregate evidence and source identity after verification. Keep raw task logs, generated records, configuration and credentials private.

The `local` ingestion mode is `hive_load`. It validates each of the 21 CSV headers and manifest counts before staging to an owned HDFS path, loads typed Parquet Bronze tables and checks the persisted count and batch. CSV headers are skipped; UTC generator timestamps are normalized for Hive. The legacy Spark job scaffolds are not evidence of a real load. The `ci` profile retains its explicit dry-run behavior.

Local ingestion uses one active dataset task to bound resource use. Model builds default to one thread. `validation_threads` separately controls read-only test concurrency and defaults to four; the example below requests four test threads while model builds use one. The stopped attempt ran its Bronze tests with one thread, timed out, and did not reach the remaining SQL gates; their four-thread configuration has not yet been exercised by that attempt. The three layer selections cover all 189 unique tests in 201 SQL test executions. KPI and named governance gates verify their selected tests against those passing results from the same validation run, rather than repeating 422 executions. Hive model pre-hooks and the Hive test SQL dispatcher select the local runner on each worker connection; dbt test SQL, failure calculation and severity are preserved. Hive schema names are normalized to lowercase to match its metastore. Child DAGs receive the once-resolved batch/profile, the parent run ID and the same logical date. Their run IDs are `<parent>__ingestion`, `<parent>__transformation` and `<parent>__validation`.

## Run and inspect

Install the tracked FraudLens DAG files into the runtime's configured DAG folder and confirm a DagBag import has no errors. In this existing sandbox the repository is mounted at `/home/datalab/fraudlens`; the active DAG directory is `/home/datalab/airflow/dags`. Check the actual mount and configuration when using another local setup. This procedure reuses the existing container; clean setup reproducibility is a separate Phase 10 acceptance task.

Trigger `fraudlens_pipeline_orchestration` through Airflow with a unique run ID and this configuration, replacing the batch with one whose generated assets and manifest have been checked:

```json
{
  "profile": "local",
  "batch_id": "<explicit-existing-batch-id>",
  "threads": 1,
  "validation_threads": 4,
  "max_parallel_datasets": 1,
  "full_refresh_layers": "bronze,silver,gold,kpi"
}
```

The full refresh rebuilds project-owned transformation outputs. It is appropriate for this isolated single-batch portfolio qualification. It does not establish production promotion, rollback or incremental multi-batch correctness.

Inspect the master and all three children. An ingestion failure must prevent transformation; a transformation failure must prevent validation. Resolve service or data failures before retrying the affected task. Preserve the failed attempt and distinguish an operator retry from automatic retry behavior. Do not mark a failed task successful to obtain acceptance.

Transformation runs Bronze, Silver, Gold and KPI builds in sequence. Gold selection includes KPI models, so the subsequent KPI invocation rebuilds that subset again. Validation executes the Bronze, Silver and Gold SQL test selections after its parse preflight. KPI and four named governance selectors are resolved with `dbt ls`; each coverage gate requires a nonempty selected set already passed in the three layer invocations. Results must match their manifests, the preflight model/test/project-macro fingerprint and severity policy, and must postdate that preflight. Three Python metadata/policy validators then run against the same run-specific manifest. A SQL gate requires a nonempty set of passing test results from a matching manifest invocation. The validation summary requires all twelve check records; the master requires all three complete, successful, matching child summaries.

Each dbt invocation keeps its own result directory:

```text
dbt/target/orchestration/<logical-date-stamp>/<Airflow-task-id>/
dbt/logs/orchestration/<logical-date-stamp>/<Airflow-task-id>/
```

These ignored local artifacts supplement the orchestration summaries stored in MongoDB. Later invocations cannot overwrite an earlier task's manifest and results. A successful empty selector, a stale summary, a dry run or a top-level success label cannot qualify a full run.

## Reconcile and export

After the pipeline finishes, run these commands inside the existing container from `/home/datalab/fraudlens`, substituting the actual batch and master run ID:

```bash
python scripts/validate_pipeline_layers.py \
  --batch-id '<explicit-existing-batch-id>' \
  --output .ci-artifacts/layer-reconciliation.json

python scripts/export_pipeline_run.py \
  --run-id '<master-run-id>' \
  --output .ci-artifacts/pipeline-execution.json
```

The layer check reads 21 raw Bronze tables, 21 dbt Bronze views, 21 Silver tables and all 20 governed Gold models. It verifies exact manifest counts, unique/non-null keys, audit fields and the intended single batch in dataset layers. Gold checks cover every governed model, including dimensions outside the dashboard allowlist, plus source-to-fact counts for transactions, payment events and alerts. Other derived Gold/KPI business rules are validated by the actual dbt tests; their semantics should not be inferred from row counts alone.

The execution exporter requires all 71 master/child tasks to succeed, matching parent/batch/logical dates, sequential child execution, complete summaries, four model-build invocations, three nonempty SQL test invocations and five verified selector-coverage artifacts. It checks that the union covers every model and test in the runtime manifest and that executed model sources match the checkout. It exports task states, timing, attempt counts and dbt identifiers/statuses, with hashes of the privately retained result files. For audited recovery, it records both the original master start and the resumed attempt; all 42 completed data tasks must remain successful. Local SQL gates allow 120 minutes, bounded by the existing four-hour DAG run limit. It fails instead of exporting accepted evidence when any prerequisite is incomplete.

Also exercise the analytics reader against the rebuilt Gold relations and verify its presentation transforms and aggregate reconciliation. This establishes data-path qualification; a fresh browser walkthrough and from-scratch setup remain distinct checks. Preserve the analytics publication restrictions on financial/FX, confirmed outcomes, duration, live SLA and production freshness claims.

Review any proposed public JSON before tracking it. Include the source base and normalized source hashes, batch manifest identity, execution window, observed failures/recovery and the limits of the qualification. Exclude connection strings, environment files, raw logs and generated business rows. Commit by issue task, push the phase branch and verify the exact PR head's required CI before closing the issue.
