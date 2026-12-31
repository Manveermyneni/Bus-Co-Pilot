"""Bus Co-Pilot (C2-25). Run: streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="Bus Co-Pilot", page_icon=":material/directions_bus:", layout="wide")
st.navigation([
    st.Page("views/route_insights.py", title="Route Insights", icon=":material/route:", default=True),
    st.Page("views/fleet_health.py", title="Fleet Health", icon=":material/build:"),
]).run()
