import copy

import pytest

from scripts.validate_dbt_execution import require_successful_tests


def pair():
    return ({"metadata": {"invocation_id": "unit"},
             "results": [{"unique_id": "test.one", "status": "pass", "failures": 0}]},
            {"metadata": {"invocation_id": "unit"}, "nodes": {"test.one": {"resource_type": "test"}}})


def test_passing_executed_tests_are_required():
    require_successful_tests(*pair())


@pytest.mark.parametrize("status", ["error", "fail", "warn", "skipped", "success"])
def test_nonpassing_tests_block_the_gate(status):
    results, manifest = pair()
    results["results"][0]["status"] = status
    with pytest.raises(ValueError):
        require_successful_tests(results, manifest)


def test_empty_selection_cannot_pass():
    results, manifest = pair()
    results["results"] = []
    with pytest.raises(ValueError):
        require_successful_tests(results, manifest)


def test_unrelated_invocation_cannot_pass():
    results, manifest = pair()
    manifest["metadata"]["invocation_id"] = "other"
    with pytest.raises(ValueError):
        require_successful_tests(results, manifest)


def test_duplicate_execution_result_cannot_substitute_for_a_test():
    results, manifest = pair()
    results["results"].append(copy.deepcopy(results["results"][0]))
    with pytest.raises(ValueError):
        require_successful_tests(results, manifest)
