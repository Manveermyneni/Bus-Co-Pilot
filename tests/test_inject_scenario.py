"""Unit tests for src/inject_scenario.py."""

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from fleet_engine.config import DATA_PATH
from fleet_engine.inject_scenario import inject_scenario_data, parse_sensor_deltas, run_scenario


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_parse_sensor_deltas():
    parsed = parse_sensor_deltas(
        ["coolant_temp_c=+4", "oil_pressure_kpa=-30", "battery_voltage=-0.6"]
    )
    assert parsed == {
        "coolant_temp_c": 4.0,
        "oil_pressure_kpa": -30.0,
        "battery_voltage": -0.6,
    }


def test_linear_ramp_only_touches_target_bus_and_window():
    df = pd.read_csv(DATA_PATH)
    deltas = {"coolant_temp_c": 4.0, "oil_pressure_kpa": -30.0}
    out = inject_scenario_data(df, bus_id="BUS-014", start_day=340, days=10, deltas=deltas)

    # Other buses are untouched
    other_orig = df.loc[df["bus_id"] != "BUS-014"].reset_index(drop=True)
    other_out = out.loc[out["bus_id"] != "BUS-014"].reset_index(drop=True)
    pd.testing.assert_frame_equal(other_orig, other_out)

    # Target bus at start_day has 0 change; at start_day + 9 has full change
    b_orig = df.loc[df["bus_id"] == "BUS-014"].set_index("day")
    b_out = out.loc[out["bus_id"] == "BUS-014"].set_index("day")
    assert np.isclose(b_out.loc[340, "coolant_temp_c"] - b_orig.loc[340, "coolant_temp_c"], 0.0)
    assert np.isclose(b_out.loc[349, "coolant_temp_c"] - b_orig.loc[349, "coolant_temp_c"], 4.0)
    assert np.isclose(
        b_out.loc[349, "oil_pressure_kpa"] - b_orig.loc[349, "oil_pressure_kpa"], -30.0
    )


def test_run_scenario_does_not_modify_original_csv(tmp_path: Path):
    before_hash = _sha256(DATA_PATH)

    summary = run_scenario(
        bus_id="BUS-014",
        start_day=340,
        days=10,
        deltas={"coolant_temp_c": 4.0, "oil_pressure_kpa": -30.0, "battery_voltage": -0.6},
        name="pytest_scenario",
        scenarios_data_dir=tmp_path / "scenarios",
        scenarios_output_dir=tmp_path / "scenario_out",
    )

    after_hash = _sha256(DATA_PATH)
    assert before_hash == after_hash
    assert summary["scenario_csv_path"].exists()
    assert summary["scenario_parquet_path"].exists()

    scen_df = pd.read_parquet(summary["scenario_parquet_path"])
    assert len(scen_df) > 0
    for col in ("top_reason_1", "top_reason_2", "top_reason_3"):
        assert scen_df[col].notna().all()
