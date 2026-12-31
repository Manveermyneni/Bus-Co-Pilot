"""Reading the OpenStreetMap extracts, and distances near Vijayawada."""
import json
from pathlib import Path

import numpy as np

OSM = Path(__file__).resolve().parent.parent / "data" / "osm"
KM_LAT, KM_LON = 111.2, 106.6  # km per degree near Vijayawada


def elements(name, folder=OSM):
    out = []
    for e in json.loads((Path(folder) / f"{name}.json").read_text())["elements"]:
        at = e.get("center", e)
        if "lat" in at:
            out.append((at["lat"], at["lon"], e.get("tags", {})))
    return out


def km_to_lines(lat, lon, lines):
    """Shortest distance from a point to any of the drawn lines, in km."""
    best = np.inf
    for line in lines:
        p = (np.array(line, float) - (lat, lon)) * (KM_LAT, KM_LON)
        a, d = p[:-1], np.diff(p, axis=0)
        t = np.clip(-(a * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
        best = min(best, np.hypot(*(a + t[:, None] * d).T).min())
    return float(best)
