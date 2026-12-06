"""Read-only alert-grain analysis using recorded Gold classifications and additive counts."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

import pandas as pd
import streamlit as st

from analytics.filters import render_filters
from analytics.gold import GoldConnectionError
from analytics.streamlit_connection import HiveGoldConnection


class OperationsDataError(ValueError):
    """Invalid data must not be presented as an operational zero."""


def alert_frame(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows)
    required = {"fraud_alert_id", "alert_created_date", "alert_status", "alert_severity", "queue_code",
                "fraud_case_id", "case_status", "case_priority_code", "case_type_code", "case_opened_at",
                "case_closed_at", "decision_count", "disposition_count", "latest_decided_at", "is_sla_breached",
                "signal_type_code", "risk_level", "alert_type_code", "alert_source_code"}
    if not required <= set(frame.columns):
        raise OperationsDataError("Missing operational columns")
    if (frame["fraud_alert_id"].isna().any() or frame["fraud_alert_id"].duplicated().any()
            or not frame["fraud_alert_id"].map(lambda value: isinstance(value, str) and bool(value.strip())).all()):
        raise OperationsDataError("Invalid alert grain")
    try:
        frame["alert_created_date"] = frame["alert_created_date"].map(
            lambda value: value if type(value) is date else date.fromisoformat(str(value)))
    except (ValueError, TypeError):
        raise OperationsDataError("Invalid alert-created date") from None
    for name in ("alert_status", "alert_severity", "queue_code", "case_status", "case_priority_code", "case_type_code", "fraud_case_id",
                 "signal_type_code", "risk_level", "alert_type_code", "alert_source_code"):
        if not frame[name].map(lambda value: pd.isna(value) or isinstance(value, str)).all():
            raise OperationsDataError("Invalid recorded classification")
    try:
        for name in ("case_opened_at", "case_closed_at", "latest_decided_at"):
            frame[name] = pd.to_datetime(frame[name], errors="raise", utc=True)
        for name in ("decision_count", "disposition_count"):
            def exact_count(value):
                number = Decimal(str(value))
                if not number.is_finite() or number < 0 or number != number.to_integral_value():
                    raise ValueError("Invalid count")
                return int(number)
            frame[name] = frame[name].map(exact_count)
    except (ValueError, TypeError, InvalidOperation):
        raise OperationsDataError("Invalid case timestamps or counts") from None
    if not frame["is_sla_breached"].map(lambda value: pd.isna(value) or isinstance(value, bool)).all():
        raise OperationsDataError("Invalid nullable SLA flag")
    no_case = frame["fraud_case_id"].isna()
    if not frame.loc[~no_case, "fraud_case_id"].map(lambda value: bool(value.strip())).all():
        raise OperationsDataError("Empty case identifier")
    if (frame.loc[no_case, "case_status"].notna().any()
            or frame.loc[no_case, ["decision_count", "disposition_count"]].any().any()):
        raise OperationsDataError("Case context without a case identifier")
    case_frame(frame)  # Reject conflicting repeated case attributes before publishing any totals.
    return frame.sort_values(["alert_created_date", "fraud_alert_id"]).reset_index(drop=True)


CASE_COLUMNS = ("fraud_case_id", "case_status", "case_priority_code", "case_type_code", "case_opened_at",
                "case_closed_at", "decision_count", "disposition_count", "latest_decided_at")


def case_frame(frame: pd.DataFrame) -> pd.DataFrame:
    cases = frame.loc[frame["fraud_case_id"].notna(), list(CASE_COLUMNS)].copy()
    for _, group in cases.groupby("fraud_case_id"):
        if any(group[name].nunique(dropna=False) > 1 for name in CASE_COLUMNS[1:]):
            raise OperationsDataError("Conflicting case context across alert rows")
    return cases.drop_duplicates("fraud_case_id")


def counted(frame: pd.DataFrame, column: str, label: str) -> pd.DataFrame:
    """Unknown source categories are retained, and totals preserve the alert grain."""
    values = frame[column].map(lambda value: value if pd.notna(value) and str(value).strip() else "(Unknown)")
    return values.value_counts().rename_axis(label).reset_index(name="Alerts")


def pattern_matrix(frame: pd.DataFrame) -> pd.DataFrame:
    risk = frame["risk_level"].map(lambda value: value if pd.notna(value) and str(value).strip() else "(Unknown)")
    severity = frame["alert_severity"].map(lambda value: value if pd.notna(value) and str(value).strip() else "(Unknown)")
    return pd.crosstab(risk.rename("Risk level"), severity.rename("Severity"))


FILTERS = {"alert_severity": "Severity", "alert_status": "Alert status", "queue_code": "Queue",
           "business_unit_label": "Owning business unit", "analyst_team_label": "Owning analyst team",
           "region_label": "Owning business-unit region", "signal_type_code": "Signal type", "risk_level": "Recorded risk level",
           "alert_type_code": "Alert type", "alert_source_code": "Alert source"}


def operations_frame(data: dict) -> pd.DataFrame:
    """Validated many-to-one left lookups retain unassigned/unmapped ownership."""
    try:
        frame = alert_frame(data["alerts"])
        if frame.empty:
            return frame
        initial = len(frame)
        for model, key, name, foreign_key, label in (
                ("dim_business_unit", "business_unit_id", "business_unit_name", "owning_business_unit_id", "business_unit_label"),
                ("dim_analyst_team", "analyst_team_id", "analyst_team_name", "owning_analyst_team_id", "analyst_team_label"),
                ("dim_region", "region_id", "region_name", "region_id", "region_label")):
            dimension = pd.DataFrame(data[model])
            columns = [key, name] + (["region_id"] if model == "dim_business_unit" else [])
            if (not set(columns) <= set(dimension.columns) or dimension[key].isna().any()
                    or dimension[key].duplicated().any()
                    or not dimension[key].map(lambda value: isinstance(value, str) and bool(value.strip())).all()):
                raise ValueError("Invalid lookup grain")
            for column in columns:
                if not dimension[column].map(lambda value: pd.isna(value) or isinstance(value, str)).all():
                    raise ValueError("Invalid lookup value")
            if not frame[foreign_key].map(lambda value: pd.isna(value) or (isinstance(value, str) and bool(value.strip()))).all():
                raise ValueError("Invalid owning identifier")
            dimension = dimension[columns].rename(columns={name: "_lookup_name", key: foreign_key})
            dimension["_lookup_found"] = True
            frame = frame.merge(dimension, on=foreign_key, how="left", validate="many_to_one")
            def lookup_label(row):
                identifier = row[foreign_key]
                if pd.isna(identifier):
                    return "(Unassigned)" if label != "region_label" else "(Unknown region)"
                if pd.isna(row["_lookup_found"]):
                    return f"(Unmapped) [{identifier}]"
                text = row["_lookup_name"]
                return f"{text if pd.notna(text) and str(text).strip() else '(Unnamed)'} [{identifier}]"
            frame[label] = frame.apply(lookup_label, axis=1)
            frame = frame.drop(columns=["_lookup_name", "_lookup_found"])
        if len(frame) != initial or frame["fraud_alert_id"].duplicated().any():
            raise ValueError("Lookup changed alert grain")
        for column in ("alert_severity", "alert_status", "queue_code", "signal_type_code", "risk_level", "alert_type_code", "alert_source_code"):
            frame[column] = frame[column].map(lambda value: value if pd.notna(value) and str(value).strip() else "(Unknown)")
        return frame
    except (ValueError, KeyError, TypeError):
        raise OperationsDataError("Operational source or ownership lookup is invalid") from None


def filtered_alerts(frame: pd.DataFrame, start: date, end: date, selections: dict[str, list[str]]) -> pd.DataFrame:
    if start > end or not set(selections) <= set(FILTERS):
        raise OperationsDataError("Unsupported operational filters")
    selected = frame.loc[frame["alert_created_date"].between(start, end)]
    for column, values in selections.items():
        if values:
            selected = selected.loc[selected[column].isin(values)]
    return selected.copy()


def render_operations() -> None:
    st.title("Fraud operations")
    st.caption("FraudLens | synthetic portfolio | alert-created-date activity")
    st.write("Review recorded alert volumes and operational context. This is a read-only analysis workspace.")
    if st.button("Refresh Gold data" if "operations_frame" in st.session_state else "Load operational dashboard",
                 key="operations_load", type="primary", help="Read current local Gold outputs. Filters and navigation reuse the loaded session data."):
        try:
            with st.spinner("Reading local Gold alert data..."):
                connection = st.connection("fraudlens_gold", type=HiveGoldConnection)
                frame = operations_frame(connection.operations_data())
            for key in list(st.session_state):
                if key.startswith("operations_filter_") or key == "operations_date_range":
                    del st.session_state[key]
            st.session_state["operations_frame"] = frame
            st.session_state["operations_loaded_at"] = datetime.now(timezone.utc).isoformat()
            st.rerun()
        except (GoldConnectionError, OperationsDataError):
            st.session_state.pop("operations_frame", None)
            st.error("Operational Gold data is unavailable or invalid. Check the source and refresh again.")
    frame = st.session_state.get("operations_frame")
    if frame is None:
        st.info("Load the Gold outputs to begin. Missing results will not be replaced with demo values.")
        return
    if frame.empty:
        st.info("No observed alert rows are available. This is not a measured zero-fraud result.")
        return
    source = frame
    dates, selections = render_filters(source, "alert_created_date", "operations", "operations_date_range",
                                        "Alert-created date range", FILTERS,
                                        "Empty selections include all recorded values. Region follows the owning business unit; it is not transaction origin or customer residency.")
    if len(dates) != 2:
        st.info("Select a start and end date to apply the reporting window.")
        return
    frame = filtered_alerts(frame, dates[0], dates[1], selections)
    st.caption(f"Showing {len(frame):,} of {len(source):,} loaded alerts | loaded {st.session_state['operations_loaded_at']} | filters apply to every view below.")
    if frame.empty:
        st.info("No alerts match these filters. Clear selections or widen the date range; this is not a portfolio-wide zero-fraud result.")
        return
    cases = case_frame(frame)
    first, second, third, fourth = st.columns(4)
    first.metric("Recorded alerts", f"{len(frame):,}", border=True)
    second.metric("Linked cases (distinct)", f"{len(cases):,}", border=True)
    third.metric("Alerts without linked case", f"{frame['fraud_case_id'].isna().sum():,}", border=True)
    fourth.metric("Cases with closure timestamp", f"{cases['case_closed_at'].notna().sum():,}", border=True)
    st.caption("Case and timestamp counts describe record coverage. A CLOSED label does not establish a timed resolution or confirmed fraud outcome.")
    st.caption(f"{frame['alert_created_date'].min()} to {frame['alert_created_date'].max()} | one row per alert; current recorded classifications.")
    overview, status, patterns, detail = st.tabs(["Overview", "Cases and SLA", "Patterns", "Alert context"])
    with overview:
        render_volume(frame)
    with status:
        render_status(frame)
    with patterns:
        render_patterns(frame)
    with detail:
        render_detail(frame, source)


def render_volume(frame: pd.DataFrame) -> None:
    st.subheader("Alert volume")
    daily = frame.groupby("alert_created_date").size().rename("Alerts").to_frame()
    daily.index = pd.to_datetime(daily.index)
    daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max(), name="Date"))
    st.bar_chart(daily, y="Alerts", y_label="Alerts", color="#2563EB", height=230)
    st.caption("Only observed alert dates are measured; gaps are not filled with zero. This is activity, not historical backlog or confirmed fraud incidence.")
    left, right = st.columns(2)
    with left:
        st.markdown("**By severity**")
        st.bar_chart(counted(frame, "alert_severity", "Severity"), x="Severity", y="Alerts", color="#E11D48", horizontal=True)
    with right:
        st.markdown("**By queue**")
        st.bar_chart(counted(frame, "queue_code", "Queue"), x="Queue", y="Alerts", color="#2563EB", horizontal=True)


def render_status(frame: pd.DataFrame) -> None:
    st.subheader("Recorded status and resolution context")
    st.caption("Current recorded states within the selected alert-created-date population; not historical backlog or confirmed outcomes.")
    st.bar_chart(counted(frame, "alert_status", "Alert status"), x="Alert status", y="Alerts", color="#2563EB", horizontal=True)
    cases = case_frame(frame)
    if cases.empty:
        st.info("No linked case context is available for these alerts. Resolution outcomes cannot be inferred.")
    else:
        statuses = counted(cases, "case_status", "Case status").rename(columns={"Alerts": "Cases"})
        st.bar_chart(statuses, x="Case status", y="Cases", color="#7C3AED", horizontal=True)
        st.caption("Case counts use distinct case identifiers. A CLOSED label alone does not provide a closure time or measured resolution duration.")
        coverage = pd.DataFrame({"Recorded case context": ["Opened timestamp", "Closed timestamp", "At least one decision", "At least one disposition"],
                                 "Cases": [cases['case_opened_at'].notna().sum(), cases['case_closed_at'].notna().sum(),
                                           (cases['decision_count'] > 0).sum(), (cases['disposition_count'] > 0).sum()]})
        st.dataframe(coverage, hide_index=True, width="stretch")
        st.caption("Decision/disposition presence describes record coverage, not confirmed fraud, successful recovery or an investigation completion rate.")
    sla = frame["is_sla_breached"]
    st.markdown("**Case-opening SLA flag coverage**")
    st.dataframe(pd.DataFrame({"Gold flag": ["True", "False", "Unknown"],
                              "Alerts": [(sla == True).sum(), (sla == False).sum(), sla.isna().sum()]}), hide_index=True, width="stretch")
    st.caption("Gold's flag compares case opening with its due time. Unknown flags are not compliant; this is not a live overdue-alert or resolution SLA.")


def render_patterns(frame: pd.DataFrame) -> None:
    st.subheader("Recorded suspicious-pattern breakdowns")
    st.caption("Alert counts by existing Gold signal/risk classifications. These associations do not establish confirmed fraud, causality or model accuracy.")
    for pair in (("signal_type_code", "Signal type", "risk_level", "Risk level"),
                 ("alert_type_code", "Alert type", "alert_source_code", "Alert source")):
        left, right = st.columns(2)
        for column, label, container in ((pair[0], pair[1], left), (pair[2], pair[3], right)):
            with container:
                st.markdown(f"**{label}**")
                st.bar_chart(counted(frame, column, label), x=label, y="Alerts", color="#7C3AED", horizontal=True)
    st.markdown("**Risk level and severity: alert counts**")
    st.dataframe(pattern_matrix(frame), width="stretch")
    st.caption("Each alert contributes once to each breakdown. Repeated signals are counted as alert activity, not unique suspicious events; unknown categories remain visible.")
    with st.expander("Pattern counts and full labels"):
        tables = []
        for column, label in (("signal_type_code", "Signal type"), ("risk_level", "Risk level"),
                              ("alert_type_code", "Alert type"), ("alert_source_code", "Alert source")):
            table = counted(frame, column, "Category")
            table.insert(0, "Breakdown", label)
            tables.append(table)
        st.dataframe(pd.concat(tables, ignore_index=True), hide_index=True, width="stretch")


def render_detail(frame: pd.DataFrame, source: pd.DataFrame) -> None:
    st.subheader("Alert context")
    preview = frame.sort_values(["alert_created_date", "fraud_alert_id"], ascending=[False, True]).head(100)
    columns = ["fraud_alert_id", "alert_created_date", "alert_status", "alert_severity", "queue_code", "business_unit_label",
               "analyst_team_label", "region_label", "signal_type_code", "risk_level", "fraud_case_id", "case_status"]
    st.dataframe(preview[columns], hide_index=True, width="stretch")
    st.caption(f"First {len(preview):,} of {len(frame):,} selected alerts. Charts and totals use all selected alerts. Identifiers are synthetic; no payment/account/customer browsing or case write-back.")
    identifier = st.selectbox("Inspect synthetic alert", preview["fraud_alert_id"].tolist())
    detail = preview.loc[preview["fraud_alert_id"] == identifier].iloc[0]
    st.dataframe(pd.DataFrame({"Field": list(CASE_COLUMNS[1:]),
                              "Recorded value": [str(detail[name]) if pd.notna(detail[name]) else "Not recorded" for name in CASE_COLUMNS[1:]]}),
                 hide_index=True, width="stretch")
    with st.expander("Source coverage and definitions"):
        st.write("Source: gold.gold_fact_fraud_alerts, one validated row per alert. Ownership lookups use unique business-unit, analyst-team and region keys; unmatched ownership remains visible.")
        st.write("Case status is recorded context, not a confirmed disposition. Missing closure/SLA data prevents duration or live-overdue claims. Global executive KPIs are not reused as filtered operational rates.")
        st.caption(f"Source lineage identifiers: {source['lineage_run_id'].nunique(dropna=True)} | latest recorded processing timestamp: {source['pipeline_processed_at_utc'].dropna().max() if source['pipeline_processed_at_utc'].notna().any() else 'Not recorded'}. Processing time does not prove pipeline freshness.")
