"""Generate synthetic fleet operations tables in data/fleet/.

Usage:
    python -m fleet_engine.make_ops_data

All outputs are SYNTHETIC and seeded via fleet_engine.config.RANDOM_STATE.
Placeholder specifications (tank_capacity_l, OEM_OIL_INTERVAL_KM) must be
confirmed with APSRTC / workshop manuals before operational use.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from fleet_engine.config import (
    BUS_MASTER_PATH,
    BUS_MODELS,
    DATA_PATH,
    DEFAULT_ROUTE_SPEED_KMPH,
    DEPOT_NAMES,
    DUTY_ROSTER_PATH,
    FLEET_OPS_DIR,
    FLEET_OPS_README_PATH,
    FUEL_LOG_PATH,
    OEM_OIL_INTERVAL_KM,
    OEM_OIL_MIN_INTERVAL_KM,
    OPS_FUEL_NOISE_STD_FRAC,
    OPS_INITIAL_TANK_MAX_FRAC,
    OPS_INITIAL_TANK_MIN_FRAC,
    OPS_KM_NOISE_STD_FRAC,
    OPS_REFUEL_TRIGGER_FRAC,
    OPS_SERVICE_NOTE,
    OPS_SPARE_PROB,
    OPS_SYNTHETIC_NOTE,
    OPS_TANK_NOTE,
    OSM_PLAN_PATH,
    RANDOM_STATE,
    ROUTE_SPEED_KMPH,
    SERVICE_LOG_PATH,
    WEAR_COOLANT_REF_C,
    WEAR_LOAD_REF_PCT,
    WEAR_OIL_PRESSURE_REF_KPA,
)


def load_osm_routes(osm_plan_path: Path = OSM_PLAN_PATH) -> list[dict]:
    """Load the real OSM routes (route_id, route_name, length_km) from osm_plan.json."""
    plan = json.loads(osm_plan_path.read_text(encoding="utf-8"))
    return [
        {
            "route_id": str(r["route_id"]),
            "route_name": str(r["route_name"]),
            "length_km": float(r["length_km"]),
        }
        for r in plan["routes"]
    ]


def build_bus_master(
    bus_ids: list[str],
    routes: list[dict],
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Create bus_master.csv balancing buses evenly across real OSM routes with staggered timings."""
    rows: list[dict] = []
    # Count per route so each bus on the same route gets a distinct staggered first departure
    route_slot: dict[str, int] = {r["route_id"]: 0 for r in routes}
    for idx, bid in enumerate(sorted(bus_ids)):
        spec = BUS_MODELS[idx % len(BUS_MODELS)]
        route = routes[idx % len(routes)]
        rid = str(route["route_id"])
        slot = route_slot[rid]
        route_slot[rid] += 1
        # Stagger departures every 15 min starting at 05:00
        total_min = 5 * 60 + slot * 15
        dep_hh, dep_mm = divmod(total_min % (24 * 60), 60)
        depot = DEPOT_NAMES[idx % len(DEPOT_NAMES)]
        rows.append(
            {
                "bus_id": bid,
                "bus_model": spec["bus_model"],
                "tank_capacity_l": float(spec["tank_capacity_l"]),
                "seats": int(spec["seats"]),
                "depot": depot,
                "assigned_route_id": rid,
                "assigned_route_length_km": route["length_km"],
                "first_departure_time": f"{dep_hh:02d}:{dep_mm:02d}",
                "data_note": OPS_TANK_NOTE,
            }
        )
    return pd.DataFrame(rows)


