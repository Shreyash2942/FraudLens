from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from analytics.gold import GoldConnectionError
from analytics.operations import OperationsDataError, alert_frame, counted


def alert(identifier="A1", **change):
    return {"fraud_alert_id": identifier, "alert_created_date": "2026-02-01", "alert_status": "TRIAGED",
            "alert_severity": "HIGH", "queue_code": "REVIEW", "fraud_case_id": None, "case_status": None,
            "case_priority_code": None, "case_type_code": None, "case_opened_at": None, "case_closed_at": None,
            "decision_count": 0, "disposition_count": 0, "latest_decided_at": None, "is_sla_breached": None,
            "signal_type_code": "BURST_VELOCITY", "risk_level": "HIGH", "alert_type_code": "PAYMENT",
            "alert_source_code": "RULE_ENGINE", **change}


@pytest.mark.parametrize("rows", [[alert(), alert()], [alert(None)], [alert(alert_created_date="bad")],
                                 [alert(alert_status=3)]])
def test_bad_grain_dates_and_classifications_are_rejected(rows):
    with pytest.raises(OperationsDataError):
        alert_frame(rows)


def test_volume_breakdowns_preserve_unknown_and_all_alerts():
    frame = alert_frame([alert(), alert("A2", alert_severity=None), alert("A3", alert_severity="")])
    result = counted(frame, "alert_severity", "Severity").set_index("Severity")["Alerts"].to_dict()
    assert result == {"(Unknown)": 2, "HIGH": 1}
    assert frame["fraud_alert_id"].nunique() == sum(result.values())


def test_live_load_is_explicit_and_failed_refresh_clears_prior_cards():
    reader = Mock()
    reader.operations_alerts.return_value = [alert(), alert("A2")]
    st.cache_resource.clear()
    with patch("analytics.streamlit_connection.GoldReader", return_value=reader):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "analytics/app.py"), default_timeout=15).run()
        app.radio[0].set_value("Fraud operations").run()
        reader.operations_alerts.assert_not_called()
        app.button[0].click().run()
        assert not app.exception and app.metric[0].value == "2"
        reader.operations_alerts.side_effect = GoldConnectionError("PRIVATE_CANARY")
        app.button[0].click().run()
        assert app.error and not app.metric and "PRIVATE_CANARY" not in app.error[0].value


def test_cases_are_deduplicated_and_conflicts_block_dashboard():
    from analytics.operations import case_frame
    row = alert(fraud_case_id="C1", case_status="CLOSED", decision_count=2, disposition_count=1)
    frame = alert_frame([row, {**row, "fraud_alert_id": "A2"}])
    assert len(case_frame(frame)) == 1
    assert case_frame(frame)["decision_count"].sum() == 2
    with pytest.raises(OperationsDataError):
        alert_frame([row, {**row, "fraud_alert_id": "A2", "case_status": "OPEN"}])


@pytest.mark.parametrize("change", [{"decision_count": 1.5}, {"disposition_count": -1},
                                   {"case_closed_at": "bad"}, {"is_sla_breached": "False"},
                                   {"case_status": "CLOSED"}])
def test_invalid_case_context_and_nullable_flags_are_rejected(change):
    with pytest.raises(OperationsDataError):
        alert_frame([alert(**change)])


def test_pattern_breakdowns_preserve_alert_grain_and_unknown_coverage():
    from analytics.operations import pattern_matrix
    frame = alert_frame([alert(), alert("A2", signal_type_code=None, risk_level=None),
                         alert("A3", alert_severity=None)])
    assert counted(frame, "signal_type_code", "Signal")["Alerts"].sum() == 3
    matrix = pattern_matrix(frame)
    assert matrix.to_numpy().sum() == 3
    assert matrix.loc["(Unknown)", "HIGH"] == 1
    assert matrix.loc["HIGH", "(Unknown)"] == 1
