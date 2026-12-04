from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from analytics.gold import GoldConnectionError
from analytics.transactions import TransactionDataError, transaction_frame, counts, filtered


def transaction(identifier="T1", **change):
    return {"payment_transaction_id": identifier, "payment_instruction_id": "P1", "transaction_date": "2026-02-01",
            "transaction_status": "SETTLED", "payment_rail_code": "CARD", "is_reversal": False,
            "is_cross_border": False, **change}


def bundle(rows=None):
    return {"fact_transactions": rows if rows is not None else [transaction(), transaction("T2", transaction_status="REVERSED", is_reversal=True)]}


@pytest.mark.parametrize("rows", [[transaction(), transaction()], [transaction(None)], [transaction(transaction_date=None)],
                                 [transaction(is_reversal="False")], [transaction(transaction_status=4)]])
def test_bad_source_grain_dates_and_flags_are_rejected(rows):
    with pytest.raises(TransactionDataError):
        transaction_frame(bundle(rows))


def test_counts_and_filters_preserve_transaction_grain_and_unknown_flags():
    frame = transaction_frame(bundle([transaction(), transaction("T2", transaction_status=None, is_reversal=None)]))
    assert counts(frame, "transaction_status")["Transactions"].sum() == 2
    assert int(frame.is_reversal.isna().sum()) == 1
    selected = filtered(frame, date(2026, 2, 1), date(2026, 2, 1), {"transaction_status": ["SETTLED"]})
    assert selected.payment_transaction_id.tolist() == ["T1"]


def test_ui_load_filter_and_failed_refresh_never_keep_stale_metrics():
    reader = Mock()
    reader.transactions_data.return_value = bundle()
    st.cache_resource.clear()
    with patch("analytics.streamlit_connection.GoldReader", return_value=reader):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "analytics/app.py"), default_timeout=15).run()
        app.radio[0].set_value("Transaction and channel analysis").run()
        reader.transactions_data.assert_not_called()
        app.button[0].click().run()
        assert not app.exception and app.metric[0].value == "2"
        app.multiselect(key="transaction_filter_transaction_status").set_value(["REVERSED"]).run()
        assert app.metric[0].value == "1"
        reader.transactions_data.side_effect = GoldConnectionError("PRIVATE_CANARY")
        app.button[0].click().run()
        assert not app.metric and app.error and "PRIVATE_CANARY" not in app.error[0].value
