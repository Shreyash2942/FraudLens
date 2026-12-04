from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from analytics.gold import GoldConnectionError, GoldReader
from analytics.transactions import TransactionDataError, transaction_frame, counts, filtered


def transaction(identifier="T1", **change):
    return {"payment_transaction_id": identifier, "payment_instruction_id": "P1", "transaction_date": "2026-02-01",
            "transaction_status": "SETTLED", "payment_rail_code": "CARD", "is_reversal": False,
            "is_cross_border": False, "channel_event_id": "CH1", "device_id": "D1",
            "lineage_run_id": "source-build", "pipeline_processed_at_utc": "2026-02-02 12:00:00", **change}


def payment(identifier="P1", **change):
    return {"payment_instruction_id": identifier, "payment_event_date": "2026-01-31", "instruction_status": "ACCEPTED",
            "payment_rail_code": "CARD", "is_high_risk_payment_event": True, "risk_signal_count": 3,
            "fraud_alert_count": 2, "open_alert_count": 1, **change}


def bundle(rows=None):
    return {"fact_transactions": rows if rows is not None else [transaction(), transaction("T2", transaction_status="REVERSED", is_reversal=True)],
            "dim_channel": [{"channel_event_id": "CH1", "channel_code": "MOBILE", "branch_id": None}],
            "dim_device": [{"device_id": "D1", "device_status": "ACTIVE", "operating_system_code": "ANDROID", "device_risk_band": "LOW"}],
            "dim_branch": [{"branch_id": "B1", "branch_name": "Central", "region_id": "R1"}],
            "dim_region": [{"region_id": "R1", "region_name": "North"}], "fact_payment_events": [payment()]}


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


def test_lookup_uses_event_key_not_channel_code_and_keeps_unknown_devices():
    data = bundle([transaction(), transaction("T2", channel_event_id="CH2", device_id=None),
                   transaction("T3", channel_event_id="missing", device_id="missing")])
    data["dim_channel"].append({"channel_event_id": "CH2", "channel_code": "MOBILE", "branch_id": None})
    frame = transaction_frame(data)
    assert len(frame) == 3 and counts(frame, "channel_code")["Transactions"].sum() == 3
    assert frame.channel_matched.sum() == 2 and frame.device_matched.sum() == 1
    assert frame.loc[frame.payment_transaction_id == "T2", "operating_system_code"].iloc[0] == "(Unknown)"
    data["dim_channel"].append(dict(data["dim_channel"][0]))
    with pytest.raises(TransactionDataError):
        transaction_frame(data)


def test_branch_origin_counts_include_nonbranch_and_unmapped_context():
    from analytics.transactions import branch_activity
    data = bundle([transaction(), transaction("T2", channel_event_id="CH2"), transaction("T3", channel_event_id="CH3")])
    data["dim_channel"][0]["branch_id"] = "B1"
    data["dim_channel"] += [{"channel_event_id": "CH2", "channel_code": "ATM", "branch_id": None},
                            {"channel_event_id": "CH3", "channel_code": "BRANCH", "branch_id": "missing"}]
    frame = transaction_frame(data)
    assert frame.loc[0, "origin_region"] == "North [R1]"
    assert frame.loc[1, "branch_label"] == "(No recorded branch)"
    assert frame.loc[2, "origin_region"] == "(Unknown origin region)"
    assert branch_activity(frame).Transactions.sum() == 3
    data["dim_branch"] *= 2
    with pytest.raises(TransactionDataError):
        transaction_frame(data)


def test_payment_measures_are_not_multiplied_by_transaction_count_or_date_clock():
    from analytics.transactions import payment_frame, linked_payments
    data = bundle([transaction(), transaction("T2"), transaction("T3", payment_instruction_id="missing")])
    data["fact_payment_events"].append(payment("P2", fraud_alert_count=7))
    frame = transaction_frame(data)
    selected = linked_payments(frame, payment_frame(data["fact_payment_events"]))
    assert len(frame) == 3 and len(selected) == 1
    assert selected.fraud_alert_count.sum() == 2
    assert selected.payment_event_date.iloc[0] == date(2026, 1, 31)
    assert (~frame.payment_instruction_id.isin(selected.payment_instruction_id)).sum() == 1


@pytest.mark.parametrize("change", [{"risk_signal_count": -1}, {"fraud_alert_count": None}, {"fraud_alert_count": 1.5},
                                   {"payment_event_date": "bad"}, {"is_high_risk_payment_event": "True"}])
def test_invalid_payment_context_blocks_load(change):
    data = bundle()
    data["fact_payment_events"] = [payment(**change)]
    with pytest.raises(TransactionDataError):
        transaction_frame(data)


def test_duplicate_payment_keys_block_instead_of_inflating_totals():
    data = bundle()
    data["fact_payment_events"] *= 2
    with pytest.raises(TransactionDataError):
        transaction_frame(data)


def test_transaction_source_bounds_and_row_shape_fail_explicitly():
    reader = GoldReader()
    reader._read = Mock(return_value=[()] * 10001)
    with pytest.raises(GoldConnectionError):
        reader.transactions_data()
    reader._read.return_value = [("partial",)]
    with pytest.raises(GoldConnectionError):
        reader.transactions_data()
    with pytest.raises(ValueError):
        reader._statement("transaction_read", "fact_fraud_alerts", 1)


def test_qualification_checks_source_grains_and_hides_provider_details():
    from analytics.validate_transactions import validate
    reader = Mock()
    reader.transactions_data.return_value = bundle()
    reader.profile.side_effect = lambda model: {"rows": 2 if model == "fact_transactions" else 1,
                                              "distinct_keys": 2 if model == "fact_transactions" else 1, "null_keys": 0}
    assert validate(reader)["valid"]
    reader.profile.side_effect = None
    reader.profile.return_value = {"rows": 3, "distinct_keys": 2, "null_keys": 0}
    assert not validate(reader)["valid"]
    reader.transactions_data.side_effect = GoldConnectionError("PRIVATE_CANARY")
    report = validate(reader)
    assert not report["valid"] and "PRIVATE_CANARY" not in str(report)


def test_filtered_empty_and_empty_source_have_distinct_messages():
    reader = Mock()
    reader.transactions_data.return_value = bundle()
    st.cache_resource.clear()
    with patch("analytics.streamlit_connection.GoldReader", return_value=reader):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "analytics/app.py"), default_timeout=15).run()
        app.radio[0].set_value("Transaction and channel analysis").run()
        app.button[0].click().run()
        app.multiselect(key="transaction_filter_transaction_status").set_value(["REVERSED"]).run()
        app.multiselect(key="transaction_filter_reversal_label").set_value(["False"]).run()
        assert not app.exception and not app.metric and "No transactions match" in app.info[0].value
        reader.transactions_data.return_value = bundle([])
        app.button[0].click().run()
        assert not app.metric and "No observed transactions" in app.info[0].value
