"""Run with python -m streamlit run analytics/app.py from the repository root."""
import streamlit as st

from analytics.connection_page import render_connection
from analytics.executive import render_executive
from analytics.operations import render_operations
from analytics.transactions import render_transactions

st.set_page_config(page_title="FraudLens | Analytics", page_icon=":material/analytics:", layout="wide")
st.sidebar.title("FraudLens")
st.sidebar.caption("Synthetic banking fraud analytics")
page = st.sidebar.radio("Workspace", ["Executive overview", "Fraud operations", "Transaction and channel analysis", "Gold connection"])
st.sidebar.caption("Choose a workspace, load its Gold data, then explore the selected population. Filters stay within each workspace.")
st.sidebar.divider()
st.sidebar.caption("Local portfolio demo | read-only | no paid services")
if page == "Executive overview":
    render_executive()
elif page == "Fraud operations":
    render_operations()
elif page == "Transaction and channel analysis":
    render_transactions()
else:
    render_connection()
