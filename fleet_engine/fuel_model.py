"""Causal quantile fuel consumption forecasting model (Module 1 / Fleet Health).

Usage:
    python -m fleet_engine.fuel_model

Target:
    litres_used per bus per day (synthetic data in data/fleet/fuel_log.csv).

All historical features strictly use data up to day t - 1 (no future leakage).
Forecasts use HistGradientBoostingRegressor(loss="quantile") at 0.1, 0.5, 0.9.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from fleet_engine.config import (
    BASELINE_END_LAG,
    BASELINE_START_LAG,
    BOOTSTRAP_CI_LEVEL,
    BOOTSTRAP_N_RESAMPLES,
    BUS_MASTER_PATH,
    DATA_PATH,
    DUTY_ROSTER_PATH,
    FUEL_LOG_PATH,
    OUTPUTS_DIR,
    PURGE_GAP,
    RANDOM_STATE,
    REPORTS_DIR,
    TEST_START_DAY,
    TRAIN_END_DAY,
    WARMUP_DAYS,
)

FUEL_FORECAST_PATH: Path = OUTPUTS_DIR / "fuel_forecast.parquet"
FUEL_EVAL_PATH: Path = OUTPUTS_DIR / "fuel_daily_eval.parquet"
FUEL_REPORT_PATH: Path = REPORTS_DIR / "fuel_report.md"

QUANTILES: tuple[float, float, float] = (0.1, 0.5, 0.9)
FEATURE_COLS: list[str] = [
    "planned_km",
    "route_code",
    "last7_l_per_km",
    "recent_engine_load",
    "coolant_dev",
    "oil_pressure_dev",
    "engine_hours_prev",
    "day_of_week",
]
ANOMALY_BUFFER_LITRES: float = 10.0


def build_fuel_feature_table(
    readings_df: pd.DataFrame,
    roster_df: pd.DataFrame,
    fuel_df: pd.DataFrame,
    route_codes: dict[str, int] | None = None,
) -> pd.DataFrame:
    """Build strictly causal day-(t-1) features for predicting day-t litres_used."""
    df = (
        fuel_df[["bus_id", "day", "litres_used", "tank_level_end_l"]]
        .merge(
            roster_df[["bus_id", "day", "route_id", "km_run"]],
            on=["bus_id", "day"],
            how="inner",
        )
        .merge(
            readings_df[
                ["bus_id", "day", "engine_hours", "engine_load_pct", "coolant_temp_c", "oil_pressure_kpa"]
            ],
            on=["bus_id", "day"],
            how="inner",
        )
        .sort_values(["bus_id", "day"])
        .reset_index(drop=True)
    )

    if route_codes is None:
        unique_routes = sorted(df["route_id"].astype(str).unique().tolist())
        route_codes = {r: i for i, r in enumerate(unique_routes)}
    df["route_code"] = df["route_id"].astype(str).map(lambda r: route_codes.get(r, -1)).astype(int)
    df["planned_km"] = df["km_run"].astype(float)
    df["day_of_week"] = (df["day"].astype(int) % 7).astype(int)

    base_win = BASELINE_START_LAG - BASELINE_END_LAG + 1
    parts: list[pd.DataFrame] = []
    for _, grp in df.groupby("bus_id", sort=False):
        g = grp.copy()
        litres_prev = g["litres_used"].shift(1)
        km_prev = g["km_run"].shift(1)

        sum_l_7 = litres_prev.rolling(7, min_periods=1).sum()
        sum_km_7 = km_prev.rolling(7, min_periods=1).sum()
        g["last7_l_per_km"] = np.where(sum_km_7 > 0, sum_l_7 / sum_km_7, np.nan)
        g["baseline_7d_litres"] = litres_prev.rolling(7, min_periods=1).mean()

        g["recent_engine_load"] = g["engine_load_pct"].shift(1).rolling(7, min_periods=1).mean()
        g["engine_hours_prev"] = g["engine_hours"].shift(1)

        cool_base = g["coolant_temp_c"].shift(BASELINE_END_LAG).rolling(base_win, min_periods=5).mean()
        oil_base = g["oil_pressure_kpa"].shift(BASELINE_END_LAG).rolling(base_win, min_periods=5).mean()
        g["coolant_dev"] = g["coolant_temp_c"].shift(1) - cool_base
        g["oil_pressure_dev"] = g["oil_pressure_kpa"].shift(1) - oil_base
        parts.append(g)

    out = pd.concat(parts, ignore_index=True)
    return out


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> tuple[float, float]:
    mae = float(np.mean(np.abs(y_true - y_pred)))
    nz = y_true > 1e-6
    mape = float(np.mean(np.abs(y_true[nz] - y_pred[nz]) / y_true[nz]) * 100.0) if np.any(nz) else 0.0
    return mae, mape


def _bus_bootstrap_ci(
    df: pd.DataFrame,
    metric_fn,
    n_resamples: int = BOOTSTRAP_N_RESAMPLES,
    ci_level: float = BOOTSTRAP_CI_LEVEL,
    seed: int = RANDOM_STATE,
) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    bus_ids = df["bus_id"].unique()
    groups = {b: g for b, g in df.groupby("bus_id")}
    vals: list[float] = []
    for _ in range(n_resamples):
        sampled = rng.choice(bus_ids, size=len(bus_ids), replace=True)
        boot = pd.concat([groups[b] for b in sampled], ignore_index=True)
        vals.append(float(metric_fn(boot)))
    alpha = (1.0 - ci_level) / 2.0
    return float(np.quantile(vals, alpha)), float(np.quantile(vals, 1.0 - alpha))


def train_and_evaluate_fuel_model(
    readings_path: Path = DATA_PATH,
    roster_path: Path = DUTY_ROSTER_PATH,
    fuel_path: Path = FUEL_LOG_PATH,
    bus_master_path: Path = BUS_MASTER_PATH,
    report_path: Path = FUEL_REPORT_PATH,
    forecast_path: Path = FUEL_FORECAST_PATH,
    eval_path: Path = FUEL_EVAL_PATH,
    seed: int = RANDOM_STATE,
) -> dict:
    """Train quantile HGBR models, evaluate against baselines, and write outputs/reports."""
    readings_df = pd.read_csv(readings_path)
    roster_df = pd.read_csv(roster_path)
    fuel_df = pd.read_csv(fuel_path)
    bus_master_df = pd.read_csv(bus_master_path)

    feat_df = build_fuel_feature_table(readings_df, roster_df, fuel_df)
    usable = feat_df.loc[feat_df["day"] >= WARMUP_DAYS].dropna(subset=FEATURE_COLS + ["litres_used"]).copy()

    train_df = usable.loc[usable["day"] <= TRAIN_END_DAY].copy()
    test_df = usable.loc[usable["day"] >= TEST_START_DAY].copy()
    assert int(test_df["day"].min()) - int(train_df["day"].max()) >= PURGE_GAP + 1

    X_train = train_df[FEATURE_COLS]
    y_train = train_df["litres_used"].to_numpy(dtype=float)
    X_test = test_df[FEATURE_COLS]
    y_test = test_df["litres_used"].to_numpy(dtype=float)

    # Fit quantile HistGradientBoostingRegressor at 0.1, 0.5, 0.9
    models: dict[float, HistGradientBoostingRegressor] = {}
    preds: dict[float, np.ndarray] = {}
    for q in QUANTILES:
        model = HistGradientBoostingRegressor(
            loss="quantile",
            quantile=q,
            max_iter=200,
            learning_rate=0.06,
            max_depth=5,
            random_state=seed,
        )
        model.fit(X_train, y_train)
        models[q] = model
        preds[q] = np.clip(model.predict(X_test), 0.0, None)

    # Enforce monotonic quantiles p10 <= p50 <= p90
    sorted_q = np.sort(np.vstack([preds[0.1], preds[0.5], preds[0.9]]), axis=0)
    test_df["p10_litres"] = np.round(sorted_q[0], 2)
    test_df["p50_litres"] = np.round(sorted_q[1], 2)
    test_df["p90_litres"] = np.round(sorted_q[2], 2)

    # Baseline 2: fleet average L/km (from train set only) * planned_km
    train_pos_km = train_df["planned_km"].sum()
    fleet_avg_l_per_km = float(train_df["litres_used"].sum() / train_pos_km) if train_pos_km > 0 else 0.0
    test_df["baseline_fleet_lpk"] = np.round(test_df["planned_km"] * fleet_avg_l_per_km, 2)
    test_df["inside_10_90"] = (
        (test_df["litres_used"] >= test_df["p10_litres"])
        & (test_df["litres_used"] <= test_df["p90_litres"])
    )
    test_df["fuel_anomaly"] = test_df["litres_used"] > (test_df["p90_litres"] + ANOMALY_BUFFER_LITRES)

    # Headline metrics
    mae_hgbr, mape_hgbr = _compute_metrics(y_test, test_df["p50_litres"].to_numpy(dtype=float))
    mae_7d, mape_7d = _compute_metrics(y_test, test_df["baseline_7d_litres"].to_numpy(dtype=float))
    mae_lpk, mape_lpk = _compute_metrics(y_test, test_df["baseline_fleet_lpk"].to_numpy(dtype=float))
    coverage = float(test_df["inside_10_90"].mean() * 100.0)

    # Bus-level cluster bootstrap 95% CIs
    mae_ci = _bus_bootstrap_ci(
        test_df,
        lambda d: np.mean(np.abs(d["litres_used"] - d["p50_litres"])),
        seed=seed,
    )
    mape_ci = _bus_bootstrap_ci(
        test_df,
        lambda d: _compute_metrics(d["litres_used"].to_numpy(float), d["p50_litres"].to_numpy(float))[1],
        seed=seed + 1,
    )
    cov_ci = _bus_bootstrap_ci(
        test_df,
        lambda d: float(d["inside_10_90"].mean() * 100.0),
        seed=seed + 2,
    )

    # Per-bus tomorrow forecast & refuel projection using latest available row per bus
    cap_by_bus = dict(zip(bus_master_df["bus_id"], bus_master_df["tank_capacity_l"]))
    latest_rows = test_df.sort_values(["bus_id", "day"]).groupby("bus_id", as_index=False).tail(1).copy()
    forecast_rows: list[dict] = []
    for r in latest_rows.itertuples(index=False):
        cap = float(cap_by_bus.get(r.bus_id, 350.0))
        cur_tank = float(r.tank_level_end_l)
        p10 = float(r.p10_litres)
        p50 = float(r.p50_litres)
        p90 = float(r.p90_litres)
        proj_end = max(0.0, cur_tank - p50)
        days_until_refuel = int(np.floor(cur_tank / p50)) if p50 > 0 else 99
        refuel_by_day = int(r.day) + 1 + days_until_refuel
        forecast_rows.append(
            {
                "bus_id": str(r.bus_id),
                "as_of_day": int(r.day),
                "forecast_day": int(r.day) + 1,
                "p10_litres": round(p10, 2),
                "p50_litres": round(p50, 2),
                "p90_litres": round(p90, 2),
                "tank_capacity_l": round(cap, 2),
                "current_tank_level_l": round(cur_tank, 2),
                "projected_tank_end_l": round(proj_end, 2),
                "refuel_needed_by_day": refuel_by_day,
                "fuel_anomaly": bool(r.fuel_anomaly),
                "last_actual_litres": round(float(r.litres_used), 2),
                "data_note": "synthetic",
            }
        )
    forecast_df = pd.DataFrame(forecast_rows)

    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    forecast_df.to_parquet(forecast_path, index=False)
    test_df[
        [
            "bus_id",
            "day",
            "litres_used",
            "p10_litres",
            "p50_litres",
            "p90_litres",
            "baseline_7d_litres",
            "baseline_fleet_lpk",
            "inside_10_90",
            "fuel_anomaly",
        ]
    ].to_parquet(eval_path, index=False)

    n_anomalies = int(test_df["fuel_anomaly"].sum())
    n_latest_anomalies = int(forecast_df["fuel_anomaly"].sum())
    report_md = f"""# Fuel Consumption Forecast Report

