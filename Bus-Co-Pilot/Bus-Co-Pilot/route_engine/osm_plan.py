"""Routes with buses and routes without buses, worked out only from OpenStreetMap.

No passenger, delay or cost data is used here. OSM does not hold every APSRTC route or
stop, so "none" always means "none found on the map", never "no bus runs here".
"""
import heapq
import json
import math
from collections import defaultdict

import numpy as np

from .planning import KM_LAT, KM_LON, OSM, elements, km_to_lines

PLAN = OSM.parent / "osm_plan.json"  # made by scripts/make_osm_plan.py
STOP_KM = 1.0        # a mapped stop this close means a bus probably serves it
PASS_KM = .5         # a route this close to a place passes through it
ON_ROAD_KM = .06     # a road piece this close to a route line is used by it
PIECE_KM = .3        # roads are checked in pieces of about this length
MERGE_PCT = 70       # share of road two routes must have in common before merging is worth checking
BACKTRACK_PCT = 10   # an extension may share this much road with its own route
EXTEND_KM = 6        # longest extension suggested
NEW_KM = 20          # longest new route suggested
SERVE_KM = .7        # places this close to a suggested road path are counted as served
MIN_SERVED = 3
EVERY_MIN, BREAK_MIN = 15, 10  # defaults for the bus count
HUBS = {  # bus stands that new routes can start from: OSM node -> name
    10833796046: "Vijayawada Bus Station (PNBS)", 12994127654: "Autonagar Bus Station",
    10833811974: "Mangalagiri Bus Station", 10833811971: "Kankipadu Bus Station"}
ROADS = {"trunk": "Highway", "primary": "Main road", "secondary": "Main road", "tertiary": "Local main road"}


def km(a, b):
    return math.hypot((a[0] - b[0]) * KM_LAT, (a[1] - b[1]) * KM_LON)


def line_km(line):
    return sum(km(a, b) for a, b in zip(line, line[1:]))


def speed(length):
    return 25 if length > 25 else 15  # km/h with stops; the same defaults as the page


def buses_needed(length, every=EVERY_MIN, rest=BREAK_MIN):
    ride = max(1, round(length / speed(length) * 60))
    return ride, math.ceil(2 * (ride + rest) / every)


def pieces(line, size=PIECE_KM):
    """Cut a line into pieces of roughly `size` km, splitting long straight segments."""
    out, part, run = [], [line[0]], 0
    for a, b in zip(line, line[1:]):
        n = max(1, math.ceil(km(a, b) / size))
        for i in range(1, n + 1):
            p = [a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n]
            run += km(part[-1], p)
            part.append(p)
            if run >= size:
                out.append(part)
                part, run = [p], 0
    if len(part) > 1:
        out.append(part)
    return out


class Graph:
    """Main roads as a network. OSM ways that meet share the exact same point."""
    def __init__(self, ways):
        self.near = defaultdict(list)
        for line in ways:
            for a, b in zip(map(tuple, line), map(tuple, line[1:])):
                d = km(a, b)
                self.near[a].append((b, d))
                self.near[b].append((a, d))
        # Only the largest connected part is usable for a route.
        seen, best = set(), []
        for start in self.near:
            if start in seen:
                continue
            seen.add(start)
            group = [start]
            for p in group:
                for q, _ in self.near[p]:
                    if q not in seen:
                        seen.add(q)
                        group.append(q)
            best = max(best, group, key=len)
        self.points = best
        self.at = np.array(best)

    def snap(self, lat, lon):
        d = np.hypot(*((self.at - (lat, lon)) * (KM_LAT, KM_LON)).T)
        i = int(d.argmin())
        return self.points[i], float(d[i])

    def paths(self, start, limit):
        dist, back, heap = {start: 0}, {}, [(0, start)]
        while heap:
            d, p = heapq.heappop(heap)
            if d > dist[p]:
                continue
            for q, w in self.near[p]:
                if d + w <= limit and d + w < dist.get(q, math.inf):
                    dist[q], back[q] = d + w, p
                    heapq.heappush(heap, (d + w, q))
        return dist, back


def trace(back, end):
    path = [end]
    while path[-1] in back:
        path.append(back[path[-1]])
    return [list(p) for p in reversed(path)]


