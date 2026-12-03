"""Read-only alert-grain analysis using recorded Gold classifications and additive counts."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pandas as pd
import streamlit as st

from analytics.gold import GoldConnectionError
from analytics.streamlit_connection import HiveGoldConnection


class OperationsDataError(ValueError):
    """Invalid data must not be presented as an operational zero."""


def alert_frame(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows)
    required = {"fraud_alert_id", "alert_created_date", "alert_status", "alert_severity", "queue_code"}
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
    for name in ("alert_status", "alert_severity", "queue_code"):
        if not frame[name].map(lambda value: pd.isna(value) or isinstance(value, str)).all():
            raise OperationsDataError("Invalid recorded classification")
    return frame.sort_values(["alert_created_date", "fraud_alert_id"]).reset_index(drop=True)


def counted(frame: pd.DataFrame, column: str, label: str) -> pd.DataFrame:
    """Unknown source categories are retained, and totals preserve the alert grain."""
    values = frame[column].map(lambda value: value if pd.notna(value) and str(value).strip() else "(Unknown)")
    return values.value_counts().rename_axis(label).reset_index(name="Alerts")


def render_operations() -> None:
    st.title("Fraud operations")
    st.caption("FraudLens | synthetic portfolio | alert-created-date activity")
    st.write("Review recorded alert volumes and operational context. This is a read-only analysis workspace.")
    if st.button("Load operational dashboard", type="primary"):
        try:
            with st.spinner("Reading local Gold alert data..."):
                connection = st.connection("fraudlens_gold", type=HiveGoldConnection)
                frame = alert_frame(connection.operations_alerts())
            st.session_state["operations_frame"] = frame
            st.session_state["operations_loaded_at"] = datetime.now(timezone.utc).isoformat()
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
    st.metric("Recorded alerts", f"{len(frame):,}", border=True)
    st.caption(f"{frame['alert_created_date'].min()} to {frame['alert_created_date'].max()} | one row per alert; current recorded classifications.")
    st.subheader("Alert volume")
    daily = frame.groupby("alert_created_date").size().rename("Alerts").to_frame()
    daily.index = pd.to_datetime(daily.index)
    daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max(), name="Date"))
    st.line_chart(daily, y="Alerts", y_label="Alerts", color="#2563EB", height=230)
    st.caption("Only observed alert dates are measured; gaps are not filled with zero. This is activity, not historical backlog or confirmed fraud incidence.")
    left, right = st.columns(2)
    with left:
        st.markdown("**By severity**")
        st.bar_chart(counted(frame, "alert_severity", "Severity"), x="Severity", y="Alerts", color="#E11D48", horizontal=True)
    with right:
        st.markdown("**By queue**")
        st.bar_chart(counted(frame, "queue_code", "Queue"), x="Queue", y="Alerts", color="#2563EB", horizontal=True)
