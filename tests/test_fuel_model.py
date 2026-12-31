"""Tests for causal quantile fuel model (fleet_engine.fuel_model)."""

from __future__ import annotations

import pandas as pd

from fleet_engine.config import BUS_MASTER_PATH, DATA_PATH, DUTY_ROSTER_PATH, FUEL_LOG_PATH
from fleet_engine.fuel_model import (
    FEATURE_COLS,
    FUEL_FORECAST_PATH,
    FUEL_REPORT_PATH,
    build_fuel_feature_table,
)


def test_fuel_features_have_no_future_leakage():
    readings = pd.read_csv(DATA_PATH)
    roster = pd.read_csv(DUTY_ROSTER_PATH)
    fuel = pd.read_csv(FUEL_LOG_PATH)

    bus = "BUS-001"
    r1 = readings.loc[readings["bus_id"] == bus].copy()
    o1 = roster.loc[roster["bus_id"] == bus].copy()
    f1 = fuel.loc[fuel["bus_id"] == bus].copy()

    # Corrupt future days (> 120) heavily
    r2, o2, f2 = r1.copy(), o1.copy(), f1.copy()
    r2.loc[r2["day"] > 120, ["engine_load_pct", "coolant_temp_c", "oil_pressure_kpa"]] = 999.0
    o2.loc[o2["day"] > 120, "km_run"] = 9999.0
    f2.loc[f2["day"] > 120, "litres_used"] = 9999.0

    feat1 = build_fuel_feature_table(r1, o1, f1)
    feat2 = build_fuel_feature_table(r2, o2, f2)

    check1 = feat1.loc[feat1["day"] == 120, FEATURE_COLS].reset_index(drop=True)
    check2 = feat2.loc[feat2["day"] == 120, FEATURE_COLS].reset_index(drop=True)
    pd.testing.assert_frame_equal(check1, check2)


def test_fuel_forecast_outputs_and_report_exist():
    assert FUEL_FORECAST_PATH.exists(), "Run `python -m fleet_engine.fuel_model`"
    assert FUEL_REPORT_PATH.exists(), "Run `python -m fleet_engine.fuel_model`"

    fc = pd.read_parquet(FUEL_FORECAST_PATH)
    master = pd.read_csv(BUS_MASTER_PATH)
    assert len(fc) == len(master)
    assert (fc["p10_litres"] <= fc["p50_litres"] + 1e-6).all()
    assert (fc["p50_litres"] <= fc["p90_litres"] + 1e-6).all()
    assert (fc["projected_tank_end_l"] >= 0.0).all()
    assert (fc["refuel_needed_by_day"] > fc["as_of_day"]).all()
    assert "fuel_anomaly" in fc.columns

    report = FUEL_REPORT_PATH.read_text(encoding="utf-8").lower()
    for term in ("synthetic", "mae", "mape", "coverage", "bootstrap"):
        assert term in report, f"Missing '{term}' in fuel_report.md"
