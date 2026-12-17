"""Read-only local warehouse reconciliation; export counts and checks, never business rows."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "warehouse/snowflake-warehouse-setup/scripts"))

from analytics.models import load_models
from synthetic_generator.contracts import DATASET_ORDER, PRIMARY_KEYS
from run_local_ingestion import SAFE_BATCH, connect, execute


def gold_models():
    """Include every governed Gold model, including dimensions outside the BI allowlist."""
    registry = load_models()
    models = {}
    for path in sorted((ROOT / "dbt/models/gold").rglob("*.yml")):
        for model in yaml.safe_load(path.read_text(encoding="utf-8")).get("models", []):
            name = model["name"]
            source, = (ROOT / "dbt/models/gold").rglob(name + ".sql")
            alias = re.search(r"alias=['\"]([a-z_]+)['\"]", source.read_text(encoding="utf-8")).group(1)
            keys = [column["name"] for column in model.get("columns", [])
                    if any(test == "unique" or isinstance(test, dict) and "unique" in test
                           for test in column.get("data_tests", []))]
            if not keys:
                raise ValueError("Gold model lacks a governed unique grain")
            models[name] = SimpleNamespace(alias=alias, key=keys[0],
                                           required=name in registry and registry[name].required)
    if set(models) != {p.stem for p in (ROOT / "dbt/models/gold").rglob("*.sql")}:
        raise ValueError("Gold metadata does not cover all SQL models")
    return models


def require_reconciled(rows, expected, batch_id):
    """Exact single-batch fixture counts and keys must survive each dataset layer."""
    if len(rows) != len(expected) or {r["dataset"] for r in rows} != set(expected):
        raise ValueError("Incomplete layer coverage")
    for row in rows:
        if (row["rows"] != expected[row["dataset"]] or row["distinct_keys"] != row["rows"]
                or row["null_keys"] != 0 or row["null_audit_rows"] != 0
                or row["batch_count"] != 1 or row["batch_id"] != batch_id):
            raise ValueError("Layer count, key, audit, or batch reconciliation failed")


def relation_summary(cursor, relation, key, audit):
    if not re.fullmatch(r"[a-z_]+\.[a-z_]+", relation):
        raise ValueError("Ungoverned relation")
    keys = [key] if isinstance(key, str) else key
    if not all(re.fullmatch(r"[a-z][a-z0-9_]{0,127}", name) for name in keys + audit):
        raise ValueError("Ungoverned column identifier")
    key_sql = ",".join("`" + k + "`" for k in keys)
    missing_key = " OR ".join("`" + k + "` IS NULL" for k in keys)
    missing_audit = " OR ".join("`" + k + "` IS NULL" for k in audit)
    execute(cursor, f"SELECT count(*),count(distinct {key_sql}),"
            f"coalesce(sum(case when {missing_key} then 1 else 0 end),0),"
            f"coalesce(sum(case when {missing_audit} then 1 else 0 end),0),"
            f"count(distinct ingestion_batch_id),min(ingestion_batch_id) FROM {relation}")
    values = cursor.fetchone()
    return dict(zip(("rows", "distinct_keys", "null_keys", "null_audit_rows", "batch_count", "batch_id"), values))


def collect(batch_id):
    if not SAFE_BATCH.fullmatch(batch_id):
        raise ValueError("Invalid batch ID")
    manifest = json.loads((ROOT / "data/batches" / batch_id / "control/manifest.json").read_text(encoding="utf-8"))
    expected = {name: manifest["datasets"][name]["row_count"] for name in DATASET_ORDER}
    report = {"schema_version": 1, "batch_id": batch_id, "scope": "local_single_batch_reconciliation",
              "layers": {}, "valid": False, "read_started_at_utc": datetime.now(timezone.utc).isoformat()}
    connection = connect()
    cursor = connection.cursor()
    try:
        # Bound the small synthetic audit to this client session; do not change shared server settings.
        execute(cursor, "SET hive.execution.engine=mr")
        execute(cursor, "SET mapreduce.framework.name=local")
        execute(cursor, "SET hive.exec.mode.local.auto=true")
        for layer, prefix, audit in (
            ("raw_bronze", "bronze.bronze_", ["ingestion_batch_id", "source_file_name", "ingested_at_utc"]),
            ("bronze", "bronze.bronze_stg_", ["ingestion_batch_id", "source_file_name", "ingested_at_utc", "lineage_run_id", "pipeline_processed_at_utc"]),
            ("silver", "silver.silver_", ["ingestion_batch_id", "source_file_name", "ingested_at_utc", "lineage_run_id", "pipeline_processed_at_utc"]),
        ):
            rows = []
            for dataset in DATASET_ORDER:
                key = PRIMARY_KEYS[dataset] or ["code_set_name", "code_value"]
                print(json.dumps({"checking_relation": prefix + dataset}), file=sys.stderr, flush=True)
                row = relation_summary(cursor, prefix + dataset, key, audit)
                rows.append(dict(dataset=dataset, relation=prefix + dataset, expected_rows=expected[dataset], **row))
            require_reconciled(rows, expected, batch_id)
            report["layers"][layer] = rows
            print(json.dumps({"validated_layer": layer, "relations": len(rows)}), file=sys.stderr, flush=True)
        gold = []
        for name, model in gold_models().items():
            print(json.dumps({"checking_relation": "gold." + model.alias}), file=sys.stderr, flush=True)
            row = relation_summary(cursor, "gold." + model.alias, model.key,
                                   ["ingestion_batch_id", "source_file_name", "ingested_at_utc", "lineage_run_id", "pipeline_processed_at_utc"])
            if (row["distinct_keys"] != row["rows"] or row["null_keys"] or row["null_audit_rows"]
                    or (row["rows"] and (row["batch_count"] != 1 or row["batch_id"] != batch_id))
                    or (model.required and not row["rows"])):
                raise ValueError("Gold key, audit, batch, or required-relation check failed")
            gold.append(dict(model=name, relation="gold." + model.alias, **row))
        by_name = {r["model"]: r for r in gold}
        for model, dataset in (("fact_transactions", "payment_transaction"),
                               ("fact_payment_events", "payment_instruction"), ("fact_fraud_alerts", "fraud_alert")):
            if by_name[model]["rows"] != expected[dataset]:
                raise ValueError("Gold fact grain differs from the intended source batch")
        report["layers"]["gold"] = gold
        report["valid"] = True
        report["read_ended_at_utc"] = datetime.now(timezone.utc).isoformat()
    finally:
        cursor.close()
        connection.close()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"valid": False, "status": "not_qualified"}) + "\n", encoding="utf-8")
    report = collect(args.batch_id)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": report["valid"], "relations": sum(map(len, report["layers"].values()))}))


if __name__ == "__main__":
    main()
