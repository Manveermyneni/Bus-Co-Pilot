"""Build data/routes/ for Vijayawada from the OpenStreetMap extracts in data/osm/.

REAL (OpenStreetMap): stop names and locations; routes 5G, 16RR, 345 and GNT with their road shapes.
SAMPLE: routes S1-S8, invented here but running through real stops.
SYNTHETIC: every trip, passenger count, delay and cost, for all routes (fixed seed).

Problems are planted only on sample routes: S2 duplicates S1, S4 is crowded,
S3 is near-empty at night, S6 runs late in the evening peak.
"""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
OUT = DATA / "routes"
SLOTS = {"Early 05-07": 2, "AM peak 07-10": 5, "Midday 10-16": 5, "PM peak 16-20": 5, "Night 20-23": 2}
LOAD = {"Early 05-07": .38, "AM peak 07-10": .70, "Midday 10-16": .46, "PM peak 16-20": .68, "Night 20-23": .36}
REAL = {  # id: (OSM relation, name)
    "5G": (19352518, "Kaleswara Rao Market - Auto Nagar"),
    "16RR": (19365994, "Kaleswara Rao Market - Rajarajeswari Peta"),
    "345": (19365640, "Vijayawada - Amaravati Temple"),
    "GNT": (17386923, "Guntur - Vijayawada (Pallevelugu)")}
STOP = {  # short key: OSM node
    "pnbs": 10833796046, "market": 6566778569, "railway": 4360170391, "varadhi": 10833816499, "benz": 10833816491,
    "eenadu": 12862180030, "autonagar": 12994127654, "kanuru": 13944710469, "tadigadapa": 13944713581,
    "poranki": 13944713579, "penamaluru": 13944839676, "edupugallu": 13944839664, "kankipadu": 10833811971,
    "ramavarappadu": 10833816502, "gunadala": 11581140149, "nidamanuru": 11330388107, "budameru": 12854865825,
    "durgapuram": 9409621970, "esi": 4066539814, "gollapudi": 10833796056, "swathi": 10833796054,
    "kummaripalem": 13005750814, "guntupalle": 10833796058, "ibrahimpatnam": 10833796060, "nalugu": 13005750823,
    "cheruvu": 13005750815, "sitara": 13005750816, "church": 13005750817, "talkies": 11578427759,
    "guesthouse": 13944937291, "pvp": 13006798986, "sundarayya": 13013345635, "tadepalli": 13009018501,
    "police": 13006695745, "tenali": 10833811975}
SAMPLE = {
    "S1": "pnbs varadhi benz eenadu autonagar kanuru tadigadapa poranki",
    "S2": "railway pnbs varadhi benz eenadu autonagar kanuru tadigadapa",
    "S3": "pnbs market kummaripalem nalugu cheruvu sitara church",
    "S4": "railway talkies guesthouse pvp benz esi ramavarappadu nidamanuru",
    "S5": "pnbs market kummaripalem swathi gollapudi guntupalle ibrahimpatnam",
    "S6": "pnbs varadhi sundarayya tadepalli police tenali",
    "S7": "railway budameru durgapuram gunadala ramavarappadu",
    "S8": "benz kanuru poranki penamaluru edupugallu kankipadu"}
# Ordinary routes are set around APSRTC's published statewide averages for 2025-26
# (https://www.apsrtc.ap.gov.in/images/AT%20A%20Glance%20May26.pdf): 77.19% occupancy, Rs 65.86 per km.
COST_PER_KM = 65.86
BUSY = {"Early 05-07": .64, "AM peak 07-10": .82, "Midday 10-16": .71, "PM peak 16-20": .81, "Night 20-23": .57}
SHARE = {"Early 05-07": .10, "AM peak 07-10": .25, "Midday 10-16": .30, "PM peak 16-20": .27, "Night 20-23": .08}
ORDINARY = {  # id: trips a day, demand, extra delay in minutes
    "5G": (36, 1.01, .5), "16RR": (24, .93, .3), "345": (14, .98, .9), "GNT": (30, 1.0, .4),
    "S5": (22, .97, .3), "S7": (18, .86, 0), "S8": (16, .90, .2)}
WEEK = [1.07, 1.03, 1.02, 1.02, 1.05, .97, .84]  # Monday to Sunday; day 337 is taken as a Monday
SLOW_DAYS = (346, 359)  # two bad-traffic days
DEMAND = {"S1": .72, "S2": .58, "S3": .85, "S4": 1.32}  # all other routes: 1.0


def km(a, b):
    return math.hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 111.2 * math.cos(math.radians(16.5)))


def path_km(points):
    return sum(km(a, b) for a, b in zip(points, points[1:]))


