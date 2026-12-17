import copy

import pytest

from scripts.export_pipeline_run import require_ordered_flow


def flow():
    runs = {}
    for stage, start, end in (("pipeline", "00", "09"), ("ingestion", "01", "03"),
                              ("transformation", "04", "06"), ("validation", "07", "08")):
        runs[stage] = {"run_id": "unit" if stage == "pipeline" else "unit__" + stage,
                       "logical_date": "date", "batch_id": "batch", "profile": "local", "state": "success",
                       "started_at_utc": start, "ended_at_utc": end, "tasks": [{"state": "success"}]}
    return runs


def test_complete_serial_children_are_accepted():
    require_ordered_flow(flow(), "unit", "batch")


def test_recovery_preserves_initial_window_for_completed_children():
    runs = flow()
    runs["pipeline"]["initial_started_at_utc"] = runs["pipeline"]["started_at_utc"]
    runs["pipeline"]["started_at_utc"] = "06"
    require_ordered_flow(runs, "unit", "batch")


def test_recovery_cannot_invent_a_later_initial_start():
    runs = flow()
    runs["pipeline"]["initial_started_at_utc"] = "02"
    with pytest.raises(ValueError):
        require_ordered_flow(runs, "unit", "batch")


@pytest.mark.parametrize("stage,field,value", [
    ("transformation", "started_at_utc", "02"), ("validation", "state", "failed"),
    ("ingestion", "run_id", "old"), ("validation", "logical_date", "other"),
    ("pipeline", "ended_at_utc", "05"), ("ingestion", "batch_id", "old"),
])
def test_wrong_identity_or_premature_promotion_blocks_acceptance(stage, field, value):
    runs = copy.deepcopy(flow())
    runs[stage][field] = value
    with pytest.raises(ValueError):
        require_ordered_flow(runs, "unit", "batch")


def test_green_dag_label_cannot_hide_unfinished_task():
    runs = flow()
    runs["validation"]["tasks"][0]["state"] = "upstream_failed"
    with pytest.raises(ValueError):
        require_ordered_flow(runs, "unit", "batch")


def test_failed_new_attempt_invalidates_old_accepted_report(tmp_path, monkeypatch):
    import json
    import sys
    from scripts import export_pipeline_run as tool
    output = tmp_path / "report.json"
    output.write_text('{"valid": true}', encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["qualification", "--run-id", "batch", "--output", str(output)])
    def fail(_):
        raise RuntimeError("unavailable runtime")
    monkeypatch.setattr(tool, "collect", fail)
    with pytest.raises(RuntimeError):
        tool.main()
    assert json.loads(output.read_text(encoding="utf-8"))["valid"] is False
