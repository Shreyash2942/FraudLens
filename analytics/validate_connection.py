"""Read-only live metadata/data checks, with sanitized evidence and no warehouse writes."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from analytics.gold import GoldConnectionError, GoldReader


ROOT = Path(__file__).resolve().parents[1]


def source_identity() -> dict:
    paths = ["analytics/gold.py", "analytics/models.py", "analytics/gold-models.json", "analytics/app.py",
             "analytics/streamlit_connection.py", "analytics/validate_connection.py", "requirements-analytics.txt",
             ".streamlit/config.toml"]
    return {"checkout_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
            "tracked_changes_present": bool(subprocess.check_output(["git", "diff", "HEAD", "--name-only"], cwd=ROOT).strip()),
            "source_file_sha256": {p: hashlib.sha256((ROOT / p).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in paths}}


def validate(reader: GoldReader, *, check_grain: bool = True) -> dict:
    report = {"schema_version": 1, "scope": "live_local_hive_read_only", "checked_at_utc": datetime.now(timezone.utc).isoformat(),
              "database": "gold", "connection_ok": False, "models": {}, "valid": False,
              "security_boundary": "fixed_application_reads; Hive NONE is not authenticated warehouse RBAC",
              "warehouse_writes": False, "dashboard_or_kpi_parity_certified": False}
    try:
        if not reader.ping():
            raise GoldConnectionError("Invalid ping")
        visible = reader.inventory()
        report["connection_ok"] = True
    except GoldConnectionError:
        report["error"] = "connection_or_schema_unavailable"
        return report
    for model in reader.models.values():
        start = time.monotonic()
        item = {"alias": model.alias, "kind": model.kind, "required": model.required, "key": model.key}
        report["models"][model.name] = item
        if model.alias not in visible:
            item["state"] = "missing_required" if model.required else "not_built_optional"
            continue
        try:
            columns = reader.columns(model.name)
            item["selected_column_types"] = {name: columns.get(name) for name in model.columns}
            item["missing_columns"] = sorted(set(model.columns) - set(columns))
            if item["missing_columns"]:
                item["state"] = "incompatible_columns"
                continue
            expected_key_type = "date" if model.key in ("calendar_date", "metric_date") else "timestamp" if model.key == "snapshot_at_utc" else "string"
            if columns[model.key].lower() != expected_key_type:
                item.update(state="incompatible_key_type", expected_key_type=expected_key_type)
                continue
            item["sample_rows_read"] = len(reader.sample(model.name, 2))
            item["state"] = "readable" if item["sample_rows_read"] else "empty"
            if check_grain:
                grain = reader.profile(model.name)
                item["grain_check"] = grain
                if grain["null_keys"] or grain["rows"] != grain["distinct_keys"]:
                    item["state"] = "invalid_grain"
        except GoldConnectionError:
            item["state"] = "read_failed"
        finally:
            item["elapsed_seconds"] = round(time.monotonic() - start, 3)
    report["valid"] = all(item["state"] == "readable" or (not item["required"] and item["state"] == "not_built_optional")
                          for item in report["models"].values())
    report["required_models_readable"] = sum(item["required"] and item["state"] == "readable" for item in report["models"].values())
    report["missing_optional_models"] = [name for name, item in report["models"].items() if item["state"] == "not_built_optional"]
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path(".ci-artifacts/issue94-access.json"))
    parser.add_argument("--skip-grain", action="store_true", help="Read schema and bounded samples only; does not prove unique keys")
    args = parser.parse_args()
    try:
        report = validate(GoldReader(), check_grain=not args.skip_grain)
        report.update(source_identity())
    except Exception:
        raise SystemExit("Gold validation failed; private provider details suppressed") from None
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": report["valid"], "report": str(args.report),
                      "required_models_readable": report.get("required_models_readable", 0),
                      "missing_optional_models": report.get("missing_optional_models", [])}))
    raise SystemExit(0 if report["valid"] else 1)


if __name__ == "__main__":
    main()
