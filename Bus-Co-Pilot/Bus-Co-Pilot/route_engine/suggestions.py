"""Rule-based rationalisation suggestions. Every one carries its supporting numbers."""
from dataclasses import dataclass, field
from math import ceil

from .data import SLOTS
from .kpis import compute_kpis, overlap_matrix


@dataclass
class Rules:
    merge_overlap: float = 70   # % of stops shared before a merge is considered
    merge_max_load: float = 55  # both routes must be emptier than this
    crowded: float = 85         # add trips above this load
    empty: float = 25           # trim trips below this load
    target: float = 75          # planned load after any change
    late: float = 65            # re-time below this on-time %


@dataclass
class Suggestion:
    id: str
    kind: str        # Merge | Add trips | Trim trips | Re-time
    routes: list
    slot: str
    title: str
    reason: str
    check: str       # what the planner should verify first
    trips_change: int
    cost_change: float  # INR per day; negative = saving
    evidence: dict = field(default_factory=dict)


def build_suggestions(tables: dict, rules: Rules = Rules()) -> list:
    routes, trips = tables["routes"], tables["trips"]
    days = trips.day.nunique()
    length = routes.set_index("route_id").length_km
    names = tables["stops"].set_index("stop_id").stop_name
    stops = tables["route_stops"].groupby("route_id").stop_id.agg(list)
    overall = compute_kpis(trips, routes).set_index("route_id")
    by_slot = compute_kpis(trips, routes, ("route_id", "slot"))
    overlap = overlap_matrix(tables["route_stops"])
    out, used = [], set()

    # Merge: fold A into B, adding B trips wherever B would exceed the target load.
    pairs = sorted(((overlap.loc[a, b], a, b) for a in overlap.index for b in overlap.index
                    if a != b and a in overall.index and b in overall.index), reverse=True)
    for pct, a, b in pairs:
        if pct < rules.merge_overlap or {a, b} & used:
            continue
        if max(overall.load_pct[a], overall.load_pct[b]) >= rules.merge_max_load:
            continue
        seats = trips.loc[trips.route_id == b, "seats"].mean()
        added = 0
        for slot in SLOTS:
            part = by_slot[(by_slot.slot == slot) & by_slot.route_id.isin([a, b])]
            need = ceil(part.passenger_km.sum() / days / (rules.target / 100 * seats * length[b]))
            have = part.loc[part.route_id == b, "trips_per_day"].sum()
            added += max(0, ceil(need - have))
        removed = round(overall.trips_per_day[a])
        if removed <= added:
            continue
        cost = {r: overall.cost_inr[r] / overall.trips[r] for r in (a, b)}
        lost = [names[s] for s in stops[a] if s not in set(stops[b])]
        used |= {a, b}
        out.append(Suggestion(
            f"merge:{a}:{b}", "Merge", [a, b], "All day", f"Merge {a} into {b}",
            f"{pct:.0f}% of {a}'s stops are already served by {b}, and both run with spare seats "
            f"({overall.load_pct[a]:.0f}% and {overall.load_pct[b]:.0f}% full). {b} can carry both "
            f"with {added} extra trips a day.",
            ("Stops that would lose service: " + ", ".join(lost)) if lost else "No stop loses service.",
            added - removed, float(added * cost[b] - removed * cost[a]),
            {"Shared stops": f"{pct:.0f}%", f"{a} load": f"{overall.load_pct[a]:.0f}%",
             f"{b} load": f"{overall.load_pct[b]:.0f}%", "Trips removed / added": f"{removed} / {added}"}))

    for r in by_slot.itertuples():
        if r.route_id in used:  # a merge would change these numbers
            continue
        per_day = round(r.trips_per_day)
        trip_cost = r.cost_inr / r.trips
        ev = {"Load factor": f"{r.load_pct:.0f}%", "On-time": f"{r.on_time_pct:.0f}%",
              "Trips a day": f"{per_day}", "Typical delay": f"{r.median_delay:.0f} min"}
        need = max(1, ceil(r.trips_per_day * r.load_pct / rules.target))

        def add(kind, title, reason, check, change):
            key = kind.lower().replace(" ", "-")
            out.append(Suggestion(f"{key}:{r.route_id}:{r.slot}", kind, [r.route_id], r.slot,
                                  title, reason, check, change, float(change * trip_cost), ev))

        if r.load_pct >= rules.crowded and need > per_day:
            n = need - per_day
            add("Add trips", f"Add {n} trip{'s' * (n > 1)} on {r.route_id}, {r.slot}",
                f"Trips run {r.load_pct:.0f}% full. {n} more a day would bring that to about "
                f"{r.load_pct * per_day / need:.0f}%, if demand stays the same.",
                "Is a spare bus and crew available in this slot?", n)
        elif r.load_pct < rules.empty and per_day > need:
            n = per_day - need
            add("Trim trips", f"Trim {n} trip{'s' * (n > 1)} on {r.route_id}, {r.slot}",
                f"Trips run only {r.load_pct:.0f}% full. {need} instead of {per_day} a day would "
                f"still leave them about {r.load_pct * per_day / need:.0f}% full.",
                f"Waits get longer with {need} trip{'s' * (need > 1)} left in this slot. "
                "Does anyone depend on the service?", -n)
        if r.on_time_pct < rules.late and r.median_delay >= 1:
            m = ceil(r.median_delay)
            add("Re-time", f"Re-time {r.route_id}, {r.slot}",
                f"Only {r.on_time_pct:.0f}% of trips are on time and the typical trip is "
                f"{r.median_delay:.0f} min late. Allow about {m} more minutes of running time.",
                "Is the delay from traffic, or from late departures at the depot?", 0)
    order = {"Merge": 0, "Add trips": 1, "Trim trips": 2, "Re-time": 3}
    return sorted(out, key=lambda s: (order[s.kind], s.cost_change))
