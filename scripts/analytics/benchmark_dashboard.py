"""Bounded local Gold read and in-memory interaction benchmark; no warehouse writes."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

from analytics.executive import executive_records, select_period
from analytics.filters import date_window
from analytics.gold import GoldConnectionError, GoldReader
from analytics.operations import operations_frame, filtered_alerts, case_frame
from analytics.transactions import transaction_frame, payment_frame, filtered, linked_payments


TARGETS = {"load_seconds": 15, "in_memory_interaction_seconds": 0.5}


def measure(reader: GoldReader, repeats: int = 3) -> dict:
    if type(repeats) is not int or not 1 <= repeats <= 5:
        raise ValueError("Use one to five bounded repetitions")
    report = {"valid": True, "targets": TARGETS, "pages": {}, "warehouse_writes": False,
              "checked_at_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "live local reads plus parser/filter CPU; browser rendering measured separately"}
    for page in ("executive", "operations", "transactions"):
        started = time.perf_counter()
        if page == "executive":
            data = executive_records(reader.executive_data())
            if not data["daily"]:
                raise ValueError("No executive data to benchmark")
            population = len(data["daily"])
        elif page == "operations":
            data = operations_frame(reader.operations_data())
            population = len(data)
        else:
            raw = reader.transactions_data()
            data = transaction_frame(raw)
            payments = payment_frame(raw["fact_payment_events"])
            population = len(data)
        if not population:
            raise ValueError("No population to benchmark")
        load_seconds = time.perf_counter() - started
        timings = []
        for _ in range(repeats):
            started = time.perf_counter()
            if page == "executive":
                select_period(data, data["periods"][-1]["period_key"])
            else:
                field = "alert_created_date" if page == "operations" else "transaction_date"
                start, end = date_window(data[field].min(), data[field].max(), 7)
                if page == "operations":
                    selected = filtered_alerts(data, start, end, {})
                    case_frame(selected)
                else:
                    selected = filtered(data, start, end, {})
                    linked_payments(selected, payments)
            timings.append(time.perf_counter() - started)
        passed = load_seconds <= TARGETS["load_seconds"] and max(timings) <= TARGETS["in_memory_interaction_seconds"]
        report["pages"][page] = {"population": population, "load_seconds": load_seconds,
                                  "interaction_seconds": timings, "valid": passed}
        report["valid"] = report["valid"] and passed
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path(".ci-artifacts/issue99-performance.json"))
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    try:
        report = measure(GoldReader(), args.repeats)
    except (GoldConnectionError, ValueError, KeyError, TypeError):
        report = {"valid": False, "error": "local_data_unavailable_or_invalid"}
    root = Path(__file__).resolve().parents[2]
    paths = ["analytics/app.py", "analytics/executive.py", "analytics/operations.py", "analytics/transactions.py",
             "analytics/filters.py", "analytics/gold.py", "analytics/metric-contract.json", ".streamlit/config.toml",
             "scripts/analytics/benchmark_dashboard.py"]
    report["source_file_sha256"] = {p: hashlib.sha256((root / p).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in paths}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": report["valid"], "report": str(args.report)}))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
