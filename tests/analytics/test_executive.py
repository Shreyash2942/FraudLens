from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from analytics.executive import ExecutiveDataError, daily_records, trend_frame, executive_records


def daily(day="2026-01-01", transactions=100, alerts=5, rate="5"):
    return {"metric_date": day, "total_transactions": transactions, "total_fraud_alerts": alerts,
            "high_severity_alert_count": 2, "alerts_with_cases_count": 1, "alert_rate_pct": Decimal(rate),
            "pipeline_run_id": "daily-build"}


def bundle():
    row = daily(rate="150")
    period = {**row, "period_start": row["metric_date"], "period_end": row["metric_date"],
              "observed_days": 1, "high_severity_alert_rate_pct": 40, "fraud_case_open_rate_pct": 20,
              "daily_pipeline_run_id": "daily-build", "pipeline_run_id": "period-build"}
    return {"daily": [row], "periods": [{**period, "period_key": key} for key in ("ALL", "2026-01")],
            "snapshot": [{"snapshot_at_utc": "2026-02-01 12:00:00", "total_payment_events": 100,
                          "total_fraud_alerts": 5, "open_alert_count": 2, "high_risk_payment_event_count": 10,
                          "high_risk_payment_event_rate_pct": 10, "open_alert_backlog_rate_pct": 40,
                          "open_case_backlog_rate_pct": 0}]}


def test_rate_is_source_defined_and_not_clamped_or_recomputed():
    result = daily_records([daily(rate="150")])
    assert result[0]["alert_rate_pct"] == 150  # No BI recomputation, even when fixture counts differ.
    assert result[0]["metric_date"] == date(2026, 1, 1)


@pytest.mark.parametrize("change", [{"alert_rate_pct": None}, {"alert_rate_pct": "NaN"}, {"total_transactions": -1}, {"total_transactions": 1.5}, {"metric_date": "bad"}])
def test_invalid_data_does_not_become_a_zero_metric(change):
    with pytest.raises(ExecutiveDataError):
        daily_records([{**daily(), **change}])


def test_duplicate_daily_grain_is_rejected():
    with pytest.raises(ExecutiveDataError):
        daily_records([daily(), daily()])


def test_trends_preserve_source_counts_and_missing_days():
    frame = trend_frame(daily_records([daily(), daily("2026-01-03", 0, 7, "0")]))
    assert frame["total_transactions"].tolist()[0] == 100
    assert frame["total_fraud_alerts"].tolist()[2] == 7
    assert frame.iloc[1].isna().all()


def test_executive_loads_source_rate_and_clears_failed_refresh():
    from analytics.gold import GoldConnectionError
    reader = Mock()
    reader.executive_data.return_value = bundle()
    st.cache_resource.clear()
    with patch("analytics.streamlit_connection.GoldReader", return_value=reader):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "analytics/app.py"), default_timeout=15).run()
        reader.executive_data.assert_not_called()
        app.button[0].click().run()
        assert not app.exception and app.metric[0].value == "150.00%"
        reader.executive_data.side_effect = GoldConnectionError("PRIVATE_CANARY")
        app.button[0].click().run()
        assert app.error and not app.metric
        assert "PRIVATE_CANARY" not in app.error[0].value


@pytest.mark.parametrize("fault", ["missing_period", "stale_period", "count_mismatch", "duplicate_snapshot"])
def test_bundle_rejects_inconsistent_coverage_or_build(fault):
    data = bundle()
    if fault == "missing_period":
        data["periods"].pop()
    elif fault == "stale_period":
        data["periods"][0]["daily_pipeline_run_id"] = "old-build"
    elif fault == "count_mismatch":
        data["periods"][0]["total_transactions"] = 99
    else:
        data["snapshot"] *= 2
    with pytest.raises(ExecutiveDataError):
        executive_records(data)


@pytest.mark.parametrize("empty", [True, False])
def test_dashboard_distinguishes_missing_data_and_zero_denominator(empty):
    data = bundle()
    if empty:
        data = {"daily": [], "periods": [], "snapshot": []}
    else:
        for row in data["daily"] + data["periods"]:
            row["total_transactions"] = 0
            row["alert_rate_pct"] = 0
    reader = Mock()
    reader.executive_data.return_value = data
    st.cache_resource.clear()
    with patch("analytics.streamlit_connection.GoldReader", return_value=reader):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "analytics/app.py"), default_timeout=15).run()
        app.button[0].click().run()
        assert not app.exception
        if empty:
            assert not app.metric and "not a measured zero" in app.info[0].value
        else:
            assert app.metric[0].value == "Not applicable"
            app.selectbox[0].select("2026-01").run()
            assert not app.exception and app.metric[0].value == "Not applicable"
