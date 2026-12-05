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
        report.update(reconcile_counts(executive, transactions, operations, daily))
        report["filter_review"] = review_filters(executive, transactions, operations)
    except (GoldConnectionError, AlignmentError):
        report["error"] = "source_or_publication_alignment_failed"
    return report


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
    args = parser.parse_args()
    report = validate(GoldReader())
    identity = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, check=False)
    paths = ["analytics/reconcile.py", "analytics/gold.py", "analytics/gold-models.json", "analytics/executive.py",
             "analytics/operations.py", "analytics/transactions.py", "dbt/tests/validation/test_dashboard_kpi_alignment.sql",
             "dbt/tests/gold/test_executive_period_reconciliation.sql", "dbt/macros/kpi_metrics.sql",
             "analytics/metric-contract.json", "analytics/metric_policy.py"]
    report["source_identity"] = {"checkout_commit": identity.stdout.decode().strip() if identity.returncode == 0 else None,
                                 "working_tree_note": "Fingerprints identify tested files; checkout SHA alone is not the final tree.",
                                 "source_file_sha256": {p: hashlib.sha256((ROOT / p).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in paths}}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": report["valid"], "report": str(args.report)}))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
