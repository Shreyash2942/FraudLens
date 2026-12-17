import copy
import pytest
from scripts.validate_pipeline_layers import gold_models, require_reconciled


def row():
    return {"dataset": "party", "rows": 2, "distinct_keys": 2, "null_keys": 0,
            "null_audit_rows": 0, "batch_count": 1, "batch_id": "batch"}


def test_reconciled_single_batch():
    require_reconciled([row()], {"party": 2}, "batch")


@pytest.mark.parametrize("field,value", [("rows", 1), ("distinct_keys", 1), ("null_keys", 1),
                                         ("null_audit_rows", 1), ("batch_count", 2), ("batch_id", "old")])
def test_count_key_audit_and_batch_drift_fail_closed(field, value):
    value_row = copy.copy(row())
    value_row[field] = value
    with pytest.raises(ValueError):
        require_reconciled([value_row], {"party": 2}, "batch")


def test_missing_layer_relation_is_not_a_pass():
    with pytest.raises(ValueError):
        require_reconciled([], {"party": 2}, "batch")


def test_gold_inventory_includes_non_dashboard_dimensions():
    models = gold_models()
    assert "dim_reference_code" in models and "dim_customer_org_assignment" in models
    assert models["dim_reference_code"].key == "dim_reference_code_sk"


def test_failed_new_attempt_invalidates_old_accepted_report(tmp_path, monkeypatch):
    import json
    import sys
    from scripts import validate_pipeline_layers as tool
    output = tmp_path / "report.json"
    output.write_text('{"valid": true}', encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["qualification", "--batch-id", "batch", "--output", str(output)])
    def fail(_):
        raise RuntimeError("unavailable runtime")
    monkeypatch.setattr(tool, "collect", fail)
    with pytest.raises(RuntimeError):
        tool.main()
    assert json.loads(output.read_text(encoding="utf-8"))["valid"] is False
