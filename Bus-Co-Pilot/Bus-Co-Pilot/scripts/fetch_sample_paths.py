"""Fetch road paths for the sample routes from the public OSRM demo router (run once).

Used only to draw the lines on the map. Route lengths and all KPIs stay as they are.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.make_route_data import SAMPLE, STOP  # noqa: E402

nodes = {e["id"]: e for e in json.loads((ROOT / "data/osm/stops.json").read_text())["elements"]}
out = {}
for rid, keys in SAMPLE.items():
    pts = ";".join(f"{nodes[STOP[k]]['lon']},{nodes[STOP[k]]['lat']}" for k in keys.split())
    url = f"https://router.project-osrm.org/route/v1/driving/{pts}?overview=full&geometries=geojson&continue_straight=false"
    req = urllib.request.Request(url, headers={"User-Agent": "bus-route-poc/0.1"})
    route = json.load(urllib.request.urlopen(req, timeout=20))["routes"][0]
    out[rid] = [[lat, lon] for lon, lat in route["geometry"]["coordinates"]]
    print(rid, len(out[rid]), "points", round(route["distance"] / 1000, 1), "km")
    time.sleep(1)
(ROOT / "data/osm/sample_paths.json").write_text(json.dumps(out))