> **Note:** All telemetry, duty roster, and fuel log data in this report are **synthetic**.

## 1. Chronological Split
- **Train days:** `{int(train_df['day'].min())}–{int(train_df['day'].max())}` (`{len(train_df):,}` rows)
- **Purge gap:** `{PURGE_GAP}` days (`{TRAIN_END_DAY + 1}–{TEST_START_DAY - 1}`)
- **Test days:** `{int(test_df['day'].min())}–{int(test_df['day'].max())}` (`{len(test_df):,}` rows)
- **Model:** `HistGradientBoostingRegressor(loss="quantile")` at `0.1`, `0.5`, `0.9` (`random_state={seed}`)

## 2. Test-Set Results vs Baselines
| Model / Baseline | MAE (L) | MAPE (%) | 10–90% Coverage (%) |
| :--- | ---: | ---: | ---: |
| **Quantile HGBR (p50)** | **{mae_hgbr:.2f}** | **{mape_hgbr:.2f}%** | **{coverage:.1f}%** |
| 7-day average litres | {mae_7d:.2f} | {mape_7d:.2f}% | — |
| Planned km × fleet avg L/km ({fleet_avg_l_per_km:.3f}) | {mae_lpk:.2f} | {mape_lpk:.2f}% | — |

### 95% Bus-Level Bootstrap Confidence Intervals (`{BOOTSTRAP_N_RESAMPLES}` resamples)
- **MAE (L):** `{mae_hgbr:.2f}` — 95% CI `[{mae_ci[0]:.2f}, {mae_ci[1]:.2f}]`
- **MAPE (%):** `{mape_hgbr:.2f}%` — 95% CI `[{mape_ci[0]:.2f}%, {mape_ci[1]:.2f}%]`
- **10–90% Interval Coverage:** `{coverage:.1f}%` — 95% CI `[{cov_ci[0]:.1f}%, {cov_ci[1]:.1f}%]`

