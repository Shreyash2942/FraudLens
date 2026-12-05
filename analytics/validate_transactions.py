"""Read-only local source-grain, join, filter and payment-cohort qualification."""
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
from analytics.transactions import TransactionDataError, transaction_frame, payment_frame, linked_payments, filtered, counts, branch_activity


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("analytics/app.py", "analytics/gold.py", "analytics/gold-models.json", "analytics/models.py", "analytics/transactions.py",
           "analytics/streamlit_connection.py", "analytics/validate_transactions.py", "requirements-analytics.txt", ".streamlit/config.toml",
           "dbt/models/gold/facts/fact_transactions.sql", "dbt/models/gold/facts/fact_payment_events.sql", "dbt/models/gold/dimensions/dim_device.sql")


def validate(reader: GoldReader) -> dict:
    start = time.monotonic()
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, check=False)
    report = {"schema_version": 1, "issue": 97, "checked_at_utc": datetime.now(timezone.utc).isoformat(), "valid": False,
              "scope": "live synthetic local Hive transaction/channel/branch and linked-payment slice",
              "warehouse_writes": False, "paid_resources_created": False, "containers_created": False,
              "source_identity": {"checkout_commit": git.stdout.decode().strip() if git.returncode == 0 else None,
                                  "working_tree_note": "LF-normalized fingerprints identify tested files; checkout SHA alone is not the final tested tree.",
                                  "source_file_sha256": {p: hashlib.sha256((ROOT / p).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in SOURCES}}}
    try:
        data = reader.transactions_data()
        frame = transaction_frame(data)
        payments = payment_frame(data["fact_payment_events"])
        if frame.empty:
            raise TransactionDataError("No observed transactions")
        report["source_grains"] = {}
        for model, source in (("fact_transactions", frame), ("fact_payment_events", payments)):
            grain = reader.profile(model)
            report["source_grains"][model] = grain
            if grain != {"rows": len(source), "distinct_keys": len(source), "null_keys": 0}:
                raise TransactionDataError("Source count or grain mismatch")
        raw_breakdowns = {}
        for column in ("transaction_status", "payment_rail_code"):
            expected = dict(Counter(row[column] if row[column] and str(row[column]).strip() else "(Unknown)" for row in data["fact_transactions"]))
            actual = counts(frame, column).set_index(column).Transactions.to_dict()
            if actual != expected:
                raise TransactionDataError("Raw transaction category mismatch")
            raw_breakdowns[column] = actual
        first = frame.iloc[0]
        scenarios = {}
        for name, lower, upper, selections in (
                ("all", frame.transaction_date.min(), frame.transaction_date.max(), {}),
                ("one_transaction_day", first.transaction_date, first.transaction_date, {}),
                ("channel_device", frame.transaction_date.min(), frame.transaction_date.max(), {"channel_code": [first.channel_code], "operating_system_code": [first.operating_system_code]}),
                ("branch_origin", frame.transaction_date.min(), frame.transaction_date.max(), {"branch_label": [first.branch_label], "origin_region": [first.origin_region]}),
                ("reversal_flag", frame.transaction_date.min(), frame.transaction_date.max(), {"reversal_label": ["True"]})):
            selected = filtered(frame, lower, upper, selections)
            expected = [row for row in frame.to_dict("records") if lower <= row["transaction_date"] <= upper
                        and all(not values or row[column] in values for column, values in selections.items())]
            if set(selected.payment_transaction_id) != {row["payment_transaction_id"] for row in expected}:
                raise TransactionDataError("Filter population mismatch")
            linked = linked_payments(selected, payments)
            instruction_ids = set(row["payment_instruction_id"] for row in expected if row["payment_instruction_id"] is not None)
            raw_payments = [row for row in data["fact_payment_events"] if row["payment_instruction_id"] in instruction_ids]
            if len(linked) != len(raw_payments) or int(linked.fraud_alert_count.sum()) != sum(int(row["fraud_alert_count"]) for row in raw_payments):
                raise TransactionDataError("Linked payment measures multiplied or lost")
            if branch_activity(selected).Transactions.sum() != len(selected):
                raise TransactionDataError("Branch totals lost unknown origin")
            scenarios[name] = {"transactions": len(selected), "distinct_linked_payments": len(linked),
                               "payment_alert_count": int(linked.fraud_alert_count.sum()), "branch_totals_preserved": True}
        linked = linked_payments(frame, payments)
        report.update(valid=True, observations={"transactions": len(frame), "from": str(frame.transaction_date.min()), "through": str(frame.transaction_date.max()),
                      "payment_rows_loaded": len(payments), "linked_payments": len(linked),
                      "transactions_missing_payment_context": int((~frame.payment_instruction_id.isin(payments.payment_instruction_id)).sum()),
                      "reversal_flags_true": int((frame.is_reversal == True).sum()), "cross_border_flags_true": int((frame.is_cross_border == True).sum()),
                      "distinct_recorded_device_ids": int(frame.device_id.nunique()), "unmatched_device_transactions": int((~frame.device_matched).sum()),
                      "transactions_without_recorded_branch": int(frame.branch_id.isna().sum()),
                      "payment_high_risk_flags_true": int((linked.is_high_risk_payment_event == True).sum()), "payment_alert_count": int(linked.fraud_alert_count.sum())},
                      lookups={model: len(data[model]) for model in ("dim_channel", "dim_device", "dim_branch", "dim_region")},
                      join_transaction_counts=[len(data["fact_transactions"]), len(frame)], raw_breakdowns=raw_breakdowns, filter_scenarios=scenarios,
                      limitations=["Device attributes are recorded profile context, not proven historical event-time state.",
                                   "Branch region follows channel branch only; no customer-residency fallback.",
                                   "Payment panels select distinct instructions linked to filtered transactions; payment-event dates are independent.",
                                   "No financial headline, new fraud classification, current-source upstream rebuild or all-dashboard reconciliation certified; #98/#99/#100 remain open."])
    except (GoldConnectionError, TransactionDataError):
        report["error"] = "source_grain_lookup_filter_or_payment_validation_failed"
    report["elapsed_seconds"] = round(time.monotonic() - start, 3)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path(".ci-artifacts/issue97-transactions.json"))
    args = parser.parse_args()
    report = validate(GoldReader())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": report["valid"], "report": str(args.report), "elapsed_seconds": report["elapsed_seconds"]}))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
