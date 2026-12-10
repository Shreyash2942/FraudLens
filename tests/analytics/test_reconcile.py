from copy import deepcopy
from unittest.mock import Mock

import pytest

from analytics.gold import GoldConnectionError
from analytics.reconcile import AlignmentError, reconcile_counts, validate

# Reuse input builders, not production calculations, for a coherent tiny source universe.
from test_executive import bundle as executive_fixture
from test_operations import bundle as operations_fixture
from test_transactions import bundle as transactions_fixture


def universe():
    tx = transactions_fixture()
    for row in tx["fact_transactions"]:
        row["transaction_currency_code"] = "USD"
    tx["fact_payment_events"][0]["payment_event_date"] = "2026-02-01"
    ops = operations_fixture()
    for row in ops["alerts"]:
        row.update(is_high_severity_alert=True, payment_instruction_id="P1")
    exe = executive_fixture()
    row = exe["daily"][0]
    row.update(metric_date="2026-02-01", total_transactions=2, total_fraud_alerts=2,
               high_severity_alert_count=2, alerts_with_cases_count=0, alert_rate_pct=100)
    for period in exe["periods"]:
        period.update(period_start="2026-02-01", period_end="2026-02-01", total_transactions=2,
                      total_fraud_alerts=2, high_severity_alert_count=2, alerts_with_cases_count=0,
                      alert_rate_pct=100, high_severity_alert_rate_pct=100, fraud_case_open_rate_pct=0)
        if period["period_key"] != "ALL":
            period["period_key"] = "2026-02"
    exe["snapshot"][0].update(total_payment_events=1, total_fraud_alerts=2, open_alert_count=1,
                              high_risk_payment_event_count=1, high_risk_payment_event_rate_pct=100,
                              open_alert_backlog_rate_pct=50)
    daily = [{"metric_date": "2026-02-01", "total_transactions": 2, "total_fraud_alerts": 2,
              "high_severity_alert_count": 2, "alerts_with_cases_count": 0,
              "reversed_transaction_count": 1, "cross_border_transaction_count": 0}]
    return exe, tx, ops, daily


def test_all_published_count_populations_reconcile_without_a_python_ratio():
    result = reconcile_counts(*universe())
    assert result["valid"] and result["counts"]["transactions"] == 2
    assert result["snapshot_counts"]["total_payment_events"] == 1  # Two transactions share this instruction.
    assert result["snapshot_counts"]["total_fraud_alerts"] == 2


@pytest.mark.parametrize("fault", ["daily_count", "date_coverage", "snapshot", "duplicate_alert", "orphan_alert"])
def test_inconsistent_source_data_fails_qualification(fault):
    exe, tx, ops, daily = deepcopy(universe())
    if fault == "daily_count":
        daily[0]["high_severity_alert_count"] = 99
    elif fault == "date_coverage":
        daily.clear()
    elif fault == "snapshot":
        exe["snapshot"][0]["open_alert_count"] = 0
    elif fault == "duplicate_alert":
        ops["alerts"][1]["fraud_alert_id"] = ops["alerts"][0]["fraud_alert_id"]
    else:
        ops["alerts"][0]["payment_instruction_id"] = "orphan"
    with pytest.raises(AlignmentError):
        reconcile_counts(exe, tx, ops, daily)


def test_provider_failures_do_not_leak_or_become_passing_reports():
    reader = Mock()
    reader.transactions_data.side_effect = GoldConnectionError("PRIVATE_CANARY")
    result = validate(reader)
    assert not result["valid"] and "PRIVATE_CANARY" not in str(result)
