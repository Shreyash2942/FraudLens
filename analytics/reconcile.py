"""Cross-dashboard reconciliation of additive counts; percentage expectations stay in dbt."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

from analytics.executive import ExecutiveDataError, executive_records, select_period
from analytics.gold import GoldConnectionError, GoldReader
from analytics.metric_policy import validate as validate_policy
from analytics.operations import OperationsDataError, operations_frame, case_frame, FILTERS as OP_FILTERS, filtered_alerts
from analytics.transactions import TransactionDataError, transaction_frame, payment_frame, FILTERS as TX_FILTERS, filtered, linked_payments
from analytics.transactions import category
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]


class AlignmentError(ValueError):
    """At least one published value or source grain differs from its governed source."""


def day(value) -> date:
    return value if type(value) is date else date.fromisoformat(str(value))


def reconcile_counts(executive: dict, transactions: dict, operations: dict, daily: list[dict]) -> dict:
    """Compare additive source values without calculating or averaging a KPI rate."""
    try:
        exe = executive_records(executive)
        tx = transaction_frame(transactions)
        alerts = operations_frame(operations)
        payments = payment_frame(transactions["fact_payment_events"])
        if tx.empty or alerts.empty or not exe["daily"]:
            raise AlignmentError("No observed qualification population")
        def by_day(rows, date_field, predicate=lambda row: True):
            return Counter(day(row[date_field]) for row in rows if predicate(row))
        mappings = {
            "total_transactions": by_day(transactions["fact_transactions"], "transaction_date"),
            "total_fraud_alerts": by_day(operations["alerts"], "alert_created_date"),
            "high_severity_alert_count": by_day(operations["alerts"], "alert_created_date", lambda row: row["is_high_severity_alert"] is True),
            "alerts_with_cases_count": by_day(operations["alerts"], "alert_created_date", lambda row: row["fraud_case_id"] is not None),
            "reversed_transaction_count": by_day(transactions["fact_transactions"], "transaction_date", lambda row: row["is_reversal"] is True),
            "cross_border_transaction_count": by_day(transactions["fact_transactions"], "transaction_date", lambda row: row["is_cross_border"] is True)}
        observed = set(mappings["total_transactions"]) | set(mappings["total_fraud_alerts"]) | {day(row["payment_event_date"]) for row in transactions["fact_payment_events"]}
        for name, rows in (("daily KPI", exe["daily"]), ("daily fact", daily)):
            keys = [day(row["metric_date"]) for row in rows]
            if len(set(keys)) != len(keys) or set(keys) != observed:
                raise AlignmentError(name + " date coverage differs")
            for row in rows:
                for field, expected in mappings.items():
                    if field not in row and name == "daily KPI" and field in ("reversed_transaction_count", "cross_border_transaction_count"):
                        continue  # Not selected by the executive client; covered by the warehouse test.
                    if row[field] != expected[day(row["metric_date"])]:
                        raise AlignmentError(name + " count differs: " + field)
        snapshot = exe["snapshot"][0]
        snapshot_expected = {"total_payment_events": len(payments), "total_fraud_alerts": int(payments.fraud_alert_count.sum()),
                             "high_risk_payment_event_count": int((payments.is_high_risk_payment_event == True).sum()),
                             "open_alert_count": int(payments.open_alert_count.sum())}
        for field, expected in snapshot_expected.items():
            if snapshot[field] != expected:
                raise AlignmentError("Snapshot differs: " + field)
        if snapshot["total_fraud_alerts"] != len(alerts):
            raise AlignmentError("Alert and payment source universes differ")
        payment_keys = set(payments.payment_instruction_id)
        if any(row["payment_instruction_id"] not in payment_keys for row in operations["alerts"]):
            raise AlignmentError("Alert-to-payment coverage differs")
        return {"valid": True, "counts": {"transactions": len(tx), "alerts": len(alerts), "distinct_cases": len(case_frame(alerts)),
                "payments": len(payments), "daily_rows": len(daily), "period_rows": len(exe["periods"])},
                "snapshot_counts": snapshot_expected, "daily_fields_reconciled": list(mappings),
                "transaction_currency_codes": sorted({str(row["transaction_currency_code"]) for row in transactions["fact_transactions"]}),
                "rate_validation": "dbt shared-macro warehouse tests; no Python percentage formula",
                "publication_limits": ["Monetary/FX/confirmed-fraud panels stay blocked without qualified contracts.",
                                       "Missing closure/SLA fields remain unknown; device/org attributes are not event-time histories.",
                                       "Load/build metadata does not certify pipeline freshness."]}
    except (ExecutiveDataError, OperationsDataError, TransactionDataError, ValueError, KeyError, TypeError):
        raise AlignmentError("Published counts, coverage, grain or source values are inconsistent") from None


def validate(reader: GoldReader) -> dict:
    report = {"schema_version": 1, "issue": 98, "checked_at_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "published synthetic local Gold dashboards", "valid": False, "warehouse_writes": False}
    report["publication_policy"] = validate_policy()
    if not report["publication_policy"]["valid"]:
        report["error"] = "metric_publication_policy_failed"
        return report
    try:
        transactions = reader.transactions_data()
        operations = reader.operations_data()
        executive = reader.executive_data()
        daily = reader.alignment_daily()
        groups = {"transactions": transactions, "operations": operations, "executive": executive, "daily_fact": {"daily": daily}}
        canonical = {group: {name: sorted(rows, key=lambda row: json.dumps(row, sort_keys=True, default=str))
                              for name, rows in tables.items()} for group, tables in groups.items()}
        report["data_fingerprint"] = hashlib.sha256(json.dumps(canonical, sort_keys=True, default=str).encode()).hexdigest()
        report["data_observed_at_utc"] = datetime.now(timezone.utc).isoformat()
        report.update(reconcile_counts(executive, transactions, operations, daily))
        report["filter_review"] = review_filters(executive, transactions, operations)
        report["dimensional_review"] = review_dimensions(transactions, operations)
    except (GoldConnectionError, AlignmentError):
        report["error"] = "source_or_publication_alignment_failed"
    return report


def review_dimensions(transactions: dict, operations: dict) -> dict:
    """Verify the declared attribution routes against independent source-key dictionaries."""
    try:
        tx = transaction_frame(transactions)
        ops = operations_frame(operations)
        channels = {row["channel_event_id"]: row for row in transactions["dim_channel"]}
        devices = {row["device_id"]: row for row in transactions["dim_device"]}
        branches = {row["branch_id"]: row for row in transactions["dim_branch"]}
        units = {row["business_unit_id"]: row for row in operations["dim_business_unit"]}
        def key(value):
            return None if pd.isna(value) else value
        for row in tx.to_dict("records"):
            channel = channels.get(key(row["channel_event_id"]), {})
            branch = branches.get(channel.get("branch_id"), {})
            if key(row["branch_id"]) != channel.get("branch_id") or key(row["region_id"]) != branch.get("region_id"):
                raise AlignmentError("Transaction origin used a different attribution route")
            if row["channel_code"] != category(channel.get("channel_code")):
                raise AlignmentError("Channel label differs from its event-key source")
            device = devices.get(key(row["device_id"]), {})
            for field in ("device_status", "operating_system_code", "device_risk_band"):
                if row[field] != category(device.get(field)):
                    raise AlignmentError("Device context differs from its device-key source")
        for row in ops.to_dict("records"):
            unit = units.get(key(row["owning_business_unit_id"]), {})
            if key(row["region_id"]) != unit.get("region_id"):
                raise AlignmentError("Operations region did not follow owning business unit")
        for frame, fields in ((tx, ("channel_code", "operating_system_code", "branch_label", "origin_region")),
                              (ops, ("alert_status", "alert_severity", "queue_code", "business_unit_label", "analyst_team_label", "region_label"))):
            for field in fields:
                if int(frame.groupby(field, dropna=False).size().sum()) != len(frame):
                    raise AlignmentError("A dimension breakdown dropped source rows")
        return {"valid": True, "transaction_rows_before_after": [len(transactions["fact_transactions"]), len(tx)],
                "alert_rows_before_after": [len(operations["alerts"]), len(ops)],
                "transaction_region_role": "channel_branch_origin", "operations_region_role": "owning_business_unit",
                "unknown_transaction_branch_rows": int(tx.branch_id.isna().sum()),
                "distinct_linked_cases": len(case_frame(ops)), "source_routes_checked": True,
                "device_and_org_attributes": "recorded context; no event-time history or customer-residency fallback"}
    except (ValueError, KeyError, TypeError):
        raise AlignmentError("Dimensional consistency review failed") from None


def warehouse_proof(proof: dict, root: Path = ROOT, required: set[str] | None = None) -> dict:
    """Require passing warehouse results and current source fingerprints, not a stale success file."""
    required = required or {"test_dashboard_kpi_alignment", "test_executive_period_reconciliation", "test_kpi_rate_guardrails"}
    if proof.get("schema_version") != 1 or not proof.get("invocation_id") or proof.get("matching_manifest_invocation") is not True:
        raise AlignmentError("Invalid warehouse proof identity")
    results = {result["name"]: result for result in proof["results"]}
    if len(results) != len(proof["results"]):
        raise AlignmentError("Duplicate warehouse result identity")
    if not required <= set(results) or any(results[name]["status"] != "pass" or results[name]["failures"] != 0 for name in required):
        raise AlignmentError("Warehouse checks did not pass")
    required_paths = {"dbt/tests/validation/" + name + ".sql" if name in ("test_dashboard_kpi_alignment", "test_dashboard_flag_alignment")
                      else "dbt/tests/gold/" + name + ".sql" for name in required}
    required_paths.add("dbt/models/gold/facts/fact_daily_fraud_metrics.sql")
    required_paths |= set(json.loads((root / "analytics/metric-contract.json").read_text())["model_sources"].values())
    for relative in required_paths:
        if relative not in proof["source_checksums"]:
            raise AlignmentError("Missing executed source identity")
        actual = hashlib.sha256((root / relative).read_text(encoding="utf-8").strip().encode()).hexdigest()
        if actual != proof["source_checksums"][relative]:
            raise AlignmentError("Executed warehouse source differs from checkout")
    for name in ("fraudlens_pct", "fraudlens_safe_divide"):
        raw = proof["macro_sources"][name]
        if not raw.strip() or raw.strip() not in (root / "dbt/macros/kpi_metrics.sql").read_text(encoding="utf-8"):
            raise AlignmentError("Executed rate macro differs from checkout")
    return {"valid": True, "invocation_id": proof["invocation_id"], "generated_at_utc": proof["generated_at_utc"],
            "tests": [results[name] for name in sorted(required)], "executed_sources_match": True,
            "current_source_build_certified": False, "scope": "published metric SQL checks; no upstream rebuild or monetary certification"}


def data_proof(before: dict, current: dict, proofs: list[dict]) -> dict:
    if before.get("valid") is not True or not before.get("data_fingerprint") or before["data_fingerprint"] != current.get("data_fingerprint"):
        raise AlignmentError("Published data changed during qualification")
    observed_before = datetime.fromisoformat(before["observed_at_utc"])
    observed_after = datetime.fromisoformat(current["data_observed_at_utc"])
    if any(observed_before > datetime.fromisoformat(proof["started_at_utc"])
           or observed_after < datetime.fromisoformat(proof["generated_at_utc"]) for proof in proofs):
        raise AlignmentError("Warehouse execution lies outside the observed data window")
    return {"valid": True, "same_published_data_before_after": True, "data_fingerprint": before["data_fingerprint"],
            "before_utc": before["observed_at_utc"], "after_utc": current["data_observed_at_utc"],
            "scope": "observed stable local data window; not a database transaction or production freshness SLA"}


def review_filters(executive: dict, transactions: dict, operations: dict) -> dict:
    """Exercise every currently observed category and both inclusive date boundaries."""
    try:
        tx = transaction_frame(transactions)
        ops = operations_frame(operations)
        payments = payment_frame(transactions["fact_payment_events"])
        exe = executive_records(executive)
        snapshot_before = json.dumps(exe["snapshot"], sort_keys=True, default=str)
        scenarios = []
        for page, frame, definitions, date_field, selector, key in (
                ("operations", ops, OP_FILTERS, "alert_created_date", filtered_alerts, "fraud_alert_id"),
                ("transactions", tx, TX_FILTERS, "transaction_date", filtered, "payment_transaction_id")):
            lower, upper = frame[date_field].min(), frame[date_field].max()
            samples = [("first_day", lower, lower, {}), ("last_day", upper, upper, {})]
            samples.extend((field, lower, upper, {field: [value]}) for field in definitions for value in sorted(frame[field].unique()))
            records = frame.to_dict("records")
            for name, start, end, selections in samples:
                selected = selector(frame, start, end, selections)
                expected = [row for row in records if start <= row[date_field] <= end
                            and all(not values or row[field] in values for field, values in selections.items())]
                if set(selected[key]) != {row[key] for row in expected}:
                    raise AlignmentError("Filter population differs")
                if page == "operations":
                    expected_cases = {row["fraud_case_id"] for row in expected if pd.notna(row["fraud_case_id"])}
                    if set(case_frame(selected).fraud_case_id) != expected_cases:
                        raise AlignmentError("Case filters changed distinct case coverage")
                else:
                    expected_instructions = {row["payment_instruction_id"] for row in expected if pd.notna(row["payment_instruction_id"])}
                    actual = linked_payments(selected, payments)
                    if set(actual.payment_instruction_id) != expected_instructions & set(payments.payment_instruction_id):
                        raise AlignmentError("Payment filter mixed dates or multiplied instructions")
                scenarios.append({"page": page, "filter": name, "selected_rows": len(selected), "valid": True})
        for key in (period["period_key"] for period in exe["periods"]):
            period, rows = select_period(exe, key)
            if len(rows) != period["observed_days"]:
                raise AlignmentError("Executive period coverage differs")
            scenarios.append({"page": "executive", "period": key, "observed_days": len(rows), "valid": True})
        if json.dumps(exe["snapshot"], sort_keys=True, default=str) != snapshot_before:
            raise AlignmentError("Executive period filters mutated the whole-build snapshot")
        return {"valid": True, "scenario_count": len(scenarios), "scenarios": scenarios,
                "snapshot_isolated": True, "payment_dates_independent": True, "all_observed_filter_values_checked": True}
    except (ValueError, KeyError, TypeError):
        raise AlignmentError("Filter/grain review failed") from None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path(".ci-artifacts/issue98-alignment.json"))
    parser.add_argument("--warehouse-proof", type=Path, default=Path(".ci-artifacts/issue98-warehouse-proof.json"))
    parser.add_argument("--flag-proof", type=Path)
    parser.add_argument("--before-state", type=Path, default=Path(".ci-artifacts/issue98-before-state.json"))
    parser.add_argument("--capture-state", type=Path)
    args = parser.parse_args()
    report = validate(GoldReader())
    if args.capture_state:
        state = {"schema_version": 1, "valid": report["valid"], "data_fingerprint": report.get("data_fingerprint"),
                 "observed_at_utc": report.get("data_observed_at_utc")}
        args.capture_state.parent.mkdir(parents=True, exist_ok=True)
        args.capture_state.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"captured": report["valid"], "state": str(args.capture_state)}))
        return 0 if report["valid"] else 1
    report["count_consistency_valid"] = report["valid"]
    try:
        primary = json.loads(args.warehouse_proof.read_text(encoding="utf-8"))
        flags_proof = json.loads((args.flag_proof or args.warehouse_proof).read_text(encoding="utf-8"))
        report["warehouse_validation"] = warehouse_proof(primary)
        report["warehouse_flag_validation"] = warehouse_proof(flags_proof, required={"test_dashboard_flag_alignment"})
        report["data_window_validation"] = data_proof(json.loads(args.before_state.read_text(encoding="utf-8")), report, [primary, flags_proof])
    except (OSError, ValueError, KeyError, TypeError):
        report["valid"] = False
        report["warehouse_validation"] = {"valid": False, "error": "missing_failed_or_stale_warehouse_proof"}
    identity = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, check=False)
    paths = ["analytics/reconcile.py", "analytics/gold.py", "analytics/gold-models.json", "analytics/executive.py",
             "analytics/operations.py", "analytics/transactions.py", "dbt/tests/validation/test_dashboard_kpi_alignment.sql",
             "dbt/tests/gold/test_executive_period_reconciliation.sql", "dbt/macros/kpi_metrics.sql",
             "analytics/metric-contract.json", "analytics/metric_policy.py"]
    paths += ["dbt/models/gold/gold_exposures.yml", "requirements-analytics.txt", "dbt/tests/gold/test_kpi_rate_guardrails.sql"]
    paths += ["dbt/tests/validation/test_dashboard_flag_alignment.sql", "scripts/analytics/export_alignment_proof.py"]
    report["source_identity"] = {"checkout_commit": identity.stdout.decode().strip() if identity.returncode == 0 else None,
                                 "working_tree_note": "Fingerprints identify tested files; checkout SHA alone is not the final tree.",
                                 "source_file_sha256": {p: hashlib.sha256((ROOT / p).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in paths}}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": report["valid"], "report": str(args.report)}))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
