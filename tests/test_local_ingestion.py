import csv
import json
from pathlib import Path
import sys
from unittest.mock import Mock, patch

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "warehouse/snowflake-warehouse-setup/scripts"
sys.path.insert(0, str(SCRIPTS))
import run_local_ingestion as ingestion
from run_local_hive_bronze_check import _hive_cast_expr, _build_sql


def batch(root, count=2):
    directory = root / "data/batches/unit"
    source = directory / "landing/csv/party.csv"
    source.parent.mkdir(parents=True)
    fields = [column.lower() for column in ingestion.table_data_columns("party")]
    with source.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        writer.writerows([[str(index)] * len(fields) for index in range(2)])
    control = directory / "control"
    control.mkdir()
    (control / "manifest.json").write_text(json.dumps({"datasets": {"party": {"row_count": count}}}))
    return source


def test_source_count_is_checked_against_manifest_before_any_write(tmp_path):
    source = batch(tmp_path)
    actual, count, digest = ingestion.source_contract("unit", "party", tmp_path)
    assert actual == source and count == 2 and len(digest) == 64
    manifest = tmp_path / "data/batches/unit/control/manifest.json"
    manifest.write_text(json.dumps({"datasets": {"party": {"row_count": 3}}}))
    with pytest.raises(ValueError):
        ingestion.source_contract("unit", "party", tmp_path)


@pytest.mark.parametrize("batch_id", ["../other", "/tmp/other", "unit';drop", "", "x" * 129])
def test_invalid_batch_cannot_select_or_overwrite_a_relation(batch_id, tmp_path):
    with pytest.raises(ValueError):
        ingestion.source_contract(batch_id, "party", tmp_path)


def test_changed_csv_header_is_rejected(tmp_path):
    source = batch(tmp_path)
    source.write_text("unexpected\nrow\n", encoding="utf-8")
    with pytest.raises(ValueError):
        ingestion.source_contract("unit", "party", tmp_path)


@pytest.mark.parametrize("persisted", [(1, 1, "unit"), (2, 2, "unit"), (2, 1, "other")])
def test_success_exit_is_insufficient_when_persisted_count_or_batch_is_wrong(persisted, tmp_path):
    source = batch(tmp_path)
    cursor = Mock()
    cursor.poll.return_value.operationState = 2
    cursor.fetchone.return_value = persisted
    connection = Mock()
    connection.cursor.return_value = cursor
    with patch.object(ingestion, "source_contract", return_value=(source, 2, "a" * 64)), patch.object(
            ingestion, "connect", return_value=connection), patch.object(ingestion.subprocess, "run"):
        with pytest.raises(RuntimeError):
            ingestion.load("unit", "party")
    cursor.close.assert_called_once()
    connection.close.assert_called_once()


def test_csv_header_is_not_loaded_as_a_business_record():
    ddl, _, _, _ = _build_sql("party", "unit", "/fraudlens/ingestion/unit", "bronze")
    assert "skip.header.line.count'='1" in ddl
    expression = _hive_cast_expr("customer_since_at")
    assert "regexp_replace" in expression and "[+]00:00" in expression
