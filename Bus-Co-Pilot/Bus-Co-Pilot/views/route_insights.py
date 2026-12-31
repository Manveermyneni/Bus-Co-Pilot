"""Module 2: Route Insights page."""
from dataclasses import asdict
from math import log2

import plotly.graph_objects as go
import streamlit as st

import decisions
from route_engine.data import SLOTS, load_tables
from route_engine.kpis import compute_kpis, max_overlap, overlap_matrix
from route_engine.report import cost_text, report, trips_text
from route_engine.suggestions import Rules, build_suggestions

BLUE, ORANGE = "#257de0", "#f47230"
SCALE = [[0, "#ffffff"], [.62, "#84b9f3"], [.72, "#2370cd"], [1, "#0e3d7e"]]
MODULE = "route"
tables = st.cache_data(load_tables)()
routes, trips = tables["routes"], tables["trips"]
name_of = routes.set_index("route_id").route_name


st.title("Route Insights")
st.caption(f"Vijayawada · {len(routes)} routes · days {trips.day.min()}–{trips.day.max()} · "
           "**Passenger, delay and cost numbers are synthetic**")
real = ", ".join(routes.route_id[routes.source == "OpenStreetMap"])
with st.expander("What is real here?"):
    st.write(f"**Real, from OpenStreetMap:** stop locations, and the paths of routes {real}.  \n"
             "**Sample:** the routes marked (sample). They use real stops but are not APSRTC services.  \n"
             "**Synthetic:** every trip, passenger count, delay and cost, including those on the real routes.")

f1, f2, f3 = st.columns([2, 4, 1.3], vertical_alignment="bottom")
slot = f1.selectbox("Time slot", ["All day", *SLOTS])
picked = f2.multiselect("Routes", routes.route_id, format_func=lambda r: f"{r} · {name_of[r]}",
                        placeholder="All routes")
with f3.popover("Rules", icon=":material/tune:", width="stretch"):
    st.caption("When should the engine suggest a change?")
    rules = Rules(
        merge_overlap=st.slider("Merge: shared stops at least (%)", 50, 100, 70, 5),
        crowded=st.slider("Add trips: load at least (%)", 80, 110, 85, 5),
        empty=st.slider("Trim trips: load below (%)", 10, 40, 25, 5),
        late=st.slider("Re-time: on-time below (%)", 40, 90, 65, 5))

shown = picked or list(routes.route_id)
view = trips[trips.route_id.isin(shown) & ((trips.slot == slot) | (slot == "All day"))]
kpis = compute_kpis(view, routes)
matrix = overlap_matrix(tables["route_stops"])
kpis = kpis.merge(max_overlap(matrix), on="route_id").merge(routes, on="route_id")

m = st.columns(4)
m[0].metric("Load factor", f"{100 * kpis.passenger_km.sum() / kpis.seat_km.sum():.0f}%",
            help="Passenger-km divided by seat-km. 100% means every seat is full for the whole trip.")
m[1].metric("On time", f"{(kpis.on_time_pct * kpis.trips).sum() / kpis.trips.sum():.0f}%",
            help="Trips from 1 minute early to 5 minutes late.")
m[2].metric("Cost per passenger-km", f"₹{kpis.cost_inr.sum() / kpis.passenger_km.sum():.2f}")
m[3].metric("Trips a day", f"{kpis.trips_per_day.sum():.0f}")

suggestions = [s for s in build_suggestions(tables, rules)
               if set(s.routes) & set(shown) and (slot == "All day" or s.slot in (slot, "All day"))]
log = decisions.latest(MODULE)
tab_s, tab_r, tab_o = st.tabs(["Suggestions", "Route performance", "Overlap map"])

with tab_s:
    accepted = [d for d in log.values() if d["decision"] in ("Accepted", "Accepted with edits")]
    decided = sum(log.get(s.id, {}).get("decision", "Reopened") != "Reopened" for s in suggestions)
    a, b = st.columns([4, 1.4], vertical_alignment="center")
    a.write(f"**{len(suggestions)} suggested changes**, {decided} reviewed. Nothing changes until management approves it.")
    b.download_button(f"Export accepted ({len(accepted)})", report(accepted), "accepted_route_changes.md",
                      icon=":material/download:", disabled=not accepted, width="stretch")
    if not suggestions:
        st.info("No route meets the current rules. Try another time slot, or loosen the rules.")
    for s in suggestions:
        snap = asdict(s)
        done = log.get(s.id)
        done = done if done and done["decision"] != "Reopened" else None
        with st.container(border=True):
            left, right = st.columns([3, 1.3], gap="large")
            left.markdown(f"#### {s.title}")
            left.write(s.reason)
            left.caption(f"**Check first:** {s.check}")
            right.markdown(f"**{trips_text(s.trips_change)}**  \n{cost_text(s.cost_change)}")
            right.caption("  \n".join(f"{k}: {v}" for k, v in s.evidence.items()))
            if done:
                c1, c2 = st.columns([5, 1], vertical_alignment="center")
                icon = ":material/close:" if done["decision"] == "Rejected" else ":material/check:"
                c1.markdown(f"{icon} **{done['decision']}**" + (f" · {done['note']}" if done["note"] else ""))
                if c2.button("Reopen", key=f"re-{s.id}", width="stretch"):
                    decisions.save(MODULE, s.id, "Reopened", "", snap)
                    st.rerun()
            else:
                c = st.columns([1, 1, 1, 3])
                if c[0].button("Accept", key=f"ok-{s.id}", type="primary", width="stretch"):
                    decisions.save(MODULE, s.id, "Accepted", "", snap)
                    st.rerun()
                for col, label, decision, prompt in [
                        (c[1], "Edit", "Accepted with edits", "What should change?"),
                        (c[2], "Reject", "Rejected", "Why not?")]:
                    with col.popover(label, width="stretch"), st.form(f"{label}-{s.id}", border=False):
                        note = st.text_area(prompt)
                        if st.form_submit_button("Save"):
                            if note.strip():
                                decisions.save(MODULE, s.id, decision, note.strip(), snap)
                                st.rerun()
                            st.error("Write a short note first.")

