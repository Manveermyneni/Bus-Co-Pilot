"""Load and validate the five route tables. Swap the CSVs for real depot exports."""
from pathlib import Path

import pandas as pd

ROUTE_DIR = Path(__file__).resolve().parent.parent / "data" / "routes"
SLOTS = ["Early 05-07", "AM peak 07-10", "Midday 10-16", "PM peak 16-20", "Night 20-23"]
REQUIRED = {
    "stops": ["stop_id", "stop_name", "lat", "lon"],
    "routes": ["route_id", "route_name", "length_km", "source"],
    "route_stops": ["route_id", "seq", "stop_id"],
    "route_shapes": ["route_id", "part", "lat", "lon"],
    "trips": ["trip_id", "route_id", "bus_id", "day", "slot", "delay_min",
              "seats", "boardings", "passenger_km", "cost_inr"],
}


def load_tables(folder=ROUTE_DIR) -> dict:
    tables = {}
    for name, cols in REQUIRED.items():
        df = pd.read_csv(Path(folder) / f"{name}.csv", dtype={"route_id": str})
        missing = set(cols) - set(df.columns)
        if missing:
            raise ValueError(f"{name}.csv is missing columns: {sorted(missing)}")
        if df[cols].isna().any().any():
            raise ValueError(f"{name}.csv has empty values in required columns")
        tables[name] = df
    trips = tables["trips"]
    for col, known in [("route_id", set(tables["routes"].route_id)), ("slot", set(SLOTS))]:
        unknown = set(trips[col]) - known
        if unknown:
            raise ValueError(f"trips.csv has unknown {col}: {sorted(unknown)}")
    if trips.trip_id.duplicated().any():
        raise ValueError("trips.csv has duplicate trip_id values")
    unknown = set(tables["route_stops"].stop_id) - set(tables["stops"].stop_id)
    if unknown:
        raise ValueError(f"route_stops.csv has unknown stop_id: {sorted(unknown)}")
    return tables
