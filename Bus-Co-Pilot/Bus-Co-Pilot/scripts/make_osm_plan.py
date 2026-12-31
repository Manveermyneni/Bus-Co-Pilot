"""Work out data/osm_plan.json, which the Routes page shows, from OpenStreetMap data only.

Run again after changing data/osm/ or the limits in route_engine/osm_plan.py, then restart the server.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from route_engine.data import load_tables
from route_engine.osm_plan import PLAN, build


def join_parts(parts, max_gap_km=.3):
    """OSM stores a route as many road pieces in either direction; chain them into long lines."""
    def far(a, b):
        return math.hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 106.6)
    lines = []
    for i, part in enumerate(parts):
        if lines:
            end = lines[-1][-1]
        elif i + 1 < len(parts):  # start with the end that does not touch the next piece
            nxt = parts[i + 1]
            end = part[0] if min(far(part[-1], p) for p in (nxt[0], nxt[-1])) <= \
                min(far(part[0], p) for p in (nxt[0], nxt[-1])) else part[-1]
        else:
            end = part[0]
        if far(part[-1], end) < far(part[0], end):
            part = part[::-1]
        if lines and far(lines[-1][-1], part[0]) <= max_gap_km:
            lines[-1] += part
        else:
            lines.append(list(part))
    return lines


def real_routes():
    t = load_tables()
    stops = t["route_stops"].merge(t["stops"], on="stop_id").sort_values(["route_id", "seq"])
    out = []
    for r in t["routes"][t["routes"].source == "OpenStreetMap"].itertuples():
        shape = t["route_shapes"][t["route_shapes"].route_id == r.route_id]
        mine = stops[stops.route_id == r.route_id]
        out.append({"route_id": r.route_id, "route_name": r.route_name, "length_km": float(r.length_km),
                    "stops": mine[["stop_name", "lat", "lon"]].values.tolist(),
                    "lines": join_parts([p[["lat", "lon"]].values.tolist() for _, p in shape.groupby("part")])})
    return out


if __name__ == "__main__":
    routes = real_routes()
    PLAN.write_text(json.dumps({"routes": routes, **build(routes)}, ensure_ascii=False, separators=(",", ":")))
    print(f"Wrote {PLAN}")
