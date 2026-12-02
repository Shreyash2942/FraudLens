from pathlib import Path
from unittest.mock import Mock, patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from analytics.gold import GoldConnectionError
from analytics.models import load_models
from analytics.validate_connection import stability, validate


def reader_fixture():
    reader = Mock()
    reader.models = load_models()
    reader.ping.return_value = True
    reader.inventory.return_value = {m.alias for m in reader.models.values() if m.required}
    reader.columns.side_effect = lambda name: {column: "date" if column in ("calendar_date", "metric_date") else "string" for column in reader.models[name].columns}
    reader.sample.side_effect = lambda name, limit=5: [tuple("fixture" for _ in reader.models[name].columns)]
    reader.profile.return_value = {"rows": 3, "distinct_keys": 3, "null_keys": 0}
    return reader


def test_validation_requires_real_columns_and_reports_optional_kpi_absence():
    report = validate(reader_fixture())
    assert report["valid"] and report["required_models_readable"] == 10
    assert len(report["missing_optional_models"]) == 3
    assert not report["warehouse_writes"] and not report["dashboard_or_kpi_parity_certified"]


def test_validation_fails_missing_required_model():
    reader = reader_fixture()
    reader.inventory.return_value.remove("gold_fact_transactions")
    report = validate(reader)
    assert not report["valid"] and report["models"]["fact_transactions"]["state"] == "missing_required"


def test_validation_fails_missing_column_before_data_read():
    reader = reader_fixture()
    reader.columns.side_effect = lambda name: {}
    assert not validate(reader)["valid"]
    reader.sample.assert_not_called()


def test_validation_fails_duplicate_or_null_keys():
    for grain in ({"rows": 4, "distinct_keys": 3, "null_keys": 0}, {"rows": 4, "distinct_keys": 3, "null_keys": 1}):
        reader = reader_fixture()
        reader.profile.return_value = grain
        assert not validate(reader)["valid"]


def test_validation_preserves_failures_and_hides_provider_details():
    reader = reader_fixture()
    reader.ping.side_effect = GoldConnectionError("PRIVATE_CANARY")
    report = validate(reader)
    assert not report["valid"] and "PRIVATE_CANARY" not in str(report)


def test_stability_uses_uncached_reads_and_does_not_hide_an_intermittent_failure():
    reader = reader_fixture()
    reader.ping.side_effect = [True, GoldConnectionError("unavailable"), True]
    report = stability(reader, 3, 0)
    assert not report["valid"] and [r["valid"] for r in report["attempts"]] == [True, False, True]
    assert reader.ping.call_count == 3
    reader.profile.assert_not_called()


def test_stability_detects_schema_change_between_attempts():
    reader = reader_fixture()
    with patch("analytics.validate_connection.validate") as access:
        access.side_effect = [
            {"valid": True, "connection_ok": True, "models": {"x": {"state": "readable", "selected_column_types": {"id": kind}}}}
            for kind in ("string", "int")]
        assert not stability(reader, 2, 0)["valid"]


def test_stability_attempts_are_bounded_before_network():
    reader = reader_fixture()
    for count in (0, 1, 11, True):
        try:
            stability(reader, count, 0)
        except ValueError:
            pass
        else:
            raise AssertionError("Unbounded stability count was accepted")
    reader.ping.assert_not_called()


def test_app_checks_live_connection_and_displays_missing_kpi_warning():
    reader = reader_fixture()
    st.cache_resource.clear()
    with patch("analytics.streamlit_connection.GoldReader", return_value=reader):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "analytics/app.py"), default_timeout=15).run()
        app.radio[0].set_value("Gold connection").run()
        assert not app.exception
        reader.ping.assert_not_called()
        app.button[0].click().run()
        assert not app.exception and app.success
        assert "kpi_daily_fraud_operations" in app.warning[0].value
        app.selectbox[0].select("fact_transactions").run()
        app.button[1].click().run()
        assert not app.exception and len(app.dataframe) == 2
        reader.sample.assert_called_with("fact_transactions", 5)


def test_app_connection_failure_is_sanitized():
    reader = reader_fixture()
    reader.ping.side_effect = GoldConnectionError("PRIVATE_CANARY")
    st.cache_resource.clear()
    with patch("analytics.streamlit_connection.GoldReader", return_value=reader):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "analytics/app.py"), default_timeout=15).run()
        app.radio[0].set_value("Gold connection").run()
        app.button[0].click().run()
        assert not app.exception and app.error
        assert "PRIVATE_CANARY" not in str([e.value for e in app.error])
        assert not app.selectbox
