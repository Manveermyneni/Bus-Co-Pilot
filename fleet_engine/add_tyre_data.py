"""Synthetic tyre-pressure generator (seeded, config-driven).

Creates data/bus_tyre_readings.csv and data/tyre_events.csv for the same 60 buses
across days 0-364. Does NOT touch engine telemetry or RandomForest labels.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from fleet_engine.config import (
    DATA_PATH,
    ID_COL,
    RANDOM_STATE,
    TIME_COL,
    TYRE_BASE_PRESSURE_KPA,
    TYRE_BASE_PRESSURE_STD_KPA,
    TYRE_DAILY_NOISE_STD_KPA,
    TYRE_DATA_PATH,
    TYRE_EVENTS_PATH,
    TYRE_EXTERNAL_PUNCTURE_COUNT,
    TYRE_FLAT_THRESHOLD_KPA,
    TYRE_NATURAL_LOSS_KPA_PER_DAY,
    TYRE_POSITIONS,
    TYRE_SLOW_LEAK_COUNT,
    TYRE_TOPUP_INTERVAL_MAX,
    TYRE_TOPUP_INTERVAL_MIN,
)


def generate_tyre_dataset(
    engine_data_path: Path = DATA_PATH,
    tyre_data_path: Path = TYRE_DATA_PATH,
    tyre_events_path: Path = TYRE_EVENTS_PATH,
    random_state: int = RANDOM_STATE,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate synthetic daily tyre pressures and planted leak/puncture events."""
    rng = np.random.default_rng(random_state)
    engine_df = pd.read_csv(engine_data_path, usecols=[ID_COL, TIME_COL])
    buses = sorted(engine_df[ID_COL].unique().tolist())
    days = sorted(int(d) for d in engine_df[TIME_COL].unique().tolist())
    n_days = len(days)
    max_day = max(days)

    # Per-bus base pressure (~800 kPa +/- 15)
    bus_base: dict[str, float] = {
        b: float(rng.normal(TYRE_BASE_PRESSURE_KPA, TYRE_BASE_PRESSURE_STD_KPA))
        for b in buses
    }

    # Generate clean baseline pressure trajectories with natural loss & depot top-ups
    pressure_map: dict[str, np.ndarray] = {}
    for b in buses:
        base = bus_base[b]
        mat = np.zeros((n_days, len(TYRE_POSITIONS)), dtype=float)
        for t_idx in range(len(TYRE_POSITIONS)):
            p = base
            next_topup = int(rng.integers(TYRE_TOPUP_INTERVAL_MIN, TYRE_TOPUP_INTERVAL_MAX + 1))
            for d in range(n_days):
                if d >= next_topup:
                    p = base
                    next_topup = d + int(
                        rng.integers(TYRE_TOPUP_INTERVAL_MIN, TYRE_TOPUP_INTERVAL_MAX + 1)
                    )
                else:
                    p = p - TYRE_NATURAL_LOSS_KPA_PER_DAY
                mat[d, t_idx] = max(0.0, p + float(rng.normal(0.0, TYRE_DAILY_NOISE_STD_KPA)))
        pressure_map[b] = mat

    events: list[dict[str, object]] = []

    # 1. Plant ~12 slow_leak events (4-8 kPa/day for 10-20 days until flat <300 kPa)
    slow_buses = rng.choice(buses, size=min(TYRE_SLOW_LEAK_COUNT, len(buses)), replace=False)
    for idx, b in enumerate(slow_buses):
        pos_idx = int(rng.integers(0, len(TYRE_POSITIONS)))
        pos_name = TYRE_POSITIONS[pos_idx]
        start_day = int(rng.integers(80, max_day - 45))
        duration = int(rng.integers(10, 21))
        loss_rate = float(rng.uniform(4.0, 8.0))

        # Apply progressive slow leak; after `duration` days it accelerates to flat (<300 kPa)
        p_cur = pressure_map[b][start_day, pos_idx]
        flat_day = min(max_day, start_day + duration)
        for d in range(start_day, flat_day):
            p_cur = max(TYRE_FLAT_THRESHOLD_KPA + 20.0, p_cur - loss_rate)
            pressure_map[b][d, pos_idx] = max(
                0.0, p_cur + float(rng.normal(0.0, TYRE_DAILY_NOISE_STD_KPA * 0.5))
            )
        # Drop below flat threshold on flat_day
        pressure_map[b][flat_day, pos_idx] = float(rng.uniform(120.0, 260.0))

        # Leave last 2 slow leaks pending so "Inspect before reuse" can be tested
        if idx >= len(slow_buses) - 2:
            status = "pending"
            res_day: int | None = None
        else:
            status = str(rng.choice(["repaired", "replaced", "inspected_ok"], p=[0.6, 0.25, 0.15]))
            res_day = min(max_day, flat_day + int(rng.integers(1, 4)))
            # Restore tyre pressure after resolution
            for d in range(res_day, n_days):
                if d == res_day:
                    pressure_map[b][d, pos_idx] = bus_base[b] + float(
                        rng.normal(0.0, TYRE_DAILY_NOISE_STD_KPA)
                    )

        events.append(
            {
                ID_COL: b,
                TIME_COL: flat_day,
                "leak_start_day": start_day,
                "tyre_position": pos_name,
                "cause": "slow_leak",
                "inspection_status": status,
                "resolution_day": res_day,
            }
        )

    # 2. Plant ~10 external_puncture events (near 0 within one day, no prior trend)
    # Include 2 repeats on already-affected bus/tyre within 180 days to exercise repeat-damage rule
    puncture_choices = list(rng.choice(buses, size=TYRE_EXTERNAL_PUNCTURE_COUNT - 2, replace=False))
    repeat_targets = [
        (str(events[0][ID_COL]), str(events[0]["tyre_position"]), int(events[0][TIME_COL]) + 60),
        (str(events[1][ID_COL]), str(events[1]["tyre_position"]), int(events[1][TIME_COL]) + 90),
    ]

    for idx, b in enumerate(puncture_choices):
        pos_idx = int(rng.integers(0, len(TYRE_POSITIONS)))
        pos_name = TYRE_POSITIONS[pos_idx]
        ev_day = int(rng.integers(90, max_day - 20))
        pressure_map[b][ev_day, pos_idx] = float(rng.uniform(5.0, 45.0))

        if idx >= len(puncture_choices) - 2:
            status = "pending"
            res_day = None
        else:
            status = str(rng.choice(["repaired", "replaced"], p=[0.65, 0.35]))
            res_day = min(max_day, ev_day + int(rng.integers(1, 4)))
            pressure_map[b][res_day, pos_idx] = bus_base[b] + float(
                rng.normal(0.0, TYRE_DAILY_NOISE_STD_KPA)
            )

        events.append(
            {
                ID_COL: b,
                TIME_COL: ev_day,
                "leak_start_day": ev_day,
                "tyre_position": pos_name,
                "cause": "external_puncture",
                "inspection_status": status,
                "resolution_day": res_day,
            }
        )

    for b, pos_name, ev_day in repeat_targets:
        ev_day = min(max_day - 10, ev_day)
        pos_idx = TYRE_POSITIONS.index(pos_name)
        pressure_map[b][ev_day, pos_idx] = float(rng.uniform(5.0, 45.0))
        res_day = min(max_day, ev_day + 2)
        pressure_map[b][res_day, pos_idx] = bus_base[b] + float(
            rng.normal(0.0, TYRE_DAILY_NOISE_STD_KPA)
        )
        events.append(
            {
                ID_COL: b,
                TIME_COL: ev_day,
                "leak_start_day": ev_day,
                "tyre_position": pos_name,
                "cause": "external_puncture",
                "inspection_status": "repaired",
                "resolution_day": res_day,
            }
        )

    # Build readings DataFrame
    rows: list[dict[str, object]] = []
    for b in buses:
        mat = pressure_map[b]
        for d_idx, d in enumerate(days):
            row: dict[str, object] = {ID_COL: b, TIME_COL: d}
            for p_idx, pos in enumerate(TYRE_POSITIONS):
                row[pos] = round(float(mat[d_idx, p_idx]), 1)
            rows.append(row)

    tyre_df = pd.DataFrame(rows)
    events_df = pd.DataFrame(events).sort_values([ID_COL, TIME_COL]).reset_index(drop=True)

    tyre_data_path.parent.mkdir(parents=True, exist_ok=True)
    tyre_df.to_csv(tyre_data_path, index=False)
    tyre_events_path.parent.mkdir(parents=True, exist_ok=True)
    events_df.to_csv(tyre_events_path, index=False)
    return tyre_df, events_df


if __name__ == "__main__":
    t_df, e_df = generate_tyre_dataset()
    print(f"Saved {len(t_df):,} tyre readings to {TYRE_DATA_PATH}")
    print(
        f"Saved {len(e_df)} tyre events to {TYRE_EVENTS_PATH} "
        f"(slow_leak={(e_df['cause']=='slow_leak').sum()}, "
        f"external_puncture={(e_df['cause']=='external_puncture').sum()}, "
        f"pending={(e_df['inspection_status']=='pending').sum()})"
    )
