"""Read-only local qualification of alert-grain counts, ownership lookups and filters."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time

from analytics.gold import GoldConnectionError, GoldReader
from analytics.operations import OperationsDataError, operations_frame, counted, case_frame, filtered_alerts, pattern_matrix


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("analytics/app.py", "analytics/gold.py", "analytics/gold-models.json", "analytics/models.py",
           "analytics/operations.py", "analytics/streamlit_connection.py", "analytics/validate_operations.py",
           "dbt/models/gold/facts/fact_fraud_alerts.sql", "requirements-analytics.txt", ".streamlit/config.toml")


def source_identity() -> dict:
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, check=False)
    return {"checkout_commit": git.stdout.decode().strip() if git.returncode == 0 else None,
            "working_tree_note": "LF-normalized fingerprints identify tested files; checkout SHA alone is not a final-tree claim.",
            "source_file_sha256": {p: hashlib.sha256((ROOT / p).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in SOURCES}}


def validate(reader: GoldReader) -> dict:
    started = time.monotonic()
    report = {"schema_version": 1, "issue": 96, "checked_at_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "live synthetic local Hive Gold operations slice", "valid": False,
              "warehouse_writes": False, "paid_resources_created": False, "containers_created": False,
              "source_identity": source_identity()}
    try:
        data = reader.operations_data()
        frame = operations_frame(data)
        if frame.empty:
            raise OperationsDataError("No observed source alerts")
        grain = reader.profile("fact_fraud_alerts")
        report["source_grain"] = grain
        if grain != {"rows": len(frame), "distinct_keys": len(frame), "null_keys": 0}:
            raise OperationsDataError("Full source count does not match bounded result")
        breakdowns = {}
        for column in ("alert_status", "alert_severity", "queue_code", "signal_type_code", "risk_level", "alert_type_code", "alert_source_code"):
            expected = dict(Counter(row[column] if row[column] and str(row[column]).strip() else "(Unknown)" for row in data["alerts"]))
            actual = counted(frame, column, "Category").set_index("Category")["Alerts"].to_dict()
            if actual != expected or sum(actual.values()) != len(frame):
                raise OperationsDataError("Breakdown does not preserve source counts")
            breakdowns[column] = actual
        cases = case_frame(frame)
        first = frame.iloc[0]
        scenarios = {}
        for name, start, end, selections in (
                ("all", frame.alert_created_date.min(), frame.alert_created_date.max(), {}),
                ("one_day", first.alert_created_date, first.alert_created_date, {}),
                ("status_queue", frame.alert_created_date.min(), frame.alert_created_date.max(), {"alert_status": [first.alert_status], "queue_code": [first.queue_code]}),
                ("ownership_region", frame.alert_created_date.min(), frame.alert_created_date.max(), {"business_unit_label": [first.business_unit_label], "region_label": [first.region_label]})):
            selected = filtered_alerts(frame, start, end, selections)
            expected = [row for row in frame.to_dict("records") if start <= row["alert_created_date"] <= end
                        and all(not values or row[column] in values for column, values in selections.items())]
            if set(selected.fraud_alert_id) != {row["fraud_alert_id"] for row in expected}:
                raise OperationsDataError("Filter selection mismatch")
            if int(pattern_matrix(selected).to_numpy().sum()) != len(selected):
                raise OperationsDataError("Filtered pattern totals mismatch")
            scenarios[name] = {"alerts": len(selected), "distinct_cases": len(case_frame(selected)), "all_breakdown_totals_match": True}
        report.update(valid=True, observations={"alerts": len(frame), "from": str(frame.alert_created_date.min()),
                      "through": str(frame.alert_created_date.max()), "linked_alerts": int(frame.fraud_case_id.notna().sum()),
                      "distinct_cases": len(cases), "alerts_without_case": int(frame.fraud_case_id.isna().sum()),
                      "case_status_counts": counted(cases, "case_status", "Status").set_index("Status")["Alerts"].to_dict(),
                      "cases_with_closure_timestamp": int(cases.case_closed_at.notna().sum()),
                      "known_case_opening_sla_flags": int(frame.is_sla_breached.notna().sum()),
                      "cases_with_dispositions": int((cases.disposition_count > 0).sum())},
                      ownership={"lookup_rows": {m: len(data[m]) for m in ("dim_business_unit", "dim_analyst_team", "dim_region")},
                                 "alert_count_before_and_after": [len(data["alerts"]), len(frame)],
                                 "unknown_or_unmapped_region_alerts": int(frame.region_label.str.startswith("(").sum())},
                      breakdowns=breakdowns, filter_scenarios=scenarios,
                      limitations=["Recorded CLOSED status supplies no missing closure timestamp or measured duration.",
                                   "Null case-opening SLA flags are unknown, not compliant or a live overdue metric.",
                                   "No confirmed fraud outcomes, monetary ratios, current-source upstream rebuild or production RBAC is certified.",
                                   "Source freshness, other dashboard reconciliation and performance remain #98/#99."])
    except (GoldConnectionError, OperationsDataError):
        report["error"] = "source_grain_coverage_or_lookup_validation_failed"
    report["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path(".ci-artifacts/issue96-operations.json"))
    args = parser.parse_args()
    report = validate(GoldReader())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": report["valid"], "report": str(args.report), "elapsed_seconds": report["elapsed_seconds"]}))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