def shared_road(a, b):
    """Percent of route a's length that runs on the same road as route b."""
    parts = [p for line in a["lines"] for p in pieces(line)]
    size = [line_km(p) for p in parts]
    on = [km_to_lines(*p[len(p) // 2], b["lines"]) <= ON_ROAD_KM for p in parts]
    return 100 * sum(s for s, o in zip(size, on) if o) / sum(size)


def listed(names):
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def best_path(graph, starts, places, limit, avoid=None):
    """The road path that reaches the most places. starts: [(name, point)]

    avoid: a route the path must not double back along."""
    best = None
    trees = [(name, *graph.paths(point, limit)) for name, point in starts]
    for p in places:
        node, off = graph.snap(p["lat"], p["lon"])
        ways = [(dist[node], name, back) for name, dist, back in trees if node in dist]
        if off > SERVE_KM or not ways:
            continue
        length, name, back = min(ways, key=lambda w: w[0])
        line = trace(back, node)
        if len(line) < 2 or (avoid and shared_road({"lines": [line]}, avoid) > BACKTRACK_PCT):
            continue
        served = [q for q in places if km_to_lines(q["lat"], q["lon"], [line]) <= SERVE_KM]
        key = (len(served), -length)
        if len(served) >= MIN_SERVED and (best is None or key > best[0]):
            best = (key, name, p, line, served, length)
    return best and best[1:]


def suggestions(routes, places, graph, hubs):
    """Each suggestion takes its places off the list, so no place is counted twice."""
    out, left = [], [p for p in places if p["group"] == "none"]

    def add(kind, id, on, title, reason, check, evidence, served=(), path=None):
        out.append({"id": f"osm-{id}", "kind": kind, "routes": on, "title": title, "reason": reason, "check": check,
                    "evidence": evidence, "path": path, "places": [[p["name"], p["lat"], p["lon"]] for p in served]})

    def run(length):
        ride, buses = buses_needed(length)
        return {"One-way trip": f"{ride} min", f"Buses, one every {EVERY_MIN} min": str(buses)}

    pairs = []
    for i, a in enumerate(routes):
        for b in routes[i + 1:]:
            share, gone, keep = max((shared_road(a, b), a["route_id"], b["route_id"]),
                                    (shared_road(b, a), b["route_id"], a["route_id"]))
            pairs.append({"routes": [gone, keep], "shared_pct": round(share)})
            if share >= MERGE_PCT:
                add("Merge", f"merge:{gone}:{keep}", [gone, keep], f"Check merging {gone} into {keep}",
                    f"{share:.0f}% of {gone} runs on the same road as {keep}.",
                    "Who uses the part that is not shared, and how full both routes are.",
                    {"Shared road": f"{share:.0f}%"})

    for p in sorted((p for p in places if p["group"] == "route" and p["stop_km"] > STOP_KM), key=lambda p: -p["stop_km"]):
        r = min(routes, key=lambda r: km_to_lines(p["lat"], p["lon"], r["lines"]))
        away = km_to_lines(p["lat"], p["lon"], r["lines"])
        add("Add a stop", f"stop:{r['route_id']}:{p['name']}", [r["route_id"]], f"{r['route_id']}: add a stop at {p['name']}",
            f"Route {r['route_id']} passes {'through' if away < .1 else f'{away * 1000:.0f} m from'} {p['name']}, "
            f"but the nearest mapped stop is {p['stop_km']:.1f} km away.",
            "The bus may already stop here without the stop being on the map. Ask the depot or visit.",
            {"Nearest mapped stop": f"{p['stop_km']:.1f} km", "Extra road": "None"}, [p])

    centre = next(iter(hubs.values()))
    for r in routes:
        end = max((q for line in r["lines"] for q in (line[0], line[-1])), key=lambda q: km(q, centre))
        node, off = graph.snap(*end)
        found = off <= SERVE_KM and best_path(graph, [("", node)], left, EXTEND_KM, avoid=r)
        if not found:
            continue
        _, last, line, served, length = found
        left = [p for p in left if p not in served]
        more = buses_needed(r["length_km"] + length)[1] - buses_needed(r["length_km"])[1]
        add("Extend", f"extend:{r['route_id']}:{last['name']}", [r["route_id"]], f"Extend {r['route_id']} to {last['name']}",
            f"{length:.1f} km more road from the end of {r['route_id']} would reach {listed([p['name'] for p in served])}. "
            f"None of them has a mapped bus stop within {STOP_KM:.0f} km.",
            "Whether the road is wide enough for a bus, and whether another APSRTC route already goes there.",
            {"Extra road": f"{length:.1f} km", "Places reached": str(len(served)),
             "Extra buses": f"{more}, for one every {EVERY_MIN} min"}, served, line)

    while found := best_path(graph, list(hubs_on(graph, hubs)), left, NEW_KM):
        name, last, line, served, length = found
        left = [p for p in left if p not in served]
        add("New route", f"new:{name}:{last['name']}", [], f"{name.replace(' Bus Station', '').replace('Vijayawada (PNBS)', 'PNBS')} to {last['name']}",
            f"A {length:.1f} km route from {name} would reach {len(served)} places with no mapped bus: {listed([p['name'] for p in served])}.",
            "Whether an APSRTC bus already runs here, whether the road is wide enough, and how many people would use it.",
            {"Length": f"{length:.1f} km", "Places reached": str(len(served)), **run(length)}, served, line)
        out[-1]["length_km"] = round(length, 1)
    for p in left:
        p["left"] = True  # too far from a main road, or alone
    return out, sorted(pairs, key=lambda p: -p["shared_pct"])


def hubs_on(graph, hubs):
    for name, at in hubs.items():
        node, off = graph.snap(*at)
        if off <= SERVE_KM:
            yield name, node


def load(path=PLAN):
    return json.loads(path.read_text())


def build(routes, folder=OSM):
    """routes: [{route_id, length_km, lines}], only those mapped in OSM."""
    all_lines = [line for r in routes for line in r["lines"]]
    stops = np.array([s[:2] for s in elements("area_stops", folder)])

    def to_stop(lat, lon):
        return float(np.hypot(*((stops - (lat, lon)) * (KM_LAT, KM_LON)).T).min())

    def group(route_km, limit, stop_km):
        return "route" if route_km <= limit else "stop" if stop_km <= STOP_KM else "none"

    raw = json.loads((folder / "roads.json").read_text())["elements"]
    ways = [([[p["lat"], p["lon"]] for p in e["geometry"]], e["tags"]) for e in raw]
    graph = Graph([line for line, _ in ways])

    drawn, total, named = {"route": [], "stop": [], "none": []}, defaultdict(float), {}
    for line, tags in ways:
        if tags["highway"] not in ROADS:
            continue  # link and minor roads are used to find paths, not listed
        half = .5 if tags.get("oneway") == "yes" else 1  # a divided road is mapped once per direction
        name = tags.get("name:en") or tags.get("name") or tags.get("ref")
        if name == "Service Road":
            name = None  # a generic label shared by many separate roads
        for part in pieces(line):
            mid = part[len(part) // 2]
            g = group(km_to_lines(*mid, all_lines), ON_ROAD_KM, to_stop(*mid))
            drawn[g].append([[round(a, 5), round(b, 5)] for a, b in part])
            size = line_km(part) * half
            total[g] += size
            if name:
                road = named.setdefault(name.strip(), {"name": name.strip(), "kind": ROADS[tags["highway"]],
                                                       "km": 0, "none_km": 0, "lines": []})
                road["km"] += size
                if g == "none":
                    road["none_km"] += size
                    road["lines"].append(drawn[g][-1])

    places = []
    for lat, lon, tags in elements("places", folder):
        name = tags.get("name:en") or tags.get("name")
        if name:
            stop_km, route_km = to_stop(lat, lon), km_to_lines(lat, lon, all_lines)
            places.append({"name": name.strip(), "kind": tags["place"], "lat": lat, "lon": lon, "stop_km": round(stop_km, 2),
                           "route_km": round(route_km, 2), "group": group(route_km, PASS_KM, stop_km)})
    at = {e["id"]: (e["lat"], e["lon"]) for e in json.loads((folder / "area_stops.json").read_text())["elements"] if "lat" in e}
    found, pairs = suggestions(routes, places, graph, {name: at[i] for i, name in HUBS.items()})
    roads = sorted((r for r in named.values() if r["none_km"] >= 1), key=lambda r: -r["none_km"])
    for r in roads:
        r["km"], r["none_km"] = round(r["km"], 1), round(r["none_km"], 1)
    return {"stops": stops.tolist(), "places": sorted(places, key=lambda p: -p["stop_km"]), "roads": roads,
            "road_lines": drawn, "road_km": {k: round(v, 1) for k, v in total.items()}, "pairs": pairs, "suggestions": found}
