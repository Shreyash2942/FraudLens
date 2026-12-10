"""Gold connection inspector retained alongside business dashboards."""
import streamlit as st

from analytics.gold import GoldConnectionError
from analytics.models import load_models
from analytics.streamlit_connection import HiveGoldConnection




def render_connection():
    st.title("FraudLens · Gold connection")
    st.caption("Local portfolio · synthetic data · read-only application queries")
    st.write("Inspect the curated Gold data source before building the analytics dashboards.")
    st.info("This client restricts queries to reviewed read operations. The local Hive sandbox does not provide production account isolation.")
    models = load_models()
    if st.button("Check Gold connection", type="primary"):
        try:
            connection = st.connection("fraudlens_gold", type=HiveGoldConnection)
            if not connection.ping():
                raise GoldConnectionError("Unexpected Hive response")
            st.session_state["visible_models"] = connection.inventory()
            st.success("Connected to local Hive Gold")
        except (GoldConnectionError, ValueError):
            st.session_state.pop("visible_models", None)
            st.error("Gold is unavailable. Check the local Hive connection settings and service.")

    visible = st.session_state.get("visible_models")
    if visible is not None:
        st.subheader("Curated models")
        st.dataframe([{"Model": m.name, "Kind": m.kind, "State": "Visible" if m.alias in visible else "Not available"}
                      for m in models.values()], hide_index=True)
        missing = [m.name for m in models.values() if m.alias not in visible]
        if missing:
            st.warning("Not available: " + ", ".join(missing) + ". Missing models cannot supply dashboard metrics.")
        available = [m.name for m in models.values() if m.alias in visible]
        if available:
            selected = st.selectbox("Model to inspect", available)
            if st.button("Read a small synthetic sample"):
                try:
                    connection = st.connection("fraudlens_gold", type=HiveGoldConnection)
                    columns = connection.columns(selected)
                    missing_columns = sorted(set(models[selected].columns) - set(columns))
                    if missing_columns:
                        st.error("Required fields unavailable: " + ", ".join(missing_columns))
                    else:
                        rows = connection.sample(selected, limit=5)
                        st.dataframe([dict(zip(models[selected].columns, row)) for row in rows], hide_index=True)
                        st.caption(f"At most 5 synthetic rows · {len(columns)} visible columns · freshly queried, not a dashboard or reconciliation result")
                        if not rows:
                            st.info("The selected model is readable but has no rows. A connection does not establish data readiness.")
                except (GoldConnectionError, ValueError):
                    st.error("The model could not be read. Check its build and the local Hive service.")
