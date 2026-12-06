from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from analytics.filters import date_window
from analytics.operations import filtered_alerts, operations_frame
from test_operations import alert, bundle as operations_bundle
from test_transactions import bundle, transaction
from test_reconcile import universe
from scripts.analytics.benchmark_dashboard import measure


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


def test_repeated_benchmark_interactions_do_not_reread_the_warehouse():
    executive, transactions, operations, _ = universe()
    reader = Mock()
    reader.executive_data.return_value = executive
    reader.transactions_data.return_value = transactions
    reader.operations_data.return_value = operations
    report = measure(reader, repeats=5)
    assert report["valid"] and not report["warehouse_writes"]
    for method in (reader.executive_data, reader.transactions_data, reader.operations_data):
        method.assert_called_once()
    reader.operations_data.return_value = operations_bundle([])
    with pytest.raises(ValueError):
        measure(reader)


@pytest.mark.parametrize("repeats", [0, 6, True])
def test_benchmark_rejects_unbounded_or_invalid_repetition_before_any_read(repeats):
    reader = Mock()
    with pytest.raises(ValueError):
        measure(reader, repeats)
    assert not reader.mock_calls


def test_payment_preparation_is_reused_by_filter_interactions():
    from analytics.transactions import payment_frame
    reader = Mock()
    reader.transactions_data.return_value = bundle()
    st.cache_resource.clear()
    with patch("analytics.streamlit_connection.GoldReader", return_value=reader), patch(
            "analytics.transactions.payment_frame", wraps=payment_frame) as prepare:
        app = AppTest.from_file(APP, default_timeout=15).run()
        app.radio[0].set_value("Transaction and channel analysis").run()
        app.button(key="transactions_load").click().run()
        count = prepare.call_count
        app.multiselect(key="transaction_filter_transaction_status").set_value(["REVERSED"]).run()
        assert prepare.call_count == count and app.metric[0].value == "1"
        reader.transactions_data.assert_called_once()
