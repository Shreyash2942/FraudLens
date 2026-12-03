from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from analytics.gold import GoldConnectionError, GoldReader
from analytics.operations import OperationsDataError, alert_frame, counted, operations_frame, filtered_alerts


def alert(identifier="A1", **change):
    return {"fraud_alert_id": identifier, "alert_created_date": "2026-02-01", "alert_status": "TRIAGED",
            "alert_severity": "HIGH", "queue_code": "REVIEW", "fraud_case_id": None, "case_status": None,
            "case_priority_code": None, "case_type_code": None, "case_opened_at": None, "case_closed_at": None,
            "decision_count": 0, "disposition_count": 0, "latest_decided_at": None, "is_sla_breached": None,
            "signal_type_code": "BURST_VELOCITY", "risk_level": "HIGH", "alert_type_code": "PAYMENT",
            "alert_source_code": "RULE_ENGINE", "owning_business_unit_id": "BU1", "owning_analyst_team_id": "T1",
            "lineage_run_id": "source-build", "pipeline_processed_at_utc": "2026-03-01 12:00:00", **change}


def bundle(rows=None):
    return {"alerts": rows if rows is not None else [alert(), alert("A2", alert_status="OPEN")],
            "dim_business_unit": [{"business_unit_id": "BU1", "business_unit_name": "Fraud ops", "region_id": "R1"}],
            "dim_analyst_team": [{"analyst_team_id": "T1", "analyst_team_name": "Review"}],
            "dim_region": [{"region_id": "R1", "region_name": "North"}]}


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
    reader.operations_data.return_value = bundle()
    st.cache_resource.clear()
    with patch("analytics.streamlit_connection.GoldReader", return_value=reader):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "analytics/app.py"), default_timeout=15).run()
        app.radio[0].set_value("Fraud operations").run()
        reader.operations_data.assert_not_called()
        app.button[0].click().run()
        assert not app.exception and app.metric[0].value == "2"
        reader.operations_data.side_effect = GoldConnectionError("PRIVATE_CANARY")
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


def test_ownership_joins_preserve_alerts_and_unknown_region_attribution():
    frame = operations_frame(bundle([alert(), alert("A2", owning_business_unit_id="missing"),
                                     alert("A3", owning_business_unit_id=None, owning_analyst_team_id=None)]))
    assert len(frame) == frame["fraud_alert_id"].nunique() == 3
    assert frame.loc[0, "region_label"] == "North [R1]"
    assert frame.loc[1, "business_unit_label"] == "(Unmapped) [missing]"
    assert frame.loc[1, "region_label"] == frame.loc[2, "region_label"] == "(Unknown region)"
    assert frame.loc[2, "analyst_team_label"] == "(Unassigned)"


def test_duplicate_lookup_cannot_fan_out_counts():
    data = bundle()
    data["dim_business_unit"] *= 2
    with pytest.raises(OperationsDataError):
        operations_frame(data)


def test_combined_filters_preserve_declared_alert_date_and_all_views():
    from datetime import date
    frame = operations_frame(bundle([alert(), alert("A2", alert_status="OPEN"),
                                     alert("A3", alert_created_date="2026-02-02")]))
    filtered = filtered_alerts(frame, date(2026, 2, 1), date(2026, 2, 1), {"alert_status": ["OPEN"], "region_label": ["North [R1]"]})
    assert filtered["fraud_alert_id"].tolist() == ["A2"]
    assert counted(filtered, "queue_code", "Queue")["Alerts"].sum() == 1
    assert filtered_alerts(frame, date(2026, 2, 1), date(2026, 2, 2), {"alert_status": ["missing"]}).empty
    with pytest.raises(OperationsDataError):
        filtered_alerts(frame, date(2026, 2, 1), date(2026, 2, 2), {"currency": ["USD"]})


def test_operational_read_rejects_truncation_and_bad_row_shape():
    reader = GoldReader()
    reader._read = Mock(return_value=[()] * 10001)
    with pytest.raises(GoldConnectionError):
        reader.operations_alerts()
    reader._read.return_value = [("partial",)]
    with pytest.raises(GoldConnectionError):
        reader.operations_alerts()
    with pytest.raises(ValueError):
        reader._statement("operations_dimension", "fact_transactions", 5)


def test_local_qualification_reports_bad_grain_without_private_provider_details():
    from analytics.validate_operations import validate
    reader = Mock()
    reader.operations_data.return_value = bundle()
    reader.profile.return_value = {"rows": 3, "distinct_keys": 2, "null_keys": 0}
    assert not validate(reader)["valid"]
    reader.profile.return_value = {"rows": 2, "distinct_keys": 2, "null_keys": 0}
    assert validate(reader)["valid"]
    reader.operations_data.side_effect = GoldConnectionError("PRIVATE_CANARY")
    report = validate(reader)
    assert not report["valid"] and "PRIVATE_CANARY" not in str(report)


def test_ui_filters_all_views_and_empty_selection_is_explicit():
    reader = Mock()
    reader.operations_data.return_value = bundle()
    st.cache_resource.clear()
    with patch("analytics.streamlit_connection.GoldReader", return_value=reader):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "analytics/app.py"), default_timeout=15).run()
        app.radio[0].set_value("Fraud operations").run()
        app.button[0].click().run()
        app.multiselect(key="operations_filter_alert_status").set_value(["OPEN"]).run()
        assert not app.exception and app.metric[0].value == "1"
        app.multiselect(key="operations_filter_alert_status").set_value(["TRIAGED"]).run()
        assert not app.exception and app.metric[0].value == "1"
        reader.operations_data.return_value = bundle([])
        app.button[0].click().run()
        assert not app.metric and "No observed alert" in app.info[0].value