with tab_r:
    st.subheader("How full are the buses?")
    heat = compute_kpis(view, routes, ("route_id", "slot")).pivot(index="route_id", columns="slot", values="load_pct")
    heat = heat[[s for s in SLOTS if s in heat]].sort_index(ascending=False)
    fig = go.Figure(go.Heatmap(
        z=heat.values, x=heat.columns, y=heat.index, colorscale=SCALE, zmin=0, zmax=100, xgap=2, ygap=2,
        texttemplate="%{z:.0f}%", hovertemplate="%{y}, %{x}<br>Load factor %{z:.1f}%<extra></extra>",
        colorbar=dict(title="Load %", thickness=12)))
    fig.update_layout(height=90 + 32 * len(heat), margin=dict(l=40, r=0, t=30, b=0), xaxis_side="top",
                      font=dict(color="#191919", size=13))
    st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False})
    st.subheader("All route numbers")
    pct = lambda label: st.column_config.ProgressColumn(label, format="%.0f%%", min_value=0, max_value=100)
    st.dataframe(
        kpis[["route_id", "route_name", "trips_per_day", "load_pct", "on_time_pct", "cost_per_pkm",
              "overlap_pct", "overlaps_with"]].sort_values("load_pct"),
        hide_index=True, width="stretch", column_config={
            "route_id": "Route", "route_name": "From - to",
            "trips_per_day": st.column_config.NumberColumn("Trips/day", format="%.0f"),
            "load_pct": pct("Load factor"), "on_time_pct": st.column_config.NumberColumn("On time", format="%.0f%%"),
            "cost_per_pkm": st.column_config.NumberColumn("Cost/pass-km", format="₹%.2f"),
            "overlap_pct": st.column_config.NumberColumn("Shared stops", format="%.0f%%"),
            "overlaps_with": "With"})

with tab_o:
    c1, c2 = st.columns(2)
    default = shown.index("S2") if "S2" in shown else 0
    ra = c1.selectbox("Route", shown, index=default, format_func=lambda r: f"{r} · {name_of[r]}")
    ranked = matrix.loc[ra].drop(ra).sort_values(ascending=False)
    rb = c2.selectbox("Compare with", ranked.index, key=f"cmp-{ra}",
                      format_func=lambda r: f"{r} · {name_of[r]} ({ranked[r]:.0f}% shared)")
    pts = tables["route_stops"].merge(tables["stops"], on="stop_id").sort_values(["route_id", "seq"])
    sa, sb = (pts[pts.route_id == r] for r in (ra, rb))
    shared = sa.stop_name[sa.stop_id.isin(sb.stop_id)].tolist()
    st.write(f"**{len(shared)} of {ra}'s {len(sa)} stops** are also on {rb}: {', '.join(shared) or 'none'}.")

    def road(route):
        """One line per mapped road section, with gaps between sections."""
        shape = tables["route_shapes"]
        lat, lon = [], []
        for _, part in shape[shape.route_id == route].groupby("part"):
            lat += [*part.lat, None]
            lon += [*part.lon, None]
        return dict(lat=lat, lon=lon)

    fig = go.Figure()
    for r in routes.route_id[~routes.route_id.isin([ra, rb])]:
        fig.add_scattermap(**road(r), mode="lines", line=dict(color="#8b93a0", width=1.5), hoverinfo="skip", showlegend=False)
    for r, p, color, width, size in [(rb, sb, ORANGE, 9, 17), (ra, sa, BLUE, 3.5, 10)]:
        fig.add_scattermap(**road(r), mode="lines", line=dict(color=color, width=width), name=f"{r} · {name_of[r]}",
                           hoverinfo="skip")
        fig.add_scattermap(lat=p.lat, lon=p.lon, mode="markers", marker=dict(size=size, color=color), text=p.stop_name,
                           hovertemplate=f"%{{text}}<br>{r}<extra></extra>", showlegend=False)
    both = pts[pts.route_id.isin([ra, rb])]
    span = max(both.lon.max() - both.lon.min(), 1.5 * (both.lat.max() - both.lat.min()), .01)
    fig.update_layout(height=540, margin=dict(l=0, r=0, t=0, b=0), legend=dict(orientation="h", y=1.08),
                      map=dict(style="open-street-map", zoom=log2(360 * 650 / (512 * span)) - .2,
                               center=dict(lat=(both.lat.max() + both.lat.min()) / 2,
                                           lon=(both.lon.max() + both.lon.min()) / 2)))
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False, "scrollZoom": True})
    st.caption("Hover over a stop for its name. Sample routes follow a suggested road path between real stops. "
               "Map and stop data © OpenStreetMap contributors.")
