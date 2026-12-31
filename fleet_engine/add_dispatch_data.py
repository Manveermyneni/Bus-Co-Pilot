"""Generate synthetic bus GPS positions and roster for Phase 2 dispatch support.

Creates:
- data/bus_positions.csv (bus_id, timestamp, lat, lon, speed_kmph)
- data/roster.csv (bus_id, status: on_duty|spare|in_workshop)

Does NOT modify any engine ML data or labels.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from fleet_engine.config import (
    BUS_POSITIONS_PATH,
    DATA_PATH,
    DEPOT_LAT,
    DEPOT_LON,
    DEPOT_SPREAD_DEG,
    ID_COL,
    RANDOM_STATE,
    ROSTER_PATH,
)


def generate_dispatch_data(
    engine_data_path: Path = DATA_PATH,
    positions_path: Path = BUS_POSITIONS_PATH,
    roster_path: Path = ROSTER_PATH,
    depot_lat: float = DEPOT_LAT,
    depot_lon: float = DEPOT_LON,
    spread_deg: float = DEPOT_SPREAD_DEG,
    random_state: int = RANDOM_STATE,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate latest-day GPS pings around the depot and a bus duty roster."""
    rng = np.random.default_rng(random_state)
    buses = sorted(pd.read_csv(engine_data_path, usecols=[ID_COL])[ID_COL].unique().tolist())

    # Assign roster: ~70% on_duty, ~20% spare, ~10% in_workshop
    statuses = rng.choice(
        ["on_duty", "spare", "in_workshop"],
        size=len(buses),
        p=[0.70, 0.20, 0.10],
    )
    roster_df = pd.DataFrame({ID_COL: buses, "status": statuses})

    base_ts = datetime(2026, 12, 22, 8, 0, 0, tzinfo=timezone.utc)
    pos_rows: list[dict[str, object]] = []
    for bus_id, status in zip(buses, statuses):
        if status == "spare":
            # Spares sit closer to the depot
            lat = depot_lat + float(rng.normal(0.0, spread_deg * 0.18))
            lon = depot_lon + float(rng.normal(0.0, spread_deg * 0.18))
            speed = 0.0
        elif status == "in_workshop":
            lat = depot_lat + float(rng.normal(0.0, spread_deg * 0.03))
            lon = depot_lon + float(rng.normal(0.0, spread_deg * 0.03))
            speed = 0.0
        else:
            lat = depot_lat + float(rng.uniform(-spread_deg, spread_deg))
            lon = depot_lon + float(rng.uniform(-spread_deg, spread_deg))
            speed = round(float(rng.uniform(12.0, 42.0)), 1)

        ping_ts = (base_ts + timedelta(minutes=int(rng.integers(0, 45)))).isoformat()
        pos_rows.append(
            {
                ID_COL: bus_id,
                "timestamp": ping_ts,
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "speed_kmph": speed,
            }
        )

    positions_df = pd.DataFrame(pos_rows)
    positions_path.parent.mkdir(parents=True, exist_ok=True)
    positions_df.to_csv(positions_path, index=False)

    roster_path.parent.mkdir(parents=True, exist_ok=True)
    roster_df.to_csv(roster_path, index=False)
    return positions_df, roster_df


if __name__ == "__main__":
    p_df, r_df = generate_dispatch_data()
    print(f"Saved {len(p_df)} positions to {BUS_POSITIONS_PATH}")
    print(f"Saved {len(r_df)} roster entries to {ROSTER_PATH}: {r_df['status'].value_counts().to_dict()}")
