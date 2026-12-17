import copy

import pytest

from scripts.verify_dbt_gate import verify_required_tests


def inputs():
    preflight = {"metadata": {"generated_at": "2026-12-17T00:00:00Z"}, "nodes": {
        "test.one": {"resource_type": "test", "raw_code": "select 1 where false", "config": {"severity": "error"}}}}
    pairs = []
    for index in range(3):
        manifest = copy.deepcopy(preflight)
        manifest["metadata"]["invocation_id"] = str(index)
        results = {"metadata": {"invocation_id": str(index), "generated_at": "2026-12-17T00:01:00Z"},
                   "results": [{"unique_id": "test.one", "status": "pass", "failures": 0}]}
        pairs.append((results, manifest))
    return ["test.one"], preflight, pairs


def test_named_gate_requires_actual_passing_layer_execution():
    result = verify_required_tests(*inputs())
    assert result["valid"] and result["selected_test_count"] == 1


@pytest.mark.parametrize("mutation", ["empty", "missing", "failure", "different_source", "severity", "stale", "invocation", "incomplete"])
def test_reused_gate_rejects_unqualified_evidence(mutation):
    required, preflight, pairs = inputs()
    if mutation == "empty":
        required = []
    elif mutation == "missing":
        required = ["test.unexecuted"]
    elif mutation == "failure":
        pairs[0][0]["results"][0]["status"] = "fail"
    elif mutation == "different_source":
        pairs[0][1]["nodes"]["test.one"]["raw_code"] = "different SQL"
    elif mutation == "severity":
        pairs[0][1]["nodes"]["test.one"]["config"]["severity"] = "warn"
    elif mutation == "stale":
        pairs[0][0]["metadata"]["generated_at"] = "2026-12-16T23:00:00Z"
    elif mutation == "invocation":
        pairs[0][1]["metadata"]["invocation_id"] = "other"
    else:
        pairs.pop()
    with pytest.raises(ValueError):
        verify_required_tests(required, preflight, pairs)


def test_known_but_unexecuted_test_cannot_be_accepted():
    required, preflight, pairs = inputs()
    missing = {"resource_type": "test", "raw_code": "select 2 where false", "config": {"severity": "error"}}
    preflight["nodes"]["test.two"] = copy.deepcopy(missing)
    for _, manifest in pairs:
        manifest["nodes"]["test.two"] = copy.deepcopy(missing)
    with pytest.raises(ValueError, match="actual passing execution"):
        verify_required_tests(["test.two"], preflight, pairs)


def test_one_invocation_cannot_impersonate_two_layers():
    required, preflight, pairs = inputs()
    pairs[1][0]["metadata"]["invocation_id"] = pairs[0][0]["metadata"]["invocation_id"]
    pairs[1][1]["metadata"]["invocation_id"] = pairs[0][0]["metadata"]["invocation_id"]
    with pytest.raises(ValueError, match="actual passing execution"):
        verify_required_tests(required, preflight, pairs)


def test_project_macro_changes_invalidate_cached_test_evidence():
    required, preflight, pairs = inputs()
    macro = {"package_name": "fraudlens", "macro_sql": "original macro"}
    preflight["macros"] = {"macro.fraudlens.rule": copy.deepcopy(macro)}
    for _, manifest in pairs:
        manifest["macros"] = {"macro.fraudlens.rule": copy.deepcopy(macro)}
    pairs[0][1]["macros"]["macro.fraudlens.rule"]["macro_sql"] = "changed macro"
    with pytest.raises(ValueError, match="different model, test, macro"):
        verify_required_tests(required, preflight, pairs)
