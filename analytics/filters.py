"""Page-local controls over validated source rows; no warehouse reads or metric logic."""
from datetime import timedelta

import streamlit as st


def reset_filters(prefix: str, date_key: str) -> None:
    for key in list(st.session_state):
        if key.startswith(prefix + "_filter_") or key in (date_key, date_key + "_preset"):
            del st.session_state[key]


def date_window(start, end, days: int):
    return max(start, end - timedelta(days=days - 1)), end


def set_window(date_key: str, start, end, days: int) -> None:
    st.session_state.pop(date_key, None)
    st.session_state[date_key + "_preset"] = date_window(start, end, days)


def render_filters(source, date_field: str, prefix: str, date_key: str, label: str, definitions: dict, explanation: str):
    start, end = source[date_field].min(), source[date_field].max()
    with st.container(border=True):
        st.markdown("**Explore this population**")
        with st.container(horizontal=True):
            st.button("Reset filters", key=prefix + "_reset", on_click=reset_filters, args=(prefix, date_key))
            for days in (7, 30):
                st.button(f"Last {days} days", key=f"{prefix}_last_{days}", on_click=set_window,
                          args=(date_key, start, end, days), help="Calendar days ending on the latest loaded activity date, inclusive.")
        initial = st.session_state.pop(date_key + "_preset", (start, end))
        window = st.date_input(label, initial, min_value=start, max_value=end, key=date_key)
        selections = {}
        with st.expander("Operational filters" if prefix == "operations" else "Transaction filters"):
            st.caption(explanation)
            left, right = st.columns(2)
            for index, (column, name) in enumerate(definitions.items()):
                with (left if index % 2 == 0 else right):
                    selections[column] = st.multiselect(name, sorted(source[column].unique()), key=prefix + "_filter_" + column)
        active = [f"{definitions[column]}: {', '.join(values)}" for column, values in selections.items() if values]
        st.caption("Active filters: " + (" | ".join(active) if active else "All recorded values"))
        st.caption("Dates are inclusive. Quick windows end at the latest loaded date, not today. Reset restores all loaded dates and categories.")
    return window, selections
