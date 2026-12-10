"""Transaction-grain count analysis; source flags remain governed Gold definitions."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

import pandas as pd
import streamlit as st

from analytics.filters import render_filters
from analytics.gold import GoldConnectionError
from analytics.streamlit_connection import HiveGoldConnection


class TransactionDataError(ValueError):
    """Invalid or incomplete data must not become a zero-activity claim."""


def category(value):
    return value if pd.notna(value) and str(value).strip() else "(Unknown)"


def unique_frame(rows: list[dict], key: str, required: tuple[str, ...]) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    if not rows:
        return pd.DataFrame(columns=[key, *required])
    if (not {key, *required} <= set(frame.columns) or frame[key].isna().any()
            or frame[key].duplicated().any()
            or not frame[key].map(lambda value: isinstance(value, str) and bool(value.strip())).all()):
        raise TransactionDataError("Invalid source grain or columns")
    return frame


def dates(frame: pd.DataFrame, column: str) -> None:
    try:
        frame[column] = frame[column].map(lambda value: value if type(value) is date else date.fromisoformat(str(value)))
    except (ValueError, TypeError):
        raise TransactionDataError("Invalid activity date") from None


def classifications(frame: pd.DataFrame, columns: tuple[str, ...]) -> None:
    for column in columns:
        if not frame[column].map(lambda value: pd.isna(value) or isinstance(value, str)).all():
            raise TransactionDataError("Invalid recorded classification")
        frame[column] = frame[column].map(category)


def flags(frame: pd.DataFrame, columns: tuple[str, ...]) -> None:
    for column in columns:
        if not frame[column].map(lambda value: pd.isna(value) or isinstance(value, bool)).all():
            raise TransactionDataError("Invalid nullable source flag")


def lookup(frame: pd.DataFrame, rows: list[dict], key: str, foreign: str, columns: tuple[str, ...], marker: str) -> pd.DataFrame:
    dimension = unique_frame(rows, key, columns)
    for column in (foreign,):
        if not frame[column].map(lambda value: pd.isna(value) or isinstance(value, str) and bool(value.strip())).all():
            raise TransactionDataError("Invalid lookup reference")
    for column in columns:
        if not dimension[column].map(lambda value: pd.isna(value) or isinstance(value, str)).all():
            raise TransactionDataError("Invalid lookup attribute")
    dimension = dimension[[key, *columns]].rename(columns={key: foreign})
    dimension[marker] = True
    before = len(frame)
    result = frame.merge(dimension, on=foreign, how="left", validate="many_to_one")
    if len(result) != before or result.payment_transaction_id.duplicated().any():
        raise TransactionDataError("Lookup changed transaction grain")
    result[marker] = result[marker].eq(True)
    return result


def transaction_frame(data: dict) -> pd.DataFrame:
    try:
        frame = unique_frame(data["fact_transactions"], "payment_transaction_id",
                             ("payment_instruction_id", "transaction_date", "transaction_status", "payment_rail_code", "is_reversal", "is_cross_border"))
        if frame.empty:
            return frame
        payment_frame(data["fact_payment_events"])
        if not frame.payment_instruction_id.map(lambda value: pd.isna(value) or isinstance(value, str) and bool(value.strip())).all():
            raise TransactionDataError("Invalid payment instruction reference")
        dates(frame, "transaction_date")
        classifications(frame, ("transaction_status", "payment_rail_code"))
        flags(frame, ("is_reversal", "is_cross_border"))
        for flag, label in (("is_reversal", "reversal_label"), ("is_cross_border", "cross_border_label")):
            frame[label] = frame[flag].map(lambda value: "Unknown" if pd.isna(value) else str(value))
        frame = lookup(frame, data["dim_channel"], "channel_event_id", "channel_event_id", ("channel_code", "branch_id"), "channel_matched")
        frame = lookup(frame, data["dim_device"], "device_id", "device_id", ("device_status", "operating_system_code", "device_risk_band"), "device_matched")
        classifications(frame, ("channel_code", "device_status", "operating_system_code", "device_risk_band"))
        frame = lookup(frame, data["dim_branch"], "branch_id", "branch_id", ("branch_name", "region_id"), "branch_matched")
        frame = lookup(frame, data["dim_region"], "region_id", "region_id", ("region_name",), "region_matched")
        def branch_label(row):
            if pd.isna(row.branch_id):
                return "(No recorded branch)"
            return f"{category(row.branch_name) if row.branch_matched else '(Unmapped branch)'} [{row.branch_id}]"
        frame["branch_label"] = frame.apply(branch_label, axis=1)
        frame["origin_region"] = frame.apply(lambda row: "(Unknown origin region)" if pd.isna(row.region_id)
                                              else f"{category(row.region_name) if row.region_matched else '(Unmapped region)'} [{row.region_id}]", axis=1)
        return frame.sort_values(["transaction_date", "payment_transaction_id"]).reset_index(drop=True)
    except (KeyError, TypeError, ValueError):
        raise TransactionDataError("Transaction source is invalid") from None


def payment_frame(rows: list[dict]) -> pd.DataFrame:
    frame = unique_frame(rows, "payment_instruction_id", ("payment_event_date", "instruction_status", "payment_rail_code",
                         "is_high_risk_payment_event", "risk_signal_count", "fraud_alert_count", "open_alert_count"))
    if frame.empty:
        return frame
    dates(frame, "payment_event_date")
    classifications(frame, ("instruction_status", "payment_rail_code"))
    flags(frame, ("is_high_risk_payment_event",))
    try:
        for column in ("risk_signal_count", "fraud_alert_count", "open_alert_count"):
            def exact_count(value):
                number = Decimal(str(value))
                if not number.is_finite() or number < 0 or number != number.to_integral_value():
                    raise ValueError("Invalid count")
                return int(number)
            frame[column] = frame[column].map(exact_count)
    except (ValueError, TypeError, InvalidOperation):
        raise TransactionDataError("Invalid payment-level count") from None
    return frame


def linked_payments(frame: pd.DataFrame, payments: pd.DataFrame) -> pd.DataFrame:
    """Select unique payment rows; never sum payment measures on transaction rows."""
    return payments.loc[payments.payment_instruction_id.isin(frame.payment_instruction_id.dropna().unique())].copy()


def counts(frame: pd.DataFrame, column: str, measure="Transactions") -> pd.DataFrame:
    return frame[column].map(category).value_counts().rename_axis(column).reset_index(name=measure)


FILTERS = {"transaction_status": "Transaction status", "payment_rail_code": "Payment rail", "channel_code": "Channel",
           "operating_system_code": "Device operating system", "device_status": "Recorded device status", "device_risk_band": "Recorded device risk band",
           "branch_label": "Recorded channel branch", "origin_region": "Branch-origin region",
           "reversal_label": "Reversal flag", "cross_border_label": "Cross-border flag"}


def filtered(frame: pd.DataFrame, start: date, end: date, selections: dict) -> pd.DataFrame:
    if start > end or not set(selections) <= set(FILTERS):
        raise TransactionDataError("Unsupported transaction filter")
    result = frame.loc[frame.transaction_date.between(start, end)]
    for column, values in selections.items():
        if values:
            result = result.loc[result[column].isin(values)]
    return result.copy()


def render_transactions() -> None:
    st.title("Transaction and channel analysis")
    st.caption("FraudLens | synthetic portfolio | transaction-date activity")
    st.write("Explore transaction behavior using recorded Gold classifications and counts.")
    if st.button("Refresh Gold data" if "transaction_frame" in st.session_state else "Load transaction dashboard",
                 key="transactions_load", type="primary", help="Read current local Gold outputs. Filters and navigation reuse the loaded session data."):
        try:
            with st.spinner("Reading local Gold transaction data..."):
                data = st.connection("fraudlens_gold", type=HiveGoldConnection).transactions_data()
                frame = transaction_frame(data)
                payments = payment_frame(data["fact_payment_events"])
            for key in list(st.session_state):
                if key.startswith("transaction_filter_") or key == "transaction_dates":
                    del st.session_state[key]
            st.session_state["transaction_frame"] = frame
            st.session_state["transaction_payments"] = payments
            st.session_state["transaction_loaded_at"] = datetime.now(timezone.utc).isoformat()
            st.rerun()
        except (GoldConnectionError, TransactionDataError):
            st.session_state.pop("transaction_frame", None)
            st.session_state.pop("transaction_payments", None)
            st.error("Transaction Gold data is unavailable or invalid. Check source coverage and refresh.")
    source = st.session_state.get("transaction_frame")
    if source is None:
        st.info("Load the Gold data to begin. Missing data will not be replaced with demo values.")
        return
    if source.empty:
        st.info("No observed transactions are available. This is not a measured zero-fraud result.")
        return
    window, selections = render_filters(source, "transaction_date", "transaction", "transaction_dates",
                                         "Transaction date range", FILTERS,
                                         "All controls select transactions. Payment panels use distinct instructions linked to that same transaction population.")
    if len(window) != 2:
        st.info("Choose both dates to apply the reporting window.")
        return
    frame = filtered(source, window[0], window[1], selections)
    st.caption(f"Showing {len(frame):,} of {len(source):,} transactions | loaded {st.session_state['transaction_loaded_at']} | inclusive transaction dates.")
    if frame.empty:
        st.info("No transactions match these filters. Clear selections or widen the dates; no portfolio-wide zero is implied.")
        return
    left, middle, right = st.columns(3)
    left.metric("Transactions", f"{len(frame):,}", border=True)
    middle.metric("Reversal flag true", f"{(frame.is_reversal == True).sum():,}", border=True)
    right.metric("Cross-border flag true", f"{(frame.is_cross_border == True).sum():,}", border=True)
    st.caption("Source flags are counts, not fraud classifications or derived rates. Unknown flags are reported below.")
    overview, channels, branches, payments_tab, context = st.tabs(["Overview", "Channels", "Branches", "Payments", "Context"])
    with overview:
        render_volume(frame)
    with channels:
        render_channels(frame)
    with branches:
        render_branches(frame)
    with payments_tab:
        payments = st.session_state["transaction_payments"]
        render_payments(frame, payments)
    with context:
        render_context(frame, source)


def render_volume(frame: pd.DataFrame) -> None:
    st.subheader("Transaction volume")
    daily = frame.groupby("transaction_date").size().rename("Transactions").to_frame()
    daily.index = pd.to_datetime(daily.index)
    daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max(), name="Date"))
    st.bar_chart(daily, y="Transactions", color="#2563EB", height=220)
    for column, title in (("transaction_status", "Recorded transaction status"), ("payment_rail_code", "Payment rail")):
        st.markdown(f"**{title}**")
        st.bar_chart(counts(frame, column).rename(columns={column: title.split(":")[0]}), x=title.split(":")[0], y="Transactions", horizontal=True, color="#2563EB")
    st.dataframe(pd.DataFrame({"Gold flag": ["Reversal", "Cross-border"],
                              "Unknown transactions": [int(frame.is_reversal.isna().sum()), int(frame.is_cross_border.isna().sum())]}), hide_index=True)
    st.caption("Missing calendar observations remain gaps. No all-currency amount or monetary performance headline is published.")


def render_channels(frame: pd.DataFrame) -> None:
    st.subheader("Channel and device analysis")
    st.caption("Transaction counts joined by channel-event and device identifiers; device attributes are recorded profile context, not proven event-time state.")
    left, right = st.columns(2)
    left.metric("Distinct recorded device IDs", f"{frame.device_id.nunique(dropna=True):,}", border=True)
    right.metric("Transactions without matched device profile", f"{(~frame.device_matched).sum():,}", border=True)
    for column, title in (("channel_code", "Channel: transaction counts"), ("operating_system_code", "Operating system: transaction counts"),
                           ("device_status", "Recorded device status"), ("device_risk_band", "Recorded device risk band")):
        st.markdown(f"**{title}**")
        st.bar_chart(counts(frame, column).rename(columns={column: title.split(":")[0]}), x=title.split(":")[0], y="Transactions", horizontal=True, color="#7C3AED")
    st.caption(f"{int((~frame.channel_matched).sum()):,} transactions lack a matched channel event. Unknown categories remain included; counts are transactions, not device inventory, confirmed fraud or model accuracy.")


def branch_activity(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.groupby(["branch_label", "origin_region"], dropna=False).agg(
        Transactions=("payment_transaction_id", "count"),
        Reversal_flags_true=("is_reversal", lambda values: (values == True).sum()),
        Cross_border_flags_true=("is_cross_border", lambda values: (values == True).sum())).reset_index()


def render_branches(frame: pd.DataFrame) -> None:
    st.subheader("Recorded branch activity")
    st.caption("Channel event -> branch -> region. These are activity counts, not profitability, fraud performance or customer geography.")
    st.bar_chart(counts(frame, "branch_label").rename(columns={"branch_label": "Recorded branch"}), x="Recorded branch", y="Transactions", horizontal=True, color="#2563EB")
    st.dataframe(branch_activity(frame), hide_index=True, width="stretch",
                 column_config={"branch_label": "Recorded branch", "origin_region": "Branch-origin region",
                                "Reversal_flags_true": "Reversal flag true", "Cross_border_flags_true": "Cross-border flag true"})
    st.caption("Transactions with no recorded branch or unmatched lookup remain in totals. Origin comes only from the recorded channel branch; there is no customer-residency fallback.")


def render_payments(frame: pd.DataFrame, payments: pd.DataFrame) -> None:
    st.subheader("Linked payment-event insights")
    selected = linked_payments(frame, payments)
    missing = ~frame.payment_instruction_id.isin(payments.payment_instruction_id)
    st.caption(f"Unique instructions linked to selected transactions, not all payments in a transaction-date window. {len(payments):,} source payment rows loaded; payment event dates have their own clock.")
    columns = st.columns(4)
    columns[0].metric("Linked payment instructions", f"{len(selected):,}", border=True)
    columns[1].metric("High-risk payment flag true", f"{(selected.is_high_risk_payment_event == True).sum():,}" if len(selected) else "Not available", border=True)
    columns[2].metric("Recorded payment alert count", f"{selected.fraud_alert_count.sum():,}" if len(selected) else "Not available", border=True)
    columns[3].metric("Missing payment context", f"{missing.sum():,}", border=True,
                      help="Selected transactions with a missing or unmatched payment-instruction reference.")
    if selected.empty:
        st.info("No payment-event rows match these transaction instruction references. Missing context is not measured zero risk.")
        return
    st.bar_chart(counts(selected, "instruction_status", "Payments").rename(columns={"instruction_status": "Instruction status"}), x="Instruction status", y="Payments", horizontal=True, color="#2563EB")
    daily = selected.groupby("payment_event_date").size().rename("Payments").to_frame()
    daily.index = pd.to_datetime(daily.index)
    daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max(), name="Payment event date"))
    st.bar_chart(daily, y="Payments", color="#7C3AED", height=200)
    st.caption(f"{int(selected.is_high_risk_payment_event.isna().sum()):,} linked instructions have an unknown high-risk flag. Alert counts are existing per-instruction Gold rollups, counted once per instruction; not confirmed fraud or a transaction-level rate.")


def render_context(frame: pd.DataFrame, source: pd.DataFrame) -> None:
    st.subheader("Synthetic transaction context")
    preview = frame.sort_values(["transaction_date", "payment_transaction_id"], ascending=[False, True]).head(100)
    columns = ["payment_transaction_id", "payment_instruction_id", "transaction_date", "transaction_status", "payment_rail_code",
               "channel_code", "operating_system_code", "device_risk_band", "branch_label", "origin_region", "is_reversal", "is_cross_border"]
    st.dataframe(preview[columns], hide_index=True, width="stretch")
    st.caption(f"First {len(preview):,} of {len(frame):,} selected transactions; totals use all selected rows. Synthetic identifiers only; no account, card, session, IP or customer details.")
    with st.expander("Source coverage and definitions"):
        st.write("Transactions: gold.gold_fact_transactions; channel/device/branch/region lookups use unique source keys. Payment context: gold.gold_fact_payment_events, one row per instruction. Every lookup preserves transaction counts.")
        st.write("Date filters use transaction dates. Linked payment charts show those instructions at payment-event dates and may extend beyond the transaction window. No global executive KPI, new fraud threshold, currency conversion or monetary headline is computed here.")
        st.caption(f"Recorded transaction lineage IDs: {source.lineage_run_id.nunique(dropna=True)} | latest processing timestamp: {source.pipeline_processed_at_utc.dropna().max() if source.pipeline_processed_at_utc.notna().any() else 'Not recorded'}. Build metadata does not establish source freshness.")
