from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from analytics.executive import executive_records, select_period, ExecutiveDataError
from analytics.reconcile import review_filters
from test_reconcile import universe
from test_transactions import bundle, transaction


def test_every_observed_filter_value_and_date_boundary_preserves_grain():
    exe, tx, ops, _ = universe()
    # A linked payment's event date intentionally lies outside the transaction window.
    tx["fact_payment_events"][0]["payment_event_date"] = "2026-01-31"
    result = review_filters(exe, tx, ops)
    assert result["valid"] and result["scenario_count"] > 20
    assert result["snapshot_isolated"] and result["payment_dates_independent"]


def test_period_selection_never_accepts_a_dimension_filter_or_mutates_snapshot():
    exe, _, _, _ = universe()
    data = executive_records(exe)
    before = deepcopy(data["snapshot"])
    period, rows = select_period(data, "2026-02")
    assert len(rows) == period["observed_days"] == 1 and data["snapshot"] == before
    with pytest.raises(ExecutiveDataError):
        select_period(data, "channel=MOBILE")


def test_missing_payment_population_does_not_display_zero_risk_as_observed():
    reader = Mock()
    reader.transactions_data.return_value = bundle([transaction(payment_instruction_id="missing")])
    st.cache_resource.clear()
    with patch("analytics.streamlit_connection.GoldReader", return_value=reader):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "analytics/app.py"), default_timeout=15).run()
        app.radio[0].set_value("Transaction and channel analysis").run()
        app.button[0].click().run()
        assert not app.exception
        assert app.metric[5].value == "0"
        assert app.metric[6].value == app.metric[7].value == "Not available"
        assert app.metric[8].value == "1"
