"""Executive presentation consumes governed Gold values, never recalculating KPI ratios."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from math import isfinite

import streamlit as st
import pandas as pd

from analytics.gold import GoldConnectionError
from analytics.streamlit_connection import HiveGoldConnection


class ExecutiveDataError(ValueError):
    """Invalid or incomplete dashboard data; keep a failed refresh separate from zero."""


def daily_records(rows: list[dict]) -> list[dict]:
    result = []
    seen = set()
    for original in rows:
        row = dict(original)
        value = row.get("metric_date")
        try:
            day = value if type(value) is date else date.fromisoformat(str(value))
            ratio = float(row["alert_rate_pct"])
            counts = {}
            for key in ("total_transactions", "total_fraud_alerts", "high_severity_alert_count", "alerts_with_cases_count"):
                number = Decimal(str(row[key]))
                if not number.is_finite() or number != number.to_integral_value():
                    raise ValueError("Invalid count")
                counts[key] = int(number)
        except (ValueError, TypeError, KeyError, InvalidOperation):
            raise ExecutiveDataError("Required daily Gold fields are invalid") from None
        if day in seen or not isfinite(ratio) or ratio < 0 or any(v < 0 for v in counts.values()):
            raise ExecutiveDataError("Daily Gold grain or values are invalid")
        seen.add(day)
        result.append({**row, **counts, "metric_date": day, "alert_rate_pct": ratio})
    return sorted(result, key=lambda row: row["metric_date"])


def trend_frame(rows: list[dict]) -> pd.DataFrame:
    """Keep counts at daily grain; missing observations remain gaps, not zeros."""
    frame = pd.DataFrame(rows).set_index("metric_date")
    frame.index = pd.to_datetime(frame.index)
    return frame[["total_transactions", "total_fraud_alerts", "alert_rate_pct"]].reindex(
        pd.date_range(frame.index.min(), frame.index.max(), freq="D", name="Date"))


def executive_records(data: dict) -> dict:
    """Check coverage and build identity before presenting related Gold results."""
    try:
        rows = daily_records(data["daily"])
        periods = data["periods"]
        snapshot = data["snapshot"]
        if not rows:
            if periods:
                raise ValueError("Periods without daily data")
            return {"daily": [], "periods": [], "snapshot": []}
        builds = {row["pipeline_run_id"] for row in rows}
        if len(builds) != 1 or not next(iter(builds)) or len(snapshot) != 1:
            raise ValueError("Missing or mixed build")
        expected_keys = {"ALL"} | {str(row["metric_date"])[:7] for row in rows}
        if len(periods) != len(expected_keys) or {p["period_key"] for p in periods} != expected_keys:
            raise ValueError("Missing or duplicate period")
        checked = []
        for period in periods:
            key = period["period_key"]
            selected = [r for r in rows if key == "ALL" or str(r["metric_date"])[:7] == key]
            if (period["daily_pipeline_run_id"] not in builds or not period["pipeline_run_id"]
                    or str(period["period_start"]) != str(selected[0]["metric_date"])
                    or str(period["period_end"]) != str(selected[-1]["metric_date"])
                    or period["observed_days"] != len(selected)):
                raise ValueError("Period coverage/build mismatch")
            parsed = daily_records([{**period, "metric_date": period["period_start"]}])[0]
            for count in ("total_transactions", "total_fraud_alerts", "high_severity_alert_count", "alerts_with_cases_count"):
                if parsed[count] != sum(row[count] for row in selected):
                    raise ValueError("Period count mismatch")
            for ratio in ("high_severity_alert_rate_pct", "fraud_case_open_rate_pct"):
                parsed[ratio] = float(period[ratio])
                if not isfinite(parsed[ratio]) or not 0 <= parsed[ratio] <= 100:
                    raise ValueError("Invalid period share")
            checked.append(parsed)
        snap = dict(snapshot[0])
        datetime.fromisoformat(str(snap["snapshot_at_utc"]))
        for count in ("total_payment_events", "total_fraud_alerts", "open_alert_count", "high_risk_payment_event_count"):
            raw = Decimal(str(snap[count]))
            if not raw.is_finite() or raw < 0 or raw != raw.to_integral_value():
                raise ValueError("Invalid snapshot count")
            snap[count] = int(raw)
        for ratio in ("high_risk_payment_event_rate_pct", "open_alert_backlog_rate_pct", "open_case_backlog_rate_pct"):
            snap[ratio] = float(snap[ratio])
            if not isfinite(snap[ratio]) or not 0 <= snap[ratio] <= 100:
                raise ValueError("Invalid snapshot share")
        return {"daily": rows, "periods": checked, "snapshot": [snap]}
    except (ValueError, TypeError, KeyError, InvalidOperation, IndexError):
        raise ExecutiveDataError("Executive Gold coverage, grain or build is invalid") from None


def select_period(data: dict, key: str) -> tuple[dict, list[dict]]:
    """Select only an existing governed period; snapshot context has no date-filter argument."""
    periods = {period["period_key"]: period for period in data["periods"]}
    if key not in periods:
        raise ExecutiveDataError("Unsupported executive period")
    return periods[key], [row for row in data["daily"] if key == "ALL" or str(row["metric_date"])[:7] == key]


def reset_period() -> None:
    st.session_state["executive_period"] = "ALL"


def render_executive() -> None:
    st.title("Executive overview")
    st.caption("FraudLens | synthetic portfolio | global Gold activity")
    st.write("Monitor transaction and fraud-alert activity using governed warehouse KPIs.")
    if st.button("Refresh Gold data" if "executive_data" in st.session_state else "Load Gold dashboard",
                 key="executive_load", type="primary", help="Read current local Gold outputs. Filters and navigation reuse the loaded session data."):
        try:
            with st.spinner("Reading local Gold outputs; cold Hive queries can take a minute."):
                connection = st.connection("fraudlens_gold", type=HiveGoldConnection)
                data = executive_records(connection.executive_data())
            st.session_state.pop("executive_period", None)
            st.session_state["executive_data"] = data
            st.session_state["executive_loaded_at"] = datetime.now(timezone.utc).isoformat()
            st.rerun()
        except (GoldConnectionError, ExecutiveDataError):
            st.session_state.pop("executive_data", None)
            st.error("Executive Gold data is unavailable or invalid. Check the KPI build and refresh again.")
    data = st.session_state.get("executive_data")
    if data is None:
        st.info("Load the latest Gold outputs to begin. Missing data will not be replaced with demo values.")
        return
    if not data["daily"]:
        st.info("No observed daily KPI rows are available. This is not a measured zero-fraud result.")
        return
    periods = {p["period_key"]: p for p in data["periods"]}
    st.button("All observed dates", key="executive_reset", on_click=reset_period)
    key = st.selectbox("Reporting period", ["ALL"] + sorted(k for k in periods if k != "ALL"),
                       format_func=lambda value: "All observed dates" if value == "ALL" else value, key="executive_period")
    period, rows = select_period(data, key)
    value = f"{period['alert_rate_pct']:,.2f}%" if period["total_transactions"] else "Not applicable"
    columns = st.columns(4)
    columns[0].metric("Fraud-alert activity rate", value, border=True,
                      help="Gold alert count / transaction count x 100. Activity proxy, not confirmed fraud incidence; may exceed 100%.")
    columns[1].metric("Transactions", f"{period['total_transactions']:,}", border=True)
    columns[2].metric("Fraud alerts", f"{period['total_fraud_alerts']:,}", border=True)
    columns[3].metric("High-severity alerts", f"{period['high_severity_alert_count']:,}", border=True,
                      help="HIGH or CRITICAL severity, using recorded Gold classifications.")
    st.caption(f"{period['period_start']} to {period['period_end']} | {period['observed_days']} observed days | global activity; no matched cohort implied.")
    st.caption(f"Loaded {st.session_state['executive_loaded_at']} | latest activity date {data['daily'][-1]['metric_date']}. Refresh is manual; build time is not source freshness.")
    with st.container(border=True):
        snapshot = data["snapshot"][0]
        st.subheader("Whole-build portfolio context")
        st.caption(f"Snapshot built {snapshot['snapshot_at_utc']} UTC. Independent of the reporting-period selection; recorded statuses are not historical as-of backlog.")
        left, right = st.columns(2)
        left.metric("High-risk payment events", f"{snapshot['high_risk_payment_event_count']:,}", border=True)
        right.metric("Open alerts", f"{snapshot['open_alert_count']:,}", border=True)
    st.divider()
    st.subheader("Period trends")
    render_trends(rows)
    st.subheader("Alert activity rate")
    rates = trend_frame(rows)[["alert_rate_pct"]]
    rates.loc[pd.to_datetime([r["metric_date"] for r in rows if not r["total_transactions"]]), "alert_rate_pct"] = float("nan")
    st.line_chart(rates, y="alert_rate_pct", y_label="Activity rate (%)", color="#7C3AED", height=180)
    st.caption("Daily Gold ratios; zero-transaction days have no applicable rate. Period rate uses aggregated Gold counts, never an average of this line.")
    with st.expander("Definitions and coverage"):
        st.write("Fraud alerts are recorded alerts, not confirmed fraud cases. Activity rate divides alert count by transaction count and may exceed 100%. A zero transaction denominator is shown as not applicable.")
        st.write("Only date periods apply to the daily cards and charts. The portfolio snapshot covers the entire build. No channel, team, region or currency filters apply to these global aggregates.")
        st.write("Confirmed fraud incidence, monetary loss and recovery headlines require classification and currency reconciliation before publication.")
        st.caption(f"Daily build: {period['daily_pipeline_run_id']} | Period build: {period['pipeline_run_id']}")


def render_trends(rows: list[dict]) -> None:
    frame = trend_frame(rows)
    st.subheader("Daily activity")
    st.caption("Independent activity clocks: transactions by transaction date; alerts by alert-created date. Fraud volume means alert count.")
    st.markdown("**Transactions**")
    st.line_chart(frame, y="total_transactions", y_label="Transactions", color="#2563EB", height=220)
    st.markdown("**Fraud alerts**")
    st.line_chart(frame, y="total_fraud_alerts", y_label="Alerts", color="#E11D48", height=220)
    st.caption(f"{len(rows):,} observed days from {rows[0]['metric_date']} to {rows[-1]['metric_date']}. Missing dates remain gaps; no synthetic zero-fill or matched cohort.")
