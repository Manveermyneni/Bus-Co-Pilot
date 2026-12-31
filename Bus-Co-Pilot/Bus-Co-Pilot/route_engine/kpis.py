"""Route KPIs. Ratios are always totals over totals, never averages of averages."""
import pandas as pd

ON_TIME_EARLY, ON_TIME_LATE = -1, 5  # minutes; a trip inside this window is on time


def compute_kpis(trips: pd.DataFrame, routes: pd.DataFrame, by=("route_id",)) -> pd.DataFrame:
    """load_pct     = passenger-km / seat-km
    on_time_pct  = share of trips from 1 min early to 5 min late
    cost_per_pkm = operating cost / passenger-km
    """
    t = trips.merge(routes[["route_id", "length_km"]], on="route_id")
    t["seat_km"] = t.seats * t.length_km
    t["on_time"] = t.delay_min.between(ON_TIME_EARLY, ON_TIME_LATE)
    g = t.groupby(list(by), as_index=False).agg(
        trips=("trip_id", "count"), boardings=("boardings", "sum"),
        passenger_km=("passenger_km", "sum"), seat_km=("seat_km", "sum"),
        cost_inr=("cost_inr", "sum"), on_time_pct=("on_time", "mean"),
        median_delay=("delay_min", "median"))
    g["trips_per_day"] = g.trips / trips.day.nunique()
    g["load_pct"] = 100 * g.passenger_km / g.seat_km
    g["on_time_pct"] *= 100
    g["cost_per_pkm"] = g.cost_inr / g.passenger_km.where(g.passenger_km > 0)
    return g


def overlap_matrix(route_stops: pd.DataFrame) -> pd.DataFrame:
    """Cell [A, B] = % of A's stops that B also serves. Not symmetric."""
    stops = route_stops.groupby("route_id").stop_id.agg(set)
    return pd.DataFrame(
        {b: {a: 100 * len(stops[a] & stops[b]) / len(stops[a]) for a in stops.index}
         for b in stops.index})


def max_overlap(matrix: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for a in matrix.index:
        others = matrix.loc[a].drop(a)
        rows.append({"route_id": a, "overlap_pct": others.max(), "overlaps_with": others.idxmax()})
    return pd.DataFrame(rows)
