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


def render_executive() -> None:
    st.title("Executive overview")
    st.caption("FraudLens · synthetic portfolio · global Gold activity")
    st.write("Monitor transaction and fraud-alert activity using governed warehouse KPIs.")
    if st.button("Load Gold dashboard", type="primary"):
        try:
            connection = st.connection("fraudlens_gold", type=HiveGoldConnection)
            rows = daily_records(connection.executive_daily())
            st.session_state["executive_rows"] = rows
            st.session_state["executive_loaded_at"] = datetime.now(timezone.utc).isoformat()
        except (GoldConnectionError, ExecutiveDataError):
            st.session_state.pop("executive_rows", None)
            st.error("Executive Gold data is unavailable or invalid. Check the KPI build and refresh again.")
    rows = st.session_state.get("executive_rows")
    if rows is None:
        st.info("Load the latest Gold outputs to begin. Missing data will not be replaced with demo values.")
        return
    if not rows:
        st.info("No observed daily KPI rows are available. This is not a measured zero-fraud result.")
        return
    latest = rows[-1]
    value = f"{latest['alert_rate_pct']:,.2f}%" if latest["total_transactions"] else "Not applicable"
    st.metric("Fraud-alert activity rate", value,
              help="Gold alert count / transaction count × 100. Activity proxy, not confirmed fraud incidence; may exceed 100%.")
    st.caption(f"Latest observed day: {latest['metric_date']} · no matched transaction/alert cohort is implied.")
    st.caption("A zero transaction denominator is not evidence of zero fraud; monetary recovery metrics remain gated.")
    render_trends(rows)


def render_trends(rows: list[dict]) -> None:
    frame = trend_frame(rows)
    st.subheader("Daily activity")
    st.caption("Independent activity clocks: transactions by transaction date; alerts by alert-created date. Fraud volume means alert count.")
    st.write("Transactions")
    st.line_chart(frame, y="total_transactions", y_label="Transactions", color="#2563EB", height=220)
    st.write("Fraud alerts")
    st.line_chart(frame, y="total_fraud_alerts", y_label="Alerts", color="#E11D48", height=220)
    st.caption(f"{len(rows):,} observed days from {rows[0]['metric_date']} to {rows[-1]['metric_date']}. Missing dates remain gaps; no synthetic zero-fill or matched cohort.")
