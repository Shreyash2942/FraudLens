"""Export sanitized task and dbt execution proof from the existing local Airflow runtime."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "airflow/dags"))

from _fraudlens_pipeline_evidence import require_complete_pipeline
from scripts.validate_dbt_execution import require_successful_tests
from scripts.verify_dbt_gate import SELECTORS, TASK_IDS, LAYER_TASKS, verify_required_tests

TASK_COUNTS = {"pipeline_orchestration": 9, "ingestion_workflow": 28,
               "transformation_workflow": 14, "validation_workflow": 20}


def require_ordered_flow(runs, run_id, batch_id):
    if set(runs) != {"pipeline", "ingestion", "transformation", "validation"}:
        raise ValueError("Missing pipeline or child run")
    logical_date = runs["pipeline"]["logical_date"]
    for stage, run in runs.items():
        expected_run = run_id if stage == "pipeline" else run_id + "__" + stage
        if (run["run_id"] != expected_run or run["logical_date"] != logical_date
                or run["state"] != "success" or run["batch_id"] != batch_id
                or run["profile"] != "local" or not run["started_at_utc"] or not run["ended_at_utc"]):
            raise ValueError("Mismatched or unsuccessful run")
        if not run["tasks"] or any(t["state"] != "success" for t in run["tasks"]):
            raise ValueError("A run contains unfinished, failed, or skipped tasks")
    for before, after in (("ingestion", "transformation"), ("transformation", "validation")):
        if runs[before]["ended_at_utc"] > runs[after]["started_at_utc"]:
            raise ValueError("A downstream child started before the upstream child finished")
    initial_start = runs["pipeline"].get("initial_started_at_utc", runs["pipeline"]["started_at_utc"])
    if (initial_start > runs["pipeline"]["started_at_utc"]
            or initial_start > runs["ingestion"]["started_at_utc"]
            or runs["validation"]["ended_at_utc"] > runs["pipeline"]["ended_at_utc"]):
        raise ValueError("Child execution falls outside the master run")


def dbt_evidence(stamp):
    root = ROOT / "dbt/target/orchestration" / stamp
    records, model_ids, test_ids = [], set(), set()
    expected_models, expected_tests = set(), set()
    for result_path in sorted(root.glob("*/run_results.json")):
        results = json.loads(result_path.read_text(encoding="utf-8"))
        manifest_path = result_path.with_name("manifest.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        invocation = results["metadata"]["invocation_id"]
        if invocation != manifest["metadata"]["invocation_id"] or not results["results"]:
            raise ValueError("Empty dbt execution or mismatched manifest")
        action = "test" if result_path.parent.name.startswith("validate_") else "run"
        if action == "test":
            require_successful_tests(results, manifest)
        for node in manifest["nodes"].values():
            if node["resource_type"] == "test":
                expected_tests.add(node["unique_id"])
            if node["resource_type"] == "model":
                expected_models.add(node["unique_id"])
                source = ROOT / "dbt" / node["original_file_path"]
                if node["raw_code"].replace("\r\n", "\n").strip() != source.read_text(encoding="utf-8").strip():
                    raise ValueError("Executed model source differs from the checkout")
        for result in results["results"]:
            node = manifest["nodes"][result["unique_id"]]
            if (action == "run" and (result["status"] != "success" or node["resource_type"] != "model")):
                raise ValueError("Unsuccessful model execution")
            (test_ids if action == "test" else model_ids).add(result["unique_id"])
        records.append({"task_id": result_path.parent.name, "action": action, "invocation_id": invocation,
                        "threads": results.get("args", {}).get("threads"),
                        "generated_at_utc": results["metadata"]["generated_at"],
                        "result_count": len(results["results"]),
                        "outcomes": dict(Counter(r["status"] for r in results["results"])),
                        "elapsed_seconds": results["elapsed_time"],
                        "executed_node_ids_sha256": hashlib.sha256("\n".join(sorted(r["unique_id"] for r in results["results"])).encode()).hexdigest(),
                        "run_results_sha256": hashlib.sha256(result_path.read_bytes()).hexdigest(),
                        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
                        "model_sources_match_checkout": True})
    if (len(records) != 7 or model_ids != expected_models or test_ids != expected_tests
            or {r["task_id"] for r in records if r["action"] == "test"} != set(LAYER_TASKS)):
        raise ValueError("dbt proof does not cover all model builds and every unique test")
    preflight = json.loads((root / "validate_preflight.preflight_parse/manifest.json").read_text(encoding="utf-8"))
    pairs = [(json.loads((root / task / "run_results.json").read_text(encoding="utf-8")),
              json.loads((root / task / "manifest.json").read_text(encoding="utf-8"))) for task in LAYER_TASKS]
    coverage = []
    for check, selector in SELECTORS.items():
        proof_path = root / TASK_IDS[check] / "gate_coverage.json"
        proof = json.loads(proof_path.read_text(encoding="utf-8"))
        verified = verify_required_tests(proof["required_node_ids"], preflight, pairs)
        if (proof.get("valid") is not True or proof.get("check_name") != check
                or proof.get("selector") != selector or proof.get("run_stamp") != stamp
                or any(proof.get(k) != verified[k] for k in verified)):
            raise ValueError("Selector coverage proof does not match actual layer executions")
        coverage.append({"check_name": check, "selector": selector, "valid": True,
                         "selected_test_count": verified["selected_test_count"],
                         "source_invocation_ids": verified["source_invocation_ids"],
                         "proof_sha256": hashlib.sha256(proof_path.read_bytes()).hexdigest()})
    return {"invocations": records, "unique_models_built": len(model_ids),
            "unique_tests_passed": len(test_ids), "complete_model_and_test_coverage": True,
            "selector_coverage": coverage, "sql_test_executions": sum(r["result_count"] for r in records if r["action"] == "test")}


def collect(run_id):
    # Runtime dependency stays outside imports used by offline unit tests.
    from airflow.models import DagRun, TaskInstance
    from airflow.utils.session import create_session
    from _fraudlens_orchestration_common import (
        bronze_dataset_order, orchestration_artifact_dir, read_orchestration_artifact,
    )
    if not re.fullmatch(r"[A-Za-z0-9_:-]{1,200}", run_id):
        raise ValueError("Invalid local run ID")
    runs = {}
    with create_session() as session:
        for stage, suffix in (("pipeline", "pipeline_orchestration"), ("ingestion", "ingestion_workflow"),
                              ("transformation", "transformation_workflow"), ("validation", "validation_workflow")):
            dag_id = "fraudlens_" + suffix
            identity = run_id if stage == "pipeline" else run_id + "__" + stage
            run = session.query(DagRun).filter_by(dag_id=dag_id, run_id=identity).one()
            tasks = session.query(TaskInstance).filter_by(dag_id=dag_id, run_id=identity).all()
            if len(tasks) != TASK_COUNTS[suffix]:
                raise ValueError("Task inventory differs from the governed DAG")
            runs[stage] = {
                "dag_id": dag_id, "run_id": identity, "logical_date": run.logical_date.isoformat(),
                "state": run.state, "batch_id": run.conf.get("batch_id"), "profile": run.conf.get("profile"),
                "threads": run.conf.get("threads"),
                "started_at_utc": run.start_date.isoformat() if run.start_date else None,
                "ended_at_utc": run.end_date.isoformat() if run.end_date else None,
                "tasks": [{"task_id": t.task_id, "state": t.state, "attempts": t.prev_attempted_tries,
                           "started_at_utc": t.start_date.isoformat() if t.start_date else None,
                           "ended_at_utc": t.end_date.isoformat() if t.end_date else None,
                           "duration_seconds": t.duration} for t in sorted(tasks, key=lambda t: t.task_id)],
            }
            if stage == "pipeline":
                stamp = run.logical_date.strftime("%Y%m%dT%H%M%S")
            elif run.conf.get("parent_run_id") != run_id:
                raise ValueError("Child lacks the matching parent ID")
    batch_id = runs["pipeline"]["batch_id"]
    recovery = read_orchestration_artifact(
        orchestration_artifact_dir("pipeline", stamp) / "runtime_recovery.json", profile="local")
    if recovery:
        if (recovery.get("run_id") != run_id or recovery.get("batch_id") != batch_id
                or recovery.get("logical_date") != runs["pipeline"]["logical_date"]
                or recovery.get("preserved_successful_tasks") != 42):
            raise ValueError("Recovery record does not match the completed data stages")
        initial_start = datetime.fromisoformat(recovery["original_master_started_at_utc"])
        resumed_start = datetime.fromisoformat(runs["pipeline"]["started_at_utc"])
        if initial_start > resumed_start:
            raise ValueError("Recovery window starts after the resumed attempt")
        runs["pipeline"]["initial_started_at_utc"] = initial_start.isoformat()
    require_ordered_flow(runs, run_id, batch_id)
    stages = {stage: read_orchestration_artifact(orchestration_artifact_dir(stage, stamp) / (stage + "_summary.json"),
                                                profile="local")
              for stage in ("ingestion", "transformation", "validation")}
    require_complete_pipeline(stages, run_id=run_id, batch_id=batch_id, profile="local",
                              logical_date=runs["pipeline"]["logical_date"], datasets=bronze_dataset_order())
    master = read_orchestration_artifact(orchestration_artifact_dir("pipeline", stamp) / "pipeline_summary.json", profile="local")
    if not master or master.get("run_id") != run_id or master.get("status") != "success":
        raise ValueError("Missing matching terminal pipeline summary")
    return {"schema_version": 1, "issue": 102, "run_id": run_id, "batch_id": batch_id,
            "runs": runs, "dbt": dbt_evidence(stamp), "matching_child_summaries": True,
            "master_summary_verified": True, "recovery": recovery, "valid": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"valid": False, "status": "not_qualified"}) + "\n", encoding="utf-8")
    report = collect(args.run_id)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": report["valid"], "models": report["dbt"]["unique_models_built"],
                      "tests": report["dbt"]["unique_tests_passed"]}))


if __name__ == "__main__":
    main()