def build_duty_roster(
    readings_df: pd.DataFrame,
    bus_master_df: pd.DataFrame,
    route_lengths: dict[str, float],
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Create duty_roster.csv for days 0-364 tied directly to engine_hours deltas."""
    ordered = readings_df.sort_values(["bus_id", "day"]).reset_index(drop=True)
    route_by_bus = dict(zip(bus_master_df["bus_id"], bus_master_df["assigned_route_id"]))

    ordered["engine_hours_prev"] = ordered.groupby("bus_id")["engine_hours"].shift(1)
    raw_delta = ordered["engine_hours"] - ordered["engine_hours_prev"]
    first_day_hours = ordered.groupby("bus_id")["engine_hours"].transform(
        lambda s: float(s.diff().dropna().median()) if len(s.dropna()) > 1 else 14.0
    )
    running_hours = np.where(raw_delta.isna(), first_day_hours, np.maximum(0.0, raw_delta))
    ordered["running_hours"] = np.round(running_hours, 2)

    rows: list[dict] = []
    for r in ordered.itertuples(index=False):
        route_id = str(route_by_bus[r.bus_id])
        length_km = float(route_lengths[route_id])
        base_speed = float(ROUTE_SPEED_KMPH.get(route_id, DEFAULT_ROUTE_SPEED_KMPH))

        if int(r.breakdown) == 1:
            status = "in_workshop"
        elif float(rng.random()) < OPS_SPARE_PROB and float(r.running_hours) < 12.0:
            status = "spare"
        else:
            status = "on_duty"

        noise = float(rng.normal(1.0, OPS_KM_NOISE_STD_FRAC))
        noise = float(np.clip(noise, 0.85, 1.15))
        km_run = max(0.0, float(r.running_hours) * base_speed * noise)
        round_trips = km_run / (2.0 * length_km) if length_km > 0 else 0.0

        rows.append(
            {
                "bus_id": str(r.bus_id),
                "day": int(r.day),
                "route_id": route_id,
                "status": status,
                "running_hours": round(float(r.running_hours), 2),
                "km_run": round(km_run, 2),
                "round_trips": round(round_trips, 2),
                "data_note": OPS_SYNTHETIC_NOTE,
            }
        )
    return pd.DataFrame(rows)


def build_fuel_log(
    readings_df: pd.DataFrame,
    roster_df: pd.DataFrame,
    bus_master_df: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Create fuel_log.csv keeping tank_level_end_l strictly in [0, tank_capacity_l]."""
    merged = readings_df[["bus_id", "day", "fuel_rate_lph"]].merge(
        roster_df[["bus_id", "day", "running_hours"]], on=["bus_id", "day"], how="inner"
    )
    merged = merged.sort_values(["bus_id", "day"]).reset_index(drop=True)
    cap_by_bus = dict(zip(bus_master_df["bus_id"], bus_master_df["tank_capacity_l"]))

    rows: list[dict] = []
    for bid, grp in merged.groupby("bus_id", sort=False):
        cap = float(cap_by_bus[bid])
        level = float(cap * rng.uniform(OPS_INITIAL_TANK_MIN_FRAC, OPS_INITIAL_TANK_MAX_FRAC))
        for r in grp.itertuples(index=False):
            noise = float(np.clip(rng.normal(1.0, OPS_FUEL_NOISE_STD_FRAC), 0.9, 1.1))
            litres_used = max(0.0, float(r.fuel_rate_lph) * float(r.running_hours) * noise)

            # Cap single-day burn at tank capacity (representing mid-shift depot refuel)
            litres_filled = 0.0
            if litres_used > level:
                # Top up first so tank never goes negative; handle >cap daily burn cleanly
                topup = min(cap - level, max(0.0, cap - level))
                litres_filled += topup
                level += topup
                if litres_used > level:
                    # Mid-shift fill covers excess consumption cleanly without exceeding capacity
                    extra_used = litres_used - level
                    litres_filled += extra_used
                    level = 0.0
                else:
                    level -= litres_used
            else:
                level -= litres_used

            # Refuel at end of day when tank is low
            if level < OPS_REFUEL_TRIGGER_FRAC * cap:
                fill = cap - level
                litres_filled += fill
                level = cap

            level = float(np.clip(level, 0.0, cap))
            rows.append(
                {
                    "bus_id": str(bid),
                    "day": int(r.day),
                    "litres_used": round(litres_used, 2),
                    "litres_filled": round(litres_filled, 2),
                    "tank_level_end_l": round(level, 2),
                    "data_note": OPS_SYNTHETIC_NOTE,
                }
            )
    return pd.DataFrame(rows)


def build_service_log(
    readings_df: pd.DataFrame,
    roster_df: pd.DataFrame,
) -> pd.DataFrame:
    """Create service_log.csv with wear-driven oil changes strictly capped at OEM_OIL_INTERVAL_KM."""
    merged = readings_df[
        ["bus_id", "day", "engine_hours", "coolant_temp_c", "oil_pressure_kpa", "engine_load_pct"]
    ].merge(roster_df[["bus_id", "day", "km_run"]], on=["bus_id", "day"], how="inner")
    merged = merged.sort_values(["bus_id", "day"]).reset_index(drop=True)

    rows: list[dict] = []
    for bid, grp in merged.groupby("bus_id", sort=False):
        cum_km = 0.0
        last_service_km = 0.0
        wear_accum = 0.0
        n_days_since = 0

        for r in grp.itertuples(index=False):
            day_km = float(r.km_run)
            cum_km += day_km
            km_since_service = cum_km - last_service_km
            n_days_since += 1

            # Hidden wear signal from engine load, coolant heat, and oil-pressure drop
            heat_wear = max(0.0, (float(r.coolant_temp_c) - WEAR_COOLANT_REF_C) / 10.0)
            oil_wear = max(0.0, (WEAR_OIL_PRESSURE_REF_KPA - float(r.oil_pressure_kpa)) / 80.0)
            load_wear = max(0.0, (float(r.engine_load_pct) - WEAR_LOAD_REF_PCT) / 40.0)
            wear_accum += heat_wear + oil_wear + load_wear

            avg_wear = wear_accum / max(1, n_days_since)
            # Dynamic interval shortens under higher wear, strictly capped at OEM_OIL_INTERVAL_KM
            dynamic_interval = max(
                OEM_OIL_MIN_INTERVAL_KM,
                min(OEM_OIL_INTERVAL_KM, OEM_OIL_INTERVAL_KM / (1.0 + 0.6 * avg_wear)),
            )

            # Guarantee interval never exceeds OEM_OIL_INTERVAL_KM
            if km_since_service >= dynamic_interval or km_since_service >= OEM_OIL_INTERVAL_KM:
                service_km = round(min(cum_km, last_service_km + OEM_OIL_INTERVAL_KM), 2)
                rows.append(
                    {
                        "bus_id": str(bid),
                        "day": int(r.day),
                        "service_type": "engine_oil",
                        "engine_hours_at_service": round(float(r.engine_hours), 2),
                        "km_at_service": service_km,
                        "data_note": OPS_SERVICE_NOTE,
                    }
                )
                last_service_km = service_km
                wear_accum = 0.0
                n_days_since = 0

    return pd.DataFrame(rows)


def generate_ops_data(
    readings_path: Path = DATA_PATH,
    osm_plan_path: Path = OSM_PLAN_PATH,
    output_dir: Path = FLEET_OPS_DIR,
    seed: int = RANDOM_STATE,
) -> dict[str, pd.DataFrame]:
    """Generate and write all synthetic fleet operations CSV files to data/fleet/."""
    rng = np.random.default_rng(seed)
    readings_df = pd.read_csv(readings_path)
    routes = load_osm_routes(osm_plan_path)
    route_lengths = {r["route_id"]: r["length_km"] for r in routes}
    bus_ids = sorted(readings_df["bus_id"].astype(str).unique().tolist())

    output_dir.mkdir(parents=True, exist_ok=True)

    bus_master = build_bus_master(bus_ids, routes, rng)
    duty_roster = build_duty_roster(readings_df, bus_master, route_lengths, rng)
    fuel_log = build_fuel_log(readings_df, duty_roster, bus_master, rng)
    service_log = build_service_log(readings_df, duty_roster)

    bus_master.to_csv(output_dir / BUS_MASTER_PATH.name, index=False)
    duty_roster.to_csv(output_dir / DUTY_ROSTER_PATH.name, index=False)
    fuel_log.to_csv(output_dir / FUEL_LOG_PATH.name, index=False)
    service_log.to_csv(output_dir / SERVICE_LOG_PATH.name, index=False)

    readme = (
        "# Synthetic Fleet Operations Data (`data/fleet/`)\n\n"
        "> **ALL files in this folder are synthetic.** Generated by "
        "`python -m fleet_engine.make_ops_data`.\n\n"
        "- `bus_master.csv` — Bus model metadata and assigned real OSM route IDs from "
        "`data/osm_plan.json`. `tank_capacity_l` values are **PLACEHOLDER** — to confirm "
        "with APSRTC.\n"
        "- `duty_roster.csv` — Daily status (`on_duty`|`spare`|`in_workshop`), "
        "`running_hours` (delta of `engine_hours`), `km_run`, and `round_trips`.\n"
        "- `fuel_log.csv` — Daily synthetic `litres_used`, `litres_filled`, and "
        "`tank_level_end_l`.\n"
        "- `service_log.csv` — Wear-driven `engine_oil` services capped by "
        f"`OEM_OIL_INTERVAL_KM = {OEM_OIL_INTERVAL_KM:.0f}` km (**PLACEHOLDER** — to confirm "
        "with workshop manual).\n"
    )
    (output_dir / FLEET_OPS_README_PATH.name).write_text(readme, encoding="utf-8")

    return {
        "bus_master": bus_master,
        "duty_roster": duty_roster,
        "fuel_log": fuel_log,
        "service_log": service_log,
    }


if __name__ == "__main__":
    tables = generate_ops_data()
    for name, df in tables.items():
        print(f"Wrote {name}.csv: {len(df)} rows")
