"""What-if scenario injector (CLI + importable) without retraining.

Reads data/bus_daily_readings.csv, writes a modified COPY to
data/scenarios/<name>.csv (never modifying the original), rebuilds causal
features and scores using the existing trained model, and writes
outputs/scenario/<name>_risk.parquet.

Example:
    python -m fleet_engine.inject_scenario --name bus014_drift --bus BUS-014 \
        --start-day 340 --days 10 \
        --set coolant_temp_c=+4 oil_pressure_kpa=-30 battery_voltage=-0.6
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from fleet_engine.config import (
    DATA_DIR,
    DATA_PATH,
    ID_COL,
    MODELS_DIR,
    OUTPUTS_DIR,
    RISK_TABLE_PATH,
    TIME_COL,
)
from fleet_engine.features import build_feature_table
from fleet_engine.score import THRESHOLDS_PATH, _extract_underlying_rf, score_dataframe

SCENARIOS_DATA_DIR: Path = DATA_DIR / "scenarios"
SCENARIOS_OUTPUT_DIR: Path = OUTPUTS_DIR / "scenario"


def parse_sensor_deltas(items: list[str]) -> dict[str, float]:
    """Parse CLI --set key=value strings (e.g. coolant_temp_c=+4) into floats."""
    deltas: dict[str, float] = {}
    for raw in items:
        if "=" not in raw:
            raise ValueError(f"Invalid --set entry '{raw}'. Expected sensor=delta.")
        sensor, val_str = raw.split("=", 1)
        sensor = sensor.strip()
        if not sensor:
            raise ValueError(f"Empty sensor name in --set '{raw}'.")
        deltas[sensor] = float(val_str.strip())
    return deltas


def inject_scenario_data(
    raw_df: pd.DataFrame,
    bus_id: str,
    start_day: int,
    days: int,
    deltas: dict[str, float],
) -> pd.DataFrame:
    """Return a COPY of raw_df with a linear 0->delta ramp applied to one bus."""
    if days < 1:
        raise ValueError(f"days must be >= 1, got {days}")

    modified = raw_df.copy(deep=True)
    if bus_id not in set(modified[ID_COL].unique()):
        raise ValueError(f"Bus '{bus_id}' not found in dataset.")

    for col in deltas:
        if col not in modified.columns:
            raise ValueError(f"Sensor column '{col}' not found in dataset.")

    end_day = start_day + days - 1
    mask = (
        (modified[ID_COL] == bus_id)
        & (modified[TIME_COL] >= start_day)
        & (modified[TIME_COL] <= end_day)
    )
    if not mask.any():
        raise ValueError(
            f"No rows found for bus '{bus_id}' in days [{start_day}, {end_day}]."
        )

    day_vals = modified.loc[mask, TIME_COL].to_numpy(dtype=float)
    if days == 1:
        ramp = np.ones_like(day_vals, dtype=float)
    else:
        ramp = (day_vals - float(start_day)) / float(days - 1)

    for col, full_delta in deltas.items():
        base_vals = modified.loc[mask, col].to_numpy(dtype=float)
        modified.loc[mask, col] = np.round(base_vals + ramp * float(full_delta), 4)

    return modified


def _load_thresholds(thresholds_path: Path = THRESHOLDS_PATH) -> tuple[float, float]:
    """Load saved validation risk-band thresholds from outputs/risk_thresholds.json."""
    if not thresholds_path.exists():
        raise FileNotFoundError(
            f"Thresholds file not found at {thresholds_path}. Run `python -m fleet_engine.score` first."
        )
    payload = json.loads(thresholds_path.read_text(encoding="utf-8"))
    return float(payload["high_threshold"]), float(payload["medium_threshold"])


def run_scenario(
    bus_id: str,
    start_day: int,
    days: int,
    deltas: dict[str, float],
    name: str | None = None,
    data_path: Path = DATA_PATH,
    models_dir: Path = MODELS_DIR,
    risk_table_path: Path = RISK_TABLE_PATH,
    thresholds_path: Path = THRESHOLDS_PATH,
    scenarios_data_dir: Path = SCENARIOS_DATA_DIR,
    scenarios_output_dir: Path = SCENARIOS_OUTPUT_DIR,
) -> dict[str, Any]:
    """Create scenario CSV copy, score with existing model (no retrain), return summary."""
    scenario_name = name or f"{bus_id}_day{start_day}_{days}d"
    end_day = start_day + days - 1

    raw_df = pd.read_csv(data_path)
    scenario_raw_df = inject_scenario_data(raw_df, bus_id, start_day, days, deltas)

    scenario_csv_path = scenarios_data_dir / f"{scenario_name}.csv"
    scenarios_data_dir.mkdir(parents=True, exist_ok=True)
    scenario_raw_df.to_csv(scenario_csv_path, index=False)

    # Features & scoring are strictly per-bus, so build/score only the target bus
    bus_orig_raw = raw_df.loc[raw_df[ID_COL] == bus_id].copy()
    bus_scen_raw = scenario_raw_df.loc[scenario_raw_df[ID_COL] == bus_id].copy()

    feature_cols = joblib.load(models_dir / "feature_cols.joblib")
    rf_cal = joblib.load(models_dir / "rf_calibrated.joblib")
    rf_fallback = joblib.load(models_dir / "rf_tuned_fit.joblib")
    underlying_rf = _extract_underlying_rf(rf_cal, rf_fallback)
    high_thresh, medium_thresh = _load_thresholds(thresholds_path)

    scen_features = build_feature_table(bus_scen_raw, drop_incomplete_horizon=False)
    window_features = scen_features.loc[
        (scen_features[TIME_COL] >= start_day) & (scen_features[TIME_COL] <= end_day)
    ].reset_index(drop=True)
    if window_features.empty:
        raise ValueError(
            f"No scorable rows remain for {bus_id} in days [{start_day}, {end_day}] "
            "(check WARMUP_DAYS or breakdown==1 rows)."
        )

    scenario_risk_df = score_dataframe(
        target_df=window_features,
        feature_cols=feature_cols,
        calibrated_model=rf_cal,
        underlying_rf=underlying_rf,
        high_thresh=high_thresh,
        medium_thresh=medium_thresh,
    )

    scenario_parquet_path = scenarios_output_dir / f"{scenario_name}_risk.parquet"
    scenarios_output_dir.mkdir(parents=True, exist_ok=True)
    scenario_risk_df.to_parquet(scenario_parquet_path, index=False)

    # Fetch "before" row at the peak ramp day (latest scored day in window)
    eval_day = int(scenario_risk_df[TIME_COL].max())
    after_row = scenario_risk_df.loc[scenario_risk_df[TIME_COL] == eval_day].iloc[0].to_dict()

    before_row: dict[str, Any] | None = None
    if risk_table_path.exists():
        base_risk = pd.read_parquet(risk_table_path)
        match = base_risk.loc[
            (base_risk[ID_COL] == bus_id) & (base_risk[TIME_COL] == eval_day)
        ]
        if not match.empty:
            before_row = match.iloc[0].to_dict()

    if before_row is None:
        orig_features = build_feature_table(bus_orig_raw, drop_incomplete_horizon=False)
        orig_eval = orig_features.loc[orig_features[TIME_COL] == eval_day].reset_index(drop=True)
        orig_scored = score_dataframe(
            target_df=orig_eval,
            feature_cols=feature_cols,
            calibrated_model=rf_cal,
            underlying_rf=underlying_rf,
            high_thresh=high_thresh,
            medium_thresh=medium_thresh,
        )
        before_row = orig_scored.iloc[0].to_dict()

    return {
        "name": scenario_name,
        "bus_id": bus_id,
        "eval_day": eval_day,
        "scenario_csv_path": scenario_csv_path,
        "scenario_parquet_path": scenario_parquet_path,
        "before": before_row,
        "after": after_row,
    }


def _print_comparison(summary: dict[str, Any]) -> None:
    before = summary["before"]
    after = summary["after"]
    print(f"Scenario: {summary['name']} | Bus: {summary['bus_id']} | Day: {summary['eval_day']}")
    print(f"  Scenario CSV:     {summary['scenario_csv_path']}")
    print(f"  Scenario Parquet: {summary['scenario_parquet_path']}")
    print("")
    print("  BEFORE:")
    print(f"    Risk Score: {before['risk_score']:.1f} ({before['risk_band']})")
    print(f"    Reason 1:   {before['top_reason_1']}")
    print(f"    Reason 2:   {before['top_reason_2']}")
    print(f"    Reason 3:   {before['top_reason_3']}")
    print("  AFTER:")
    print(f"    Risk Score: {after['risk_score']:.1f} ({after['risk_band']})")
    print(f"    Reason 1:   {after['top_reason_1']}")
    print(f"    Reason 2:   {after['top_reason_2']}")
    print(f"    Reason 3:   {after['top_reason_3']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inject a linear sensor-drift scenario into a COPY of bus_daily_readings.csv."
    )
    parser.add_argument("--name", default=None, help="Scenario name for output files.")
    parser.add_argument("--bus", required=True, help="Target bus_id (e.g. BUS-014).")
    parser.add_argument("--start-day", type=int, required=True, help="First day of ramp.")
    parser.add_argument("--days", type=int, required=True, help="Ramp window length in days.")
    parser.add_argument(
        "--set",
        nargs="+",
        required=True,
        dest="sets",
        help="Sensor delta pairs (e.g. coolant_temp_c=+4 oil_pressure_kpa=-30).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    deltas = parse_sensor_deltas(args.sets)
    summary = run_scenario(
        bus_id=args.bus,
        start_day=args.start_day,
        days=args.days,
        deltas=deltas,
        name=args.name,
    )
    _print_comparison(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
