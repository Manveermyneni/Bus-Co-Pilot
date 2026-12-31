"""Module 1 display: shows whatever the ML model wrote to data/model_results/."""
import plotly.graph_objects as go
import streamlit as st

import decisions
from fleet_engine.results import load_metrics, load_predictions, load_readings
from route_engine.data import load_tables

BLUE, INK = "#257de0", "#666666"
MODULE = "bus"
SENSORS = {"coolant_temp_c": "Coolant temperature (°C)", "oil_pressure_kpa": "Oil pressure (kPa)",
           "battery_voltage": "Battery voltage (V)", "fuel_rate_lph": "Fuel use (litres/hour)",
           "engine_rpm": "Engine speed (rpm)", "engine_load_pct": "Engine load (%)",
           "fault_codes": "Fault codes per day"}
# the reading to open first for each likely area
START_WITH = {"Lubrication": "oil_pressure_kpa", "Electrical": "battery_voltage", "Fuel system": "fuel_rate_lph"}

st.title("Fleet Health")
try:
    scores, metrics = load_predictions(), load_metrics()
except (FileNotFoundError, ValueError) as e:
    st.error(f"The model results could not be loaded. {e}")
    st.stop()
readings = st.cache_data(load_readings)()
st.caption(f"Model: {metrics.get('model_name', 'not named')} · Synthetic engine data")
if metrics.get("is_placeholder"):
    st.warning("These scores come from a placeholder model. They will be replaced by the team's trained model.")

c1, c2 = st.columns(2)
days = sorted(scores.day.unique(), reverse=True)
day = c1.selectbox("Day", days, format_func=lambda d: f"Day {d}" + (" (latest)" if d == days[0] else ""))
limit = c2.slider("Flag a bus when its risk score is at least", 5, 95, int(metrics.get("threshold", 50)))
today = scores[scores.day == day].sort_values("risk_score", ascending=False).reset_index(drop=True)
flagged = today[today.risk_score >= limit]

m = st.columns(4)
m[0].metric("Buses needing attention", f"{len(flagged)} of {len(today)}")
m[1].metric("Highest risk score", f"{today.risk_score.max():.0f}")
at = f"at a score of {metrics['threshold']}" if "threshold" in metrics else ""
for col, key, label, text in [(m[2], "precision", "Precision", "Of the alerts raised, how many were followed by a breakdown"),
                              (m[3], "recall", "Recall", "Of the days before a breakdown, how many were flagged")]:
    col.metric(label, f"{100 * metrics[key]:.0f}%" if key in metrics else "Not provided",
               help=f"{text}. Measured {at} on {metrics.get('evaluated_on', 'test data')}.")

st.subheader("Buses ranked by risk")
if flagged.empty:
    st.info("No bus is above the alert level on this day. The full ranking is still shown.")
table = today.assign(flag=["⚠ Check" if r >= limit else "OK" for r in today.risk_score])
st.dataframe(table[["bus_id", "risk_score", "flag", "likely_component", "reason"]], hide_index=True, width="stretch",
             height=320, column_config={
                 "bus_id": "Bus", "flag": "Status", "likely_component": "Likely area", "reason": "Why",
                 "risk_score": st.column_config.ProgressColumn("Risk score", format="%.0f", min_value=0, max_value=100)})

st.subheader("Look at one bus")
c1, c2 = st.columns(2)
bus = c1.selectbox("Bus", today.bus_id, key=f"bus-{day}")
row = today[today.bus_id == bus].iloc[0]
first = list(SENSORS).index(START_WITH.get(row.likely_component, "coolant_temp_c"))
sensor = c2.selectbox("Reading", list(SENSORS), index=first, format_func=SENSORS.get, key=f"sensor-{day}-{bus}")
left, right = st.columns([2, 1], gap="large")
hist = readings[(readings.bus_id == bus) & readings.day.between(day - 59, day)]
fig = go.Figure(go.Scatter(x=hist.day, y=hist[sensor], mode="lines", line=dict(color=BLUE, width=2),
                           hovertemplate="Day %{x}<br>%{y}<extra></extra>"))
for d in hist.day[hist.breakdown == 1]:
    fig.add_vline(x=d, line=dict(color=INK, width=1.5, dash="dash"), annotation_text="Breakdown")
fig.update_layout(height=320, margin=dict(l=0, r=0, t=40, b=0), title=f"{SENSORS[sensor]}, last 60 days",
                  xaxis_title="Day", hovermode="x")
left.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
with right:
    st.metric("Risk score", f"{row.risk_score:.0f} / 100")
    st.write(f"**Likely area:** {row.likely_component}")
    st.write(row.reason)
    trips = st.cache_data(load_tables)()["trips"]
    on = sorted(trips[(trips.bus_id == bus) & (trips.day == day)].route_id.unique())
    if on:
        st.write(f"**Running on:** {', '.join(on)} (sample assignment)")
    item = f"{bus}:{day}"
    done = decisions.latest(MODULE).get(item)
    st.write("**What did the inspection find?**")
    snap = {"bus_id": bus, "day": int(day), "risk_score": float(row.risk_score),
            "model_name": metrics.get("model_name", "")}
    b1, b2 = st.columns(2)
    for col, label in [(b1, "True alert"), (b2, "False alarm")]:
        if col.button(label, width="stretch", type="primary" if done and done["decision"] == label else "secondary"):
            decisions.save(MODULE, item, label, "", snap)
            st.rerun()
    if done:
        st.caption(f"Recorded: {done['decision']}. Pick the other button to change it.")
