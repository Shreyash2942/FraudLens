"""Execute a governed local Hive Bronze load and fail unless its batch/count is verified."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
import traceback

from _dataset_layout import DATASET_ORDER, table_data_columns
from run_local_hive_bronze_check import _build_sql


ROOT = Path(__file__).resolve().parents[3]
SAFE_BATCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}\Z")


def source_contract(batch_id: str, dataset: str, root: Path = ROOT) -> tuple[Path, int, str]:
    if not SAFE_BATCH.fullmatch(batch_id) or dataset not in DATASET_ORDER:
        raise ValueError("Invalid governed batch or dataset")
    batch = root / "data/batches" / batch_id
    source = batch / "landing/csv" / (dataset + ".csv")
    manifest = json.loads((batch / "control/manifest.json").read_text(encoding="utf-8"))
    with source.open(encoding="utf-8", newline="") as handle:
        rows = csv.reader(handle)
        if next(rows, []) != [column.lower() for column in table_data_columns(dataset)]:
            raise ValueError("CSV header differs from the governed field order")
        count = 0
        for row in rows:
            if len(row) != len(table_data_columns(dataset)) or any("\n" in cell or "\r" in cell for cell in row):
                raise ValueError("CSV record cannot be represented by the local Hive CSV reader")
            count += 1
    expected = manifest["datasets"][dataset]["row_count"]
    if type(expected) is not int or count != expected or count == 0:
        raise ValueError("CSV count differs from its nonempty batch manifest")
    return source, count, hashlib.sha256(source.read_bytes()).hexdigest()


def connect():
    from pyhive import hive
    from thrift.transport.TSocket import TSocket
    from thrift_sasl import TSaslClientTransport
    sock = TSocket("127.0.0.1", 10000)
    sock.setTimeout(300000)
    transport = TSaslClientTransport(
        lambda: hive.get_installed_sasl(host="127.0.0.1", sasl_auth="PLAIN", service="hive",
                                       username="datalab", password="x"), "PLAIN", sock)
    try:
        return hive.Connection(thrift_transport=transport, username="datalab", database="default",
                               configuration={"hive.query.timeout.seconds": "240"})
    except Exception:
        transport.close()
        raise


def execute(cursor, statement: str):
    cursor.execute(statement, async_=True)
    deadline = time.monotonic() + 240
    while True:
        status = cursor.poll()
        state = status.operationState
        if state == 2:
            return
        if state not in (0, 1, 7):
            raise RuntimeError("Hive ingestion statement failed: " + str(getattr(status, "errorMessage", "unknown")))
        if time.monotonic() >= deadline:
            cursor.cancel()
            raise TimeoutError("Hive ingestion statement exceeded its deadline")
        time.sleep(0.2)


def load(batch_id: str, dataset: str) -> dict:
    source, expected, digest = source_contract(batch_id, dataset)
    stage = f"/fraudlens/ingestion/{batch_id}/{dataset}/{digest}/input"
    subprocess.run(["hdfs", "dfs", "-mkdir", "-p", stage], check=True, capture_output=True)
    subprocess.run(["hdfs", "dfs", "-put", "-f", str(source), stage + "/part-00000.csv"], check=True, capture_output=True)
    ddl, dml, _, _ = _build_sql(dataset, batch_id, stage, "bronze")
    connection = cursor = None
    try:
        connection = connect()
        cursor = connection.cursor()
        # These are fixed generated statements with governed identifiers and a validated batch ID.
        for script in (ddl, dml):
            for statement in script.split(";"):
                if statement.strip():
                    execute(cursor, statement)
        execute(cursor, f"SELECT count(*), count(distinct ingestion_batch_id), min(ingestion_batch_id) FROM bronze.bronze_{dataset}")
        result = cursor.fetchone()
        if result != (expected, 1, batch_id):
            raise RuntimeError("Persisted Bronze batch/count differs from the source manifest")
    finally:
        for resource in (cursor, connection):
            if resource is not None:
                resource.close()
    return {"status": "success", "executed": True, "dataset": dataset, "batch_id": batch_id,
            "row_count": expected, "source_sha256": digest, "relation": "bronze.bronze_" + dataset}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--dataset", required=True, choices=DATASET_ORDER)
    args = parser.parse_args()
    try:
        report = load(args.batch_id, args.dataset)
    except Exception as exc:
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            import sys
            print(exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else exc.stderr, file=sys.stderr)
        traceback.print_exc()  # Private Airflow stderr; public evidence is exported separately.
        print(json.dumps({"status": "failed", "executed": False, "dataset": args.dataset,
                          "error": "local_ingestion_failed; inspect private runtime logs"}))
        return 1
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
