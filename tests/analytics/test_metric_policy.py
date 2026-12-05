import pytest

from analytics.metric_policy import audit_source, validate


def test_current_publication_contract_and_reachable_app_are_aligned():
    report = validate()
    assert report["valid"], report["errors"]
    assert report["files_checked"] >= 8


@pytest.mark.parametrize("source", ["rate = alerts / transactions", "rate = values.div(total)",
                                    "rate = source.clip(0, 100)", "rate = values.mean()", "rate = values * 100",
                                    "share = values.value_counts(normalize=True)", "x = row['total_loss_amount']"])
def test_duplicate_or_blocked_metric_logic_fails_guard(source):
    assert audit_source(source, "analytics/future_page.py", {"total_loss_amount"})


def test_source_passthrough_and_additive_counts_are_allowed():
    source = "rate = row['alert_rate_pct']\ncount = len(rows)\ncounts = values.value_counts()\ncoverage = values.notna().sum()"
    assert not audit_source(source, "analytics/future_page.py", set())