## 3. Anomaly Flags & Per-Bus Forecasts
- **Test bus-days flagged as `fuel_anomaly` (`actual > p90 + {ANOMALY_BUFFER_LITRES:.0f} L`):** `{n_anomalies}`
- **Latest-day buses flagged as `fuel_anomaly`:** `{n_latest_anomalies}` / `{len(forecast_df)}`
- **Saved forecast table:** `{forecast_path.name}` (`p10_litres`, `p50_litres`, `p90_litres`, `projected_tank_end_l`, `refuel_needed_by_day`, `fuel_anomaly`)
"""
    report_path.write_text(report_md, encoding="utf-8")

    return {
        "mae_hgbr": mae_hgbr,
        "mape_hgbr": mape_hgbr,
        "coverage": coverage,
        "mae_7d": mae_7d,
        "mae_lpk": mae_lpk,
        "forecast_df": forecast_df,
        "test_df": test_df,
    }


if __name__ == "__main__":
    res = train_and_evaluate_fuel_model()
    print(
        f"Fuel HGBR -> MAE={res['mae_hgbr']:.2f} L, MAPE={res['mape_hgbr']:.2f}%, "
        f"10-90% cov={res['coverage']:.1f}% | Baselines MAE: 7d={res['mae_7d']:.2f}, L/km={res['mae_lpk']:.2f}"
    )
