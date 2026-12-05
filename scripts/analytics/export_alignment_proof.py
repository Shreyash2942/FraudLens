"""Export minimal public-code evidence from a dbt invocation without row data or connection settings."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


TESTS = {"test_dashboard_kpi_alignment", "test_executive_period_reconciliation", "test_kpi_rate_guardrails", "test_dashboard_flag_alignment"}


def export(results: dict, manifest: dict) -> dict:
    invocation = results["metadata"]["invocation_id"]
    if not invocation or invocation != manifest["metadata"]["invocation_id"]:
        raise ValueError("dbt results and manifest belong to different invocations")
    selected = []
    for result in results["results"]:
        name = manifest["nodes"][result["unique_id"]]["name"]
        if name in TESTS:
            selected.append({"name": name, "status": result["status"], "failures": result["failures"],
                             "execution_seconds": result["execution_time"]})
    checksums = {}
    for node in manifest["nodes"].values():
        if node["resource_type"] == "model" or node.get("name") in TESTS:
            code = node["raw_code"].replace("\r\n", "\n").strip().encode()
            checksums["dbt/" + node["original_file_path"]] = hashlib.sha256(code).hexdigest()
    macros = {node["name"]: node.get("macro_sql", node.get("raw_code", "")).replace("\r\n", "\n")
              for node in manifest["macros"].values() if node["name"] in ("fraudlens_pct", "fraudlens_safe_divide")}
    return {"schema_version": 1, "invocation_id": invocation, "matching_manifest_invocation": True,
            "generated_at_utc": results["metadata"]["generated_at"],
            "started_at_utc": min(timing["started_at"] for result in results["results"] for timing in result.get("timing", []) if timing["name"] == "execute"),
            "results": selected,
            "source_checksums": checksums, "macro_sources": macros}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    proof = export(json.loads(args.results.read_text()), json.loads(args.manifest.read_text()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"exported_tests": len(proof["results"]), "source_files": len(proof["source_checksums"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
