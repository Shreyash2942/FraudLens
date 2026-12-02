"""Run with python -m streamlit run analytics/app.py from the repository root."""
import streamlit as st

from analytics.connection_page import render_connection
from analytics.executive import render_executive

st.set_page_config(page_title="FraudLens | Executive overview", page_icon="??", layout="wide")
page = st.sidebar.radio("Workspace", ["Executive overview", "Gold connection"])
if page == "Executive overview":
    render_executive()
else:
    render_connection()
