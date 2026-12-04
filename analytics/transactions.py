"""Transaction-grain count analysis; source flags remain governed Gold definitions."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pandas as pd
import streamlit as st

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
        dates(frame, "transaction_date")
        classifications(frame, ("transaction_status", "payment_rail_code"))
        flags(frame, ("is_reversal", "is_cross_border"))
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


def counts(frame: pd.DataFrame, column: str, measure="Transactions") -> pd.DataFrame:
    return frame[column].map(category).value_counts().rename_axis(column).reset_index(name=measure)


FILTERS = {"transaction_status": "Transaction status", "payment_rail_code": "Payment rail", "channel_code": "Channel",
           "operating_system_code": "Device operating system", "device_status": "Recorded device status", "device_risk_band": "Recorded device risk band",
           "branch_label": "Recorded channel branch", "origin_region": "Branch-origin region"}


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
    if st.button("Load transaction dashboard", type="primary"):
        try:
            with st.spinner("Reading local Gold transaction data..."):
                data = st.connection("fraudlens_gold", type=HiveGoldConnection).transactions_data()
                frame = transaction_frame(data)
            for key in list(st.session_state):
                if key.startswith("transaction_filter_") or key == "transaction_dates":
                    del st.session_state[key]
            st.session_state["transaction_frame"] = frame
            st.session_state["transaction_data"] = data
            st.session_state["transaction_loaded_at"] = datetime.now(timezone.utc).isoformat()
        except (GoldConnectionError, TransactionDataError):
            st.session_state.pop("transaction_frame", None)
            st.session_state.pop("transaction_data", None)
            st.error("Transaction Gold data is unavailable or invalid. Check source coverage and refresh.")
    source = st.session_state.get("transaction_frame")
    if source is None:
        st.info("Load the Gold data to begin. Missing data will not be replaced with demo values.")
        return
    if source.empty:
        st.info("No observed transactions are available. This is not a measured zero-fraud result.")
        return
    window = st.date_input("Transaction date range", (source.transaction_date.min(), source.transaction_date.max()),
                           min_value=source.transaction_date.min(), max_value=source.transaction_date.max(), key="transaction_dates")
    if len(window) != 2:
        st.info("Choose both dates to apply the reporting window.")
        return
    selections = {}
    with st.expander("Transaction filters"):
        for column, label in FILTERS.items():
            selections[column] = st.multiselect(label, sorted(source[column].unique()), key="transaction_filter_" + column)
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
    st.subheader("Transaction volume")
    daily = frame.groupby("transaction_date").size().rename("Transactions").to_frame()
    daily.index = pd.to_datetime(daily.index)
    daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max(), name="Date"))
    st.bar_chart(daily, y="Transactions", color="#2563EB", height=220)
    for column, title in (("transaction_status", "Recorded transaction status"), ("payment_rail_code", "Payment rail")):
        st.markdown(f"**{title}**")
        st.bar_chart(counts(frame, column), x=column, y="Transactions", horizontal=True, color="#2563EB")
    st.dataframe(pd.DataFrame({"Gold flag": ["Reversal", "Cross-border"],
                              "Unknown transactions": [int(frame.is_reversal.isna().sum()), int(frame.is_cross_border.isna().sum())]}), hide_index=True)
    st.caption("Missing calendar observations remain gaps. No all-currency amount or monetary performance headline is published.")
    render_channels(frame)
    render_branches(frame)


def render_channels(frame: pd.DataFrame) -> None:
    st.subheader("Channel and device analysis")
    st.caption("Transaction counts joined by channel-event and device identifiers; device attributes are recorded profile context, not proven event-time state.")
    left, right = st.columns(2)
    left.metric("Distinct recorded device IDs", f"{frame.device_id.nunique(dropna=True):,}", border=True)
    right.metric("Transactions without matched device profile", f"{(~frame.device_matched).sum():,}", border=True)
    for column, title in (("channel_code", "Channel: transaction counts"), ("operating_system_code", "Operating system: transaction counts"),
                           ("device_status", "Recorded device status"), ("device_risk_band", "Recorded device risk band")):
        st.markdown(f"**{title}**")
        st.bar_chart(counts(frame, column), x=column, y="Transactions", horizontal=True, color="#7C3AED")
    st.caption(f"{int((~frame.channel_matched).sum()):,} transactions lack a matched channel event. Unknown categories remain included; counts are transactions, not device inventory, confirmed fraud or model accuracy.")


def branch_activity(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.groupby(["branch_label", "origin_region"], dropna=False).agg(
        Transactions=("payment_transaction_id", "count"),
        Reversal_flags_true=("is_reversal", lambda values: (values == True).sum()),
        Cross_border_flags_true=("is_cross_border", lambda values: (values == True).sum())).reset_index()


def render_branches(frame: pd.DataFrame) -> None:
    st.subheader("Recorded branch activity")
    st.caption("Channel event -> branch -> region. These are activity counts, not profitability, fraud performance or customer geography.")
    st.bar_chart(counts(frame, "branch_label"), x="branch_label", y="Transactions", horizontal=True, color="#2563EB")
    st.dataframe(branch_activity(frame), hide_index=True, width="stretch")
    st.caption("Transactions with no recorded branch or unmatched lookup remain in totals. Origin comes only from the recorded channel branch; there is no customer-residency fallback.")