def main():
    rng = np.random.default_rng(25)
    OUT.mkdir(parents=True, exist_ok=True)
    elements = [e for f in ("stops", "routes") for e in json.loads((DATA / f"osm/{f}.json").read_text())["elements"]]
    nodes = {e["id"]: e for e in elements if e["type"] == "node"}
    relations = {e["id"]: e for e in elements if e["type"] == "relation" and "geometry" in str(e)[:4000]}

    paths, shapes, routes = {}, [], []
    for rid, (rel, name) in REAL.items():
        members = relations[rel]["members"]
        paths[rid] = [m["ref"] for m in members if m["type"] == "node" and m["role"] == "platform"]
        ways = [[(p["lat"], p["lon"]) for p in m["geometry"]] for m in members if m["type"] == "way"]
        shapes += [(rid, i, *p) for i, w in enumerate(ways) for p in w]
        routes.append((rid, name, round(sum(map(path_km, ways)), 1), "OpenStreetMap"))
    drawn = json.loads((DATA / "osm/sample_paths.json").read_text())  # road paths, for the map only
    for rid, keys in SAMPLE.items():
        paths[rid] = [STOP[k] for k in keys.split()]
        pts = [(nodes[n]["lat"], nodes[n]["lon"]) for n in paths[rid]]
        shapes += [(rid, 0, *p) for p in drawn[rid]]
        ends = [nodes[n]["tags"]["name"].strip() for n in (paths[rid][0], paths[rid][-1])]
        routes.append((rid, f"{clean(ends[0])} - {clean(ends[1])} (sample)", round(1.25 * path_km(pts), 1), "Sample"))

    # OSM often maps one stop twice, once per side of the road. Join those within 500 m.
    label = {n: clean(nodes[n].get("tags", {}).get("name:en") or nodes[n].get("tags", {}).get("name") or "Unnamed stop")
             for p in paths.values() for n in p}
    at = {n: (nodes[n]["lat"], nodes[n]["lon"]) for n in label}
    first = {}
    for n in sorted(label):
        first[n] = next((m for m in first if first[m] == m and label[m] == label[n] != "Unnamed stop"
                         and km(at[m], at[n]) < .5), n)
    paths = {r: list(dict.fromkeys(first[n] for n in p)) for r, p in paths.items()}
    stops = [(n, label[n], *at[n]) for n in sorted(set(first.values()))]

    trips = []
    mix = np.random.default_rng(77)  # separate stream, so the demo routes' numbers stay put
    clock = np.random.default_rng(91)  # start times, again on their own stream
    week = np.tile(WEEK, 4) * mix.normal(1, .025, 28)
    week /= week.mean()  # busier and quieter days, same 28-day average
    for i, (rid, name, length, _) in enumerate(routes):
        for d, day in enumerate(range(337, 365)):  # last 28 days of bus_daily_readings.csv
            slow = 2.5 if day in SLOW_DAYS else 0
            k = 0
            for slot, count in SLOTS.items():
                rows = []
                for _ in range(count + (rid == "S3" and slot.startswith("Night"))):
                    load = LOAD[slot] * DEMAND.get(rid, 1) * rng.normal(1, .12)
                    late = rng.gamma(2, 1.4) - 1
                    if rid == "S3" and slot.startswith("Night"):
                        load *= .45
                    if rid == "S6" and slot.startswith("PM"):
                        late += 5
                    elif slot.startswith(("AM", "PM")):
                        late += .6 + slow
                    ride = rng.uniform(.35, .5) * length  # average passenger ride
                    rows.append((load, late, ride, length * rng.normal(52, 2) + 180))
                if rid in ORDINARY:  # replace with a service pattern of its own
                    daily, demand, delay = ORDINARY[rid]
                    n = max(1, round(daily * SHARE[slot] * (.8 if d % 7 == 6 else 1)))
                    peak = 1.2 if slot.startswith(("AM", "PM")) else 0
                    rows = [(BUSY[slot] * demand * mix.normal(1, .13), mix.gamma(2, 1.2) - 1 + delay + peak + slow,
                             mix.uniform(.35, .5) * length, length * mix.normal(COST_PER_KM, 2.5)) for _ in range(n)]
                opens, closes = (int(h) * 60 for h in slot.split()[-1].split("-"))
                gap = (closes - opens) / len(rows)
                for j, (load, late, ride, cost) in enumerate(rows):
                    start = int(opens + (j + clock.uniform(.1, .9)) * gap)  # spread through the slot
                    board = max(0, round(load * week[d] * 48 * length / ride))
                    trips.append((f"{rid}-{day}-{k:02d}", rid, f"BUS-{i * 5 + k % 5 + 1:03d}", day, slot, round(late, 1),
                                  48, board, round(board * ride, 1), round(cost), f"{start // 60:02d}:{start % 60:02d}"))
                    k += 1

    def write(name, rows, cols):
        pd.DataFrame(rows, columns=cols.split()).to_csv(OUT / f"{name}.csv", index=False)
    write("stops", stops, "stop_id stop_name lat lon")
    write("routes", routes, "route_id route_name length_km source")
    write("route_stops", [(r, i + 1, n) for r, p in paths.items() for i, n in enumerate(p)], "route_id seq stop_id")
    write("route_shapes", shapes, "route_id part lat lon")
    write("trips", trips, "trip_id route_id bus_id day slot delay_min seats boardings passenger_km cost_inr start_time")
    for r in routes:
        pts = [(nodes[n]["lat"], nodes[n]["lon"]) for n in paths[r[0]]]
        print(*r, f"stops={len(pts)} length/straight={r[2] / path_km(pts):.2f}")


def clean(name):
    """Tidy OSM spelling: 'Krishnalanka Varadhi Bus Stop ' -> 'Krishnalanka Varadhi'."""
    name = " ".join(name.replace(" ,", ",").split())
    for tail in (" City Bus Stop", " Bus Stop", " Bus stop", " bus stop"):
        name = name.removesuffix(tail)
    return "Vijayawada Bus Station (PNBS)" if name in ("APSRTC Departure Block", "APSRTC Arrival Block") else name


if __name__ == "__main__":
    main()
