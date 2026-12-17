"""Verify overlapping selector gates against passing tests from this validation run."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.validate_dbt_execution import require_successful_tests

SELECTORS = {
    "kpi_tag_test": "tag:kpi",
    "quality_critical_gate_test": "quality_critical_gate",
    "governance_critical_gate_test": "governance_critical_gate",
    "contract_critical_gate_test": "contract_critical_gate",
    "audit_traceability_gate_test": "audit_traceability_gate",
}
TASK_IDS = {name: ("validate_kpi_gate." if name == "kpi_tag_test" else "validate_governance_gate.") + name
            for name in SELECTORS}
LAYER_TASKS = ["validate_" + layer + "_gate." + layer + "_tag_test" for layer in ("bronze", "silver", "gold")]


def manifest_fingerprint(manifest):
    nodes = {key: {field: value.get(field) for field in
                  ("resource_type", "raw_code", "checksum", "schema", "alias", "test_metadata")}
             for key, value in manifest["nodes"].items() if value["resource_type"] in ("model", "test")}
    for key in nodes:
        nodes[key]["parent_nodes"] = sorted(manifest["nodes"][key].get("depends_on", {}).get("nodes", []))
        config = manifest["nodes"][key].get("config", {})
        nodes[key]["test_policy"] = {k: config.get(k) for k in ("severity", "fail_calc", "warn_if", "error_if", "limit")}
    macros = {key: value["macro_sql"] for key, value in manifest.get("macros", {}).items()
              if value.get("package_name") == "fraudlens"}
    return hashlib.sha256(json.dumps({"nodes": nodes, "macros": macros}, sort_keys=True).encode()).hexdigest()


def verify_required_tests(required, preflight, pairs):
    required = set(required)
    if not required or not required.issubset(preflight["nodes"]):
        raise ValueError("Gate must select a nonempty set of known tests")
    fingerprint = manifest_fingerprint(preflight)
    started = datetime.fromisoformat(preflight["metadata"]["generated_at"].replace("Z", "+00:00"))
    passed, invocations = set(), []
    if len(pairs) != 3:
        raise ValueError("All three layer result sets are required")
    for results, manifest in pairs:
        require_successful_tests(results, manifest)
        if manifest_fingerprint(manifest) != fingerprint:
            raise ValueError("Gate results have different model, test, macro, or severity definitions")
        generated = datetime.fromisoformat(results["metadata"]["generated_at"].replace("Z", "+00:00"))
        if generated < started:
            raise ValueError("Gate results predate this validation preflight")
        passed.update(row["unique_id"] for row in results["results"])
        invocations.append(results["metadata"]["invocation_id"])
    if len(set(invocations)) != 3 or not required.issubset(passed):
        raise ValueError("Gate lacks actual passing execution for every selected test")
    return {"valid": True, "required_node_ids": sorted(required), "selected_test_count": len(required),
            "source_invocation_ids": invocations, "manifest_fingerprint": fingerprint,
            "evidence_mode": "verified_layer_results"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", required=True, choices=SELECTORS)
    parser.add_argument("--run-stamp", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"\d{8}T\d{6}", args.run_stamp):
        raise ValueError("Invalid run stamp")
    root = ROOT / "dbt/target/orchestration" / args.run_stamp
    target = root / TASK_IDS[args.check] / "gate_coverage.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('{"valid": false}\n', encoding="utf-8")
    selector = SELECTORS[args.check]
    command = ["dbt", "--quiet", "--no-write-json", "ls", "--project-dir", "dbt",
               "--profiles-dir", "dbt/profiles", "--profile", "fraudlens_local_spark", "--target", "local",
               "--resource-type", "test", "--output", "json", "--select" if selector.startswith("tag:") else "--selector",
               selector, "--target-path", str(root / "gate_catalog"), "--log-path", str(root / "gate_catalog_logs")]
    selected = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
    ids = [json.loads(line)["unique_id"] for line in selected.stdout.splitlines() if line.strip()]
    preflight = json.loads((root / "validate_preflight.preflight_parse/manifest.json").read_text(encoding="utf-8"))
    pairs = [(json.loads((root / task / "run_results.json").read_text(encoding="utf-8")),
              json.loads((root / task / "manifest.json").read_text(encoding="utf-8"))) for task in LAYER_TASKS]
    proof = verify_required_tests(ids, preflight, pairs)
    proof.update(check_name=args.check, selector=selector, run_stamp=args.run_stamp)
    target.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": True, "selected_tests": len(ids), "evidence_mode": proof["evidence_mode"]}))


if __name__ == "__main__":
    main()
