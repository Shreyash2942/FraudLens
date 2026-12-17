# Issue #102: manual test handoff

Issue [#102](https://github.com/Shreyash2942/FraudLens/issues/102) remains open until runtime acceptance succeeds. The existing run can continue while you monitor it. This guide starts no additional pipeline and does not require paid resources or a new container.

## Current run and expected results

Open **http://localhost:8082** and select these existing runs in Airflow's Grid view:

| DAG | Run ID |
| --- | --- |
| `fraudlens_pipeline_orchestration` | `issue102_acceptance_20261215T012132Z` |
| `fraudlens_ingestion_workflow` | `issue102_acceptance_20261215T012132Z__ingestion` |
| `fraudlens_transformation_workflow` | `issue102_acceptance_20261215T012132Z__transformation` |
| `fraudlens_validation_workflow` | `issue102_acceptance_20261215T012132Z__validation` |

All four have logical date `2026-12-15T01:21:35+00:00`. The resumed attempt keeps that identity and records a separate recovery window.

At handoff, ingestion's 28 tasks and transformation's 14 tasks succeeded. The recovered Bronze gate passed all 28 tests; Silver validation was running. These are observed checkpoints, not full issue acceptance.

| Test case | Expected result |
| --- | --- |
| T1: Focused regression tests | All tests pass, including rejection of invalid evidence. No warehouse query is required. |
| T2: DAG imports | No import errors. |
| T3: Metadata parse | Successful parse; 62 models and 189 tests in the manifest. No SQL tests execute. |
| T4: Actual layer tests | Bronze: 28 passes; Silver: 49 passes; Gold: 124 passes. Their union covers all 189 unique tests in 201 executions. |
| T5: Remaining selector gates | KPI: 28 covered tests; quality: 149; governance: 3; contract: 123; audit: 19. Coverage must reference passing results from this run. |
| T6: Warehouse reconciliation | `valid: true`, 83 relations checked. Dataset-layer counts match the intended batch; keys, audit fields and batch checks pass. |
| T7: Full-run evidence | All 71 master/child tasks succeed; 62 unique models and 189 unique tests are verified, with five selector-coverage records and recovery metadata. |
| T8: Failure blocking | Empty/missing/stale results, changed SQL/macros/severity, duplicate invocation IDs, wrong child identity and premature promotion must be rejected. T1 exercises these cases without changing warehouse data. |

## T1: quick code checks on Windows

Run in PowerShell from the repository:

```powershell
Set-Location D:\GitHub\FraudLens

.\.ci-artifacts\python-env\Scripts\python.exe -m pytest tests/test_dbt_gate_coverage.py tests/test_dbt_execution.py tests/test_local_ingestion.py tests/test_pipeline_layers.py tests/test_pipeline_evidence.py tests/test_pipeline_run_export.py airflow/tests -q

.\.ci-artifacts\python-env\Scripts\python.exe -m ruff check airflow/dags scripts/export_pipeline_run.py scripts/verify_dbt_gate.py tests/test_dbt_gate_coverage.py tests/test_pipeline_evidence.py tests/test_pipeline_run_export.py
```

Use the existing CI Python environment shown above. Test failures here indicate a code/regression problem; they do not depend on the slow Hive SQL execution.

## T2-T3: imports and metadata only

These commands use the existing container. Separate artifact directories keep manual parse output away from the running Airflow task results.

```powershell
docker exec --user datalab fraudlens airflow dags list-import-errors

docker exec --user datalab -w /home/datalab/fraudlens fraudlens dbt parse --project-dir dbt --profiles-dir dbt/profiles --profile fraudlens_local_spark --target local --threads 4 --target-path /home/datalab/fraudlens/.ci-artifacts/issue102/manual-parse --log-path /home/datalab/fraudlens/.ci-artifacts/issue102/manual-parse-logs
```

The resulting manifest is `.ci-artifacts/issue102/manual-parse/manifest.json`. A successful parse validates metadata, not actual warehouse tests.

## T4-T5: monitor the existing SQL validation

Use the validation DAG's Grid and task Logs tabs. Its three SQL tasks are:

- `validate_bronze_gate.bronze_tag_test`
- `validate_silver_gate.silver_tag_test`
- `validate_gold_gate.gold_tag_test`

The task logs should show `Concurrency: 4 threads`. Local Hive can still execute queries slowly. New local SQL gate attempts allow 120 minutes, within the existing four-hour DAG run limit. A task already running retains the timeout loaded when it started.

To query state from PowerShell:

```powershell
docker exec --user datalab fraudlens airflow dags state fraudlens_validation_workflow 2026-12-15T01:21:35+00:00
docker exec --user datalab fraudlens airflow dags state fraudlens_pipeline_orchestration 2026-12-15T01:21:35+00:00
```

After all three SQL gates pass, Airflow verifies KPI and named governance selectors against those results, then runs the three Python metadata/policy validators. Reused evidence must match the preflight definitions and severity policy, have matching result/manifest invocation IDs, and postdate the current validation preflight.

To recheck the five coverage predicates after the SQL gates finish:

```powershell
$checks = @('kpi_tag_test', 'quality_critical_gate_test', 'governance_critical_gate_test', 'contract_critical_gate_test', 'audit_traceability_gate_test')
foreach ($check in $checks) {
    docker exec --user datalab -w /home/datalab/fraudlens fraudlens /usr/bin/python3 scripts/verify_dbt_gate.py --check $check --run-stamp 20261215T012135
    if ($LASTEXITCODE -ne 0) { throw "Coverage check failed: $check" }
}
```

Each command must return `valid: true` and the expected selected count from T5. Running it before the required layer results exist is expected to fail.

## T6-T7: export results after completion

Run reconciliation after validation finishes. The shell redirect keeps progress/diagnostics in a private log and avoids PowerShell interpreting native stderr progress as a command failure.

```powershell
docker exec --user datalab -w /home/datalab/fraudlens fraudlens bash -c '/usr/bin/python3 scripts/validate_pipeline_layers.py --batch-id fraudlens_synthetic_mixed_small_fast_20260502T015543Z_seed42 --output .ci-artifacts/issue102/manual-layers.json > .ci-artifacts/issue102/manual-layers.log 2>&1'
$LASTEXITCODE

docker exec --user datalab -w /home/datalab/fraudlens fraudlens /usr/bin/python3 scripts/export_pipeline_run.py --run-id issue102_acceptance_20261215T012132Z --output .ci-artifacts/issue102/manual-execution.json
$LASTEXITCODE
```

Both exit codes must be `0`. The layer JSON must have `valid: true`; the execution exporter prints `valid: true`, `models: 62`, `tests: 189`. Its JSON must also record `sql_test_executions: 201`, five verified selector gates and the recovery record.

The exporter deliberately exits unsuccessfully if any run/task is unfinished or failed. It invalidates an old output before checking, so an earlier report cannot be mistaken for a new pass.

## If anything fails

Record the test case or Airflow task name, run ID, exit code, the relevant error excerpt and the command you ran. For Airflow, include the attempt number and whether the error was a timeout or an actual SQL/test failure. Keep credentials, raw generated records and connection strings out of shared excerpts.

Leave the failed attempt available for review. A failed task should be investigated before retrying its affected path. The [saved checkpoint](issue-102-progress.md) and [qualification procedure](../pipeline-validation.md) provide the execution history and configuration. Do not close #102 from passing unit tests or layer counts alone; T7 and required GitHub CI still need to pass.
