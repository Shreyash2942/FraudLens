"""Run with python -m streamlit run analytics/app.py from the repository root."""
import streamlit as st

from analytics.gold import GoldConnectionError
from analytics.streamlit_connection import HiveGoldConnection


st.set_page_config(page_title="FraudLens — Gold connection", page_icon="🔎", layout="wide")
st.title("FraudLens · Gold connection")
st.caption("Local portfolio · synthetic data · read-only application queries")
st.write("Inspect the curated Gold data source before building the analytics dashboards.")
st.info("This client restricts queries to reviewed read operations. The local Hive sandbox does not provide production account isolation.")
if st.button("Check Gold connection", type="primary"):
    try:
        connection = st.connection("fraudlens_gold", type=HiveGoldConnection)
        if not connection.ping():
            raise GoldConnectionError("Unexpected Hive response")
        st.success("Connected to local Hive Gold")
        st.write(f"{len(connection.inventory())} objects visible in the Gold schema.")
    except (GoldConnectionError, ValueError):
        st.error("Gold is unavailable. Check the local Hive connection settings and service.")
