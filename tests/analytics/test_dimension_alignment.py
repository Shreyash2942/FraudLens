from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

from analytics.reconcile import AlignmentError, review_dimensions, warehouse_proof, data_proof
from scripts.analytics.export_alignment_proof import export
from test_reconcile import universe
from analytics.operations import operations_frame, filtered_alerts, counted


def test_region_roles_stay_distinct_and_no_branch_never_uses_owner_region():
    _, tx, ops, _ = universe()
    tx["dim_channel"][0]["branch_id"] = "B1"
    tx["dim_branch"][0]["region_id"] = "ORIGIN"
    tx["dim_region"] = [{"region_id": "ORIGIN", "region_name": "Branch origin"}]
    ops["dim_analyst_team"][0]["region_id"] = "TEAM"
    result = review_dimensions(tx, ops)
    assert result["valid"] and result["unknown_transaction_branch_rows"] == 0
    assert result["operations_region_role"] != result["transaction_region_role"]
    tx["dim_channel"][0]["branch_id"] = None
    assert review_dimensions(tx, ops)["unknown_transaction_branch_rows"] == 2


def test_blank_classification_has_the_same_unknown_bucket_in_filters_and_visuals():
    _, _, ops, _ = universe()
    ops["alerts"][0]["alert_status"] = "   "
    frame = operations_frame(ops)
    selected = filtered_alerts(frame, frame.alert_created_date.min(), frame.alert_created_date.max(), {"alert_status": ["(Unknown)"]})
    chart = counted(frame, "alert_status", "Status").set_index("Status")["Alerts"]
    assert len(selected) == chart["(Unknown)"] == 1


def test_proof_export_normalizes_line_endings_and_omits_provider_data():
    results = {"metadata": {"invocation_id": "run", "generated_at": "2026-12-04"}, "results": [
        {"unique_id": "test.x", "status": "pass", "failures": 0, "execution_time": 1,
         "timing": [{"name": "execute", "started_at": "2026-12-04T00:00:01+00:00"}]}]}
    manifest = {"metadata": {"invocation_id": "run", "PRIVATE_CANARY": "never_export"},
                "nodes": {"model.x": {"name": "x", "resource_type": "model", "original_file_path": "models/x.sql", "raw_code": "select 1\r\n"},
                          "test.x": {"name": "other_test", "resource_type": "test"}}, "macros": {}}
    result = export(results, manifest)
    assert result["source_checksums"]["dbt/models/x.sql"] == hashlib.sha256(b"select 1").hexdigest()
    assert "PRIVATE_CANARY" not in str(result) and "never_export" not in str(result)
    manifest["metadata"]["invocation_id"] = "different"
    with pytest.raises(ValueError):
        export(results, manifest)


def current_proof():
    root = Path(__file__).resolve().parents[2]
    contract = json.loads((root / "analytics/metric-contract.json").read_text())
    paths = set(contract["model_sources"].values()) | {"dbt/tests/validation/test_dashboard_kpi_alignment.sql",
        "dbt/tests/gold/test_executive_period_reconciliation.sql", "dbt/tests/gold/test_kpi_rate_guardrails.sql",
        "dbt/models/gold/facts/fact_daily_fraud_metrics.sql"}
    source = (root / "dbt/macros/kpi_metrics.sql").read_text()
    import re
    macro = lambda name: re.search(r"{%[-]?\s*macro\s+" + name + r"\b.*?{%[-]?\s*endmacro\s*[-]?%}", source, re.S).group()
    return {"schema_version": 1, "invocation_id": "run", "matching_manifest_invocation": True, "generated_at_utc": "2026-12-04",
            "results": [{"name": name, "status": "pass", "failures": 0} for name in ("test_dashboard_kpi_alignment", "test_executive_period_reconciliation", "test_kpi_rate_guardrails")],
            "source_checksums": {path: hashlib.sha256((root / path).read_text().strip().encode()).hexdigest() for path in paths},
            "macro_sources": {name: macro(name) for name in ("fraudlens_pct", "fraudlens_safe_divide")}}


@pytest.mark.parametrize("fault", ["failed", "stale_source", "stale_macro", "empty_macro", "duplicate_result", "wrong_invocation"])
def test_stale_or_failed_warehouse_success_cannot_qualify_current_source(fault):
    proof = deepcopy(current_proof())
    assert warehouse_proof(proof)["valid"]
    if fault == "failed":
        proof["results"][0]["status"] = "fail"
    elif fault == "stale_source":
        proof["source_checksums"]["dbt/tests/validation/test_dashboard_kpi_alignment.sql"] = "0" * 64
    elif fault == "stale_macro":
        proof["macro_sources"]["fraudlens_pct"] = "changed percentage"
    elif fault == "empty_macro":
        proof["macro_sources"]["fraudlens_pct"] = ""
    elif fault == "duplicate_result":
        proof["results"].append(dict(proof["results"][0]))
    else:
        proof["matching_manifest_invocation"] = False
    with pytest.raises(AlignmentError):
        warehouse_proof(proof)


def test_changed_data_or_old_test_window_cannot_reuse_passing_sql_proof():
    before = {"valid": True, "data_fingerprint": "same", "observed_at_utc": "2026-12-04T00:00:00+00:00"}
    current = {"data_fingerprint": "same", "data_observed_at_utc": "2026-12-04T00:00:03+00:00"}
    proofs = [{"started_at_utc": "2026-12-04T00:00:01+00:00", "generated_at_utc": "2026-12-04T00:00:02+00:00"}]
    assert data_proof(before, current, proofs)["valid"]
    current["data_fingerprint"] = "changed"
    with pytest.raises(AlignmentError):
        data_proof(before, current, proofs)
    current["data_fingerprint"] = "same"
    proofs[0]["started_at_utc"] = "2026-12-03T00:00:00+00:00"
    with pytest.raises(AlignmentError):
        data_proof(before, current, proofs)
