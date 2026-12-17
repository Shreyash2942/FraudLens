"""Failure cases that must prevent a master run from publishing success."""
import copy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "airflow/dags"))
from _fraudlens_pipeline_evidence import (
    TRANSFORMATION_STAGES, VALIDATION_CHECKS, require_complete_pipeline,
)


def evidence():
    result = {stage: {"run_id": "unit__" + stage, "batch_id": "batch", "run_profile": "local",
                      "execution_date_utc": "2026-12-15T00:00:00+00:00", "run_status": "SUCCESS"}
              for stage in ("ingestion", "transformation", "validation")}
    result["ingestion"]["dataset_status"] = [
        {"dataset": "party", "batch_id": "batch", "status": "success", "executed": True, "row_count": 2}]
    result["transformation"]["stage_status"] = [
        {"stage": name, "status": "success", "exit_code": 0} for name in TRANSFORMATION_STAGES]
    result["validation"]["check_status"] = [
        {"check_name": name, "status": "success", "exit_code": 0} for name in VALIDATION_CHECKS]
    return result


def validate(data):
    require_complete_pipeline(data, run_id="unit", batch_id="batch", profile="local",
                              logical_date="2026-12-15T00:00:00+00:00", datasets=["party"])


def test_complete_matching_children_are_accepted():
    validate(evidence())


@pytest.mark.parametrize("stage", ["ingestion", "transformation", "validation"])
@pytest.mark.parametrize("field,value", [("run_id", "old"), ("batch_id", "other"),
                                         ("run_status", "FAILED"), ("run_profile", "ci"),
                                         ("execution_date_utc", "old")])
def test_unrelated_or_failed_summary_blocks_success(stage, field, value):
    data = evidence()
    data[stage][field] = value
    with pytest.raises(ValueError):
        validate(data)


@pytest.mark.parametrize("stage,field", [("ingestion", "dataset_status"),
                                       ("transformation", "stage_status"), ("validation", "check_status")])
def test_missing_or_duplicate_execution_evidence_blocks_success(stage, field):
    data = evidence()
    data[stage][field].pop()
    with pytest.raises(ValueError):
        validate(data)
    data = evidence()
    data[stage][field].append(copy.deepcopy(data[stage][field][0]))
    with pytest.raises(ValueError):
        validate(data)


@pytest.mark.parametrize("field,value", [("executed", False), ("row_count", 0),
                                         ("status", "dry_run"), ("batch_id", "other")])
def test_scaffold_or_unverified_load_does_not_qualify(field, value):
    data = evidence()
    data["ingestion"]["dataset_status"][0][field] = value
    with pytest.raises(ValueError):
        validate(data)


@pytest.mark.parametrize("field,value", [("dag_id", "other"), ("run_id", "other"),
                                         ("logical_date", "other"), ("conf", {"batch_id": "other"})])
def test_parent_retry_cannot_reconnect_to_a_different_child(field, value):
    from _fraudlens_pipeline_evidence import require_matching_child
    expected = {"dag_id": "child", "run_id": "unit__ingestion", "logical_date": "date",
                "conf": {"batch_id": "batch", "threads": "1"}}
    require_matching_child(expected.copy(), **expected)
    wrong = expected.copy()
    wrong[field] = value
    with pytest.raises(ValueError):
        require_matching_child(wrong, **expected)


@pytest.mark.parametrize("profile,minutes", [("local", 120), ("ci", 20)])
def test_longer_validation_window_is_limited_to_local_runtime(profile, minutes):
    from _fraudlens_orchestration_common import runtime_policy_map
    assert runtime_policy_map(profile)["validation_gate"]["execution_timeout_minutes"] == minutes
