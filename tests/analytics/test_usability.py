from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from analytics.filters import date_window
from analytics.operations import filtered_alerts, operations_frame
from test_operations import alert, bundle as operations_bundle
from test_transactions import bundle, transaction


APP = str(Path(__file__).resolve().parents[2] / "analytics/app.py")


def test_quick_windows_use_latest_loaded_date_and_include_seven_calendar_days():
    assert date_window(date(2026, 1, 1), date(2026, 3, 1), 7) == (date(2026, 2, 23), date(2026, 3, 1))
    assert date_window(date(2026, 2, 28), date(2026, 3, 1), 30) == (date(2026, 2, 28), date(2026, 3, 1))


def test_reset_restores_population_without_reading_again_or_touching_other_page():
    reader = Mock()
    reader.transactions_data.return_value = bundle([
        transaction(transaction_date="2026-01-01"), transaction("T2", transaction_date="2026-03-01", transaction_status="REVERSED")])
    st.cache_resource.clear()
    with patch("analytics.streamlit_connection.GoldReader", return_value=reader):
        app = AppTest.from_file(APP, default_timeout=15).run()
        app.radio[0].set_value("Transaction and channel analysis").run()
        app.button(key="transactions_load").click().run()
        app.session_state["operations_filter_alert_status"] = ["OPEN"]
        app.button(key="transaction_last_7").click().run()
        assert app.metric[0].value == "1"
        app.multiselect(key="transaction_filter_transaction_status").set_value(["SETTLED"]).run()
        assert not app.metric and app.info
        app.button(key="transaction_reset").click().run()
        assert not app.exception and app.metric[0].value == "2"
        assert app.session_state["operations_filter_alert_status"] == ["OPEN"]
        reader.transactions_data.assert_called_once()


def test_new_recorded_pattern_filters_preserve_unknowns_and_distinct_case_grain():
    frame = operations_frame(operations_bundle([
        alert(signal_type_code=None, risk_level="", fraud_case_id="C1", case_status="OPEN"),
        alert("A2", signal_type_code="   ", fraud_case_id="C1", case_status="OPEN"),
        alert("A3")]))
    chosen = filtered_alerts(frame, date(2026, 2, 1), date(2026, 2, 1), {"signal_type_code": ["(Unknown)"]})
    assert chosen.fraud_alert_id.tolist() == ["A1", "A2"]
    assert chosen.fraud_case_id.nunique() == 1
