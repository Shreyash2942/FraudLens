"""Require executed, passing tests from one dbt invocation; an empty selector is a failure."""


def require_successful_tests(results, manifest):
    invocation = results.get("metadata", {}).get("invocation_id")
    if not invocation or invocation != manifest.get("metadata", {}).get("invocation_id"):
        raise ValueError("dbt results and manifest invocation do not match")
    rows = results.get("results", [])
    if not rows or len({row["unique_id"] for row in rows}) != len(rows):
        raise ValueError("dbt validation must execute a nonempty unique set of tests")
    for row in rows:
        node = manifest.get("nodes", {}).get(row["unique_id"], {})
        if node.get("resource_type") != "test" or row.get("status") != "pass" or row.get("failures") != 0:
            raise ValueError("dbt validation contains a missing, failing, skipped, or non-test result")
