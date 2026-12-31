"""Causal quantile engine-oil remaining-life model (Module 1 / Fleet Health).

Usage:
    python -m fleet_engine.oil_model

The OEM cap (fleet_engine.config.OEM_OIL_INTERVAL_KM, PLACEHOLDER) ALWAYS wins
over the model prediction. All data is synthetic.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from fleet_engine.config import (
    DATA_PATH,
    DUTY_ROSTER_PATH,
    OEM_OIL_INTERVAL_KM,
    OUTPUTS_DIR,
    RANDOM_STATE,
    REPORTS_DIR,
    SERVICE_LOG_PATH,
    TRAIN_END_DAY,
)

OIL_FORECAST_PATH: Path = OUTPUTS_DIR / "oil_forecast.parquet"
OIL_REPORT_PATH: Path = REPORTS_DIR / "oil_report.md"

QUANTILES: tuple[float, float, float] = (0.1, 0.5, 0.9)
FEATURE_COLS: list[str] = [
    "km_since_service",
    "hours_since_service",
    "mean_engine_load_since",
    "mean_coolant_dev_since",
    "oil_pressure_trend",
    "fault_codes_since",
]


def _build_oil_dataset(
    readings_df: pd.DataFrame,
    roster_df: pd.DataFrame,
    service_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build (labeled_training_rows, latest_day_rows_per_bus) strictly causally."""
    df = (
        readings_df[
            [
                "bus_id",
                "day",
                "engine_hours",
                "engine_load_pct",
                "coolant_temp_c",
                "oil_pressure_kpa",
                "fault_codes",
            ]
        ]
        .merge(roster_df[["bus_id", "day", "km_run"]], on=["bus_id", "day"], how="inner")
        .sort_values(["bus_id", "day"])
        .reset_index(drop=True)
    )

    svc_by_bus = {
        str(b): g.sort_values("day").reset_index(drop=True)
        for b, g in service_df.groupby("bus_id")
    }

    labeled_rows: list[dict] = []
    latest_rows: list[dict] = []

    for bid, grp in df.groupby("bus_id", sort=False):
        g = grp.reset_index(drop=True)
        bid_str = str(bid)
        cool_ref = float(g["coolant_temp_c"].iloc[: min(30, len(g))].mean())
        cum_km = g["km_run"].cumsum().to_numpy(dtype=float)
        days = g["day"].to_numpy(dtype=int)
        eh = g["engine_hours"].to_numpy(dtype=float)
        load = g["engine_load_pct"].to_numpy(dtype=float)
        cool_dev = (g["coolant_temp_c"] - cool_ref).to_numpy(dtype=float)
        oil_p = g["oil_pressure_kpa"].to_numpy(dtype=float)
        faults = g["fault_codes"].to_numpy(dtype=float)
        km_arr = g["km_run"].to_numpy(dtype=float)

        svc = svc_by_bus.get(bid_str, pd.DataFrame())
        svc_days = svc["day"].to_numpy(dtype=int) if not svc.empty else np.array([], dtype=int)
        svc_kms = svc["km_at_service"].to_numpy(dtype=float) if not svc.empty else np.array([], dtype=float)
        svc_ehs = svc["engine_hours_at_service"].to_numpy(dtype=float) if not svc.empty else np.array([], dtype=float)

        # Pointer into sorted service records
        last_idx = -1
        for i in range(len(g)):
            d = int(days[i])
            # Advance last_idx if a service occurred strictly before day d
            while last_idx + 1 < len(svc_days) and svc_days[last_idx + 1] < d:
                last_idx += 1

            start_day = int(svc_days[last_idx]) if last_idx >= 0 else 0
            start_km = float(svc_kms[last_idx]) if last_idx >= 0 else 0.0
            start_eh = float(svc_ehs[last_idx]) if last_idx >= 0 else float(eh[0])

            # Slice strictly from start_day+1 .. d (inclusive)
            j_start = int(np.searchsorted(days, start_day, side="right")) if last_idx >= 0 else 0
            if j_start > i:
                j_start = i

            km_since = max(0.0, float(cum_km[i]) - start_km)
            hrs_since = max(0.0, float(eh[i]) - start_eh)
            mean_load = float(np.mean(load[j_start : i + 1]))
            mean_cdev = float(np.mean(cool_dev[j_start : i + 1]))
            fault_sum = float(np.sum(faults[j_start : i + 1]))

            if i > j_start:
                x_idx = np.arange(i - j_start + 1, dtype=float)
                y_oil = oil_p[j_start : i + 1]
                oil_trend = float(np.polyfit(x_idx, y_oil, 1)[0])
            else:
                oil_trend = 0.0

            row = {
                "bus_id": bid_str,
                "day": d,
                "last_changed_day": start_day,
                "last_changed_days_ago": max(0, d - start_day),
                "km_since_service": round(km_since, 2),
                "hours_since_service": round(hrs_since, 2),
                "mean_engine_load_since": round(mean_load, 3),
                "mean_coolant_dev_since": round(mean_cdev, 3),
                "oil_pressure_trend": round(oil_trend, 4),
                "fault_codes_since": round(fault_sum, 1),
            }

            next_idx = last_idx + 1
            if next_idx < len(svc_days):
                next_day = int(svc_days[next_idx])
                next_km = float(svc_kms[next_idx])
                rem_km = max(0.0, min(OEM_OIL_INTERVAL_KM, next_km - float(cum_km[i])))
                # Approximate daily km from this bus's trailing window
                daily_km = float(np.median(km_arr[max(0, i - 6) : i + 1]))
                labeled_rows.append(
                    {
                        **row,
                        "service_day": next_day,
                        "remaining_km": round(rem_km, 2),
                        "daily_km": max(1.0, daily_km),
                    }
                )

            if i == len(g) - 1:
                # Planned km over the next 7 days (fallback to recent 7-day median)
                next_7_km = float(np.mean(km_arr[max(0, i - 6) : i + 1]))
                latest_rows.append({**row, "planned_km_per_day": max(1.0, next_7_km)})

    return pd.DataFrame(labeled_rows), pd.DataFrame(latest_rows)


def _plain_reason(
    rem_p50: float,
    oem_rem: float,
    mean_coolant_dev: float,
    oil_trend: float,
    faults: float,
) -> str:
    if rem_p50 >= oem_rem - 1.0:
        return "Approaching the fixed OEM oil-change limit."
    parts: list[str] = []
    if mean_coolant_dev > 1.0:
        parts.append(f"coolant running {mean_coolant_dev:.1f}°C above normal")
    if oil_trend < -0.15:
        parts.append("oil pressure trending down")
    if faults >= 3:
        parts.append(f"{int(faults)} fault codes since last change")
    if parts:
        return "Earlier change suggested due to " + ", ".join(parts) + "."
    return "Based on engine load, km, and hours since the last oil change."


def train_and_evaluate_oil_model(
    readings_path: Path = DATA_PATH,
    roster_path: Path = DUTY_ROSTER_PATH,
    service_path: Path = SERVICE_LOG_PATH,
    report_path: Path = OIL_REPORT_PATH,
    forecast_path: Path = OIL_FORECAST_PATH,
    seed: int = RANDOM_STATE,
) -> dict:
    """Train quantile HGBR oil-life models, enforce OEM cap, write report & parquet."""
    readings_df = pd.read_csv(readings_path)
    roster_df = pd.read_csv(roster_path)
    service_df = pd.read_csv(service_path)

    labeled, latest = _build_oil_dataset(readings_df, roster_df, service_df)

    # Split by service day: train on services <= TRAIN_END_DAY, test on later services
    train_df = labeled.loc[labeled["service_day"] <= TRAIN_END_DAY].copy()
    test_df = labeled.loc[labeled["service_day"] > TRAIN_END_DAY].copy()

    X_train = train_df[FEATURE_COLS]
    y_train = train_df["remaining_km"].to_numpy(dtype=float)
    X_test = test_df[FEATURE_COLS]
    y_test = test_df["remaining_km"].to_numpy(dtype=float)

    models: dict[float, HistGradientBoostingRegressor] = {}
    test_preds: dict[float, np.ndarray] = {}
    for q in QUANTILES:
        m = HistGradientBoostingRegressor(
            loss="quantile",
            quantile=q,
            max_iter=200,
            learning_rate=0.06,
            max_depth=5,
            random_state=seed,
        )
        m.fit(X_train, y_train)
        models[q] = m
        test_preds[q] = np.clip(m.predict(X_test), 0.0, OEM_OIL_INTERVAL_KM)

    # Monotonic quantiles + strict OEM cap on every row
    oem_rem_test = np.maximum(0.0, OEM_OIL_INTERVAL_KM - test_df["km_since_service"].to_numpy(float))
    q_mat = np.sort(np.vstack([test_preds[0.1], test_preds[0.5], test_preds[0.9]]), axis=0)
    q10 = np.minimum(q_mat[0], oem_rem_test)
    q50 = np.minimum(q_mat[1], oem_rem_test)
    q90 = np.minimum(q_mat[2], oem_rem_test)

    mae_km = float(np.mean(np.abs(y_test - q50)))
    mae_oem_km = float(np.mean(np.abs(y_test - oem_rem_test)))

    daily_km_test = test_df["daily_km"].to_numpy(float)
    mae_days = float(np.mean(np.abs(y_test - q50) / daily_km_test))
    mae_oem_days = float(np.mean(np.abs(y_test - oem_rem_test) / daily_km_test))
    coverage = float(np.mean((y_test >= q10) & (y_test <= q90)) * 100.0)

    # Latest per-bus forecast with strict OEM cap
    latest_preds = np.sort(
        np.vstack(
            [np.clip(models[q].predict(latest[FEATURE_COLS]), 0.0, OEM_OIL_INTERVAL_KM) for q in QUANTILES]
        ),
        axis=0,
    )

    out_rows: list[dict] = []
    for idx, r in enumerate(latest.itertuples(index=False)):
        oem_rem = max(0.0, OEM_OIL_INTERVAL_KM - float(r.km_since_service))
        p10 = float(min(latest_preds[0, idx], oem_rem))
        p50 = float(min(latest_preds[1, idx], oem_rem))
        p90 = float(min(latest_preds[2, idx], oem_rem))
        km_per_day = float(r.planned_km_per_day)

        oem_days = int(np.floor(oem_rem / km_per_day))
        rec_days = min(oem_days, int(np.floor(p50 / km_per_day)))
        safe_days = min(oem_days, int(np.floor(p10 / km_per_day)))

        as_of = int(r.day)
        reason = _plain_reason(
            rem_p50=p50,
            oem_rem=oem_rem,
            mean_coolant_dev=float(r.mean_coolant_dev_since),
            oil_trend=float(r.oil_pressure_trend),
            faults=float(r.fault_codes_since),
        )
        out_rows.append(
            {
                "bus_id": str(r.bus_id),
                "as_of_day": as_of,
                "last_changed_day": int(r.last_changed_day),
                "last_changed_days_ago": int(r.last_changed_days_ago),
                "km_since_service": round(float(r.km_since_service), 2),
                "hours_since_service": round(float(r.hours_since_service), 2),
                "remaining_km_p10": round(p10, 2),
                "remaining_km_p50": round(p50, 2),
                "remaining_km_p90": round(p90, 2),
                "oem_remaining_km": round(oem_rem, 2),
                "recommended_change_day": as_of + rec_days,
                "latest_safe_day": as_of + safe_days,
                "oem_cap_day": as_of + oem_days,
                "planned_km_per_day": round(km_per_day, 2),
                "reason": reason,
                "data_note": "synthetic; PLACEHOLDER OEM_OIL_INTERVAL_KM to confirm with workshop manual",
            }
        )

    forecast_df = pd.DataFrame(out_rows)
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    forecast_df.to_parquet(forecast_path, index=False)

    report_md = f"""# Engine-Oil Remaining Life Report

> **Note:** All data in this report are **synthetic**. `OEM_OIL_INTERVAL_KM = {OEM_OIL_INTERVAL_KM:.0f} km` is a **PLACEHOLDER** — confirm with the workshop manual before operational use.

## 1. Time-Based Split (by service day)
- **Train services:** `service_day <= {TRAIN_END_DAY}` (`{len(train_df):,}` bus-day rows)
- **Test services:** `service_day > {TRAIN_END_DAY}` (`{len(test_df):,}` bus-day rows)
- **Model:** `HistGradientBoostingRegressor(loss="quantile")` at `0.1`, `0.5`, `0.9` (`random_state={seed}`)
- **Safety rule:** **The OEM cap always wins** — both `recommended_change_day` (median) and `latest_safe_day` (p10) are capped at `oem_cap_day`.

## 2. Test-Set Results vs Fixed OEM Interval Baseline
| Model / Baseline | MAE (km) | MAE (days) | 10–90% Coverage (%) |
| :--- | ---: | ---: | ---: |
| **Quantile HGBR (`p50`, OEM-capped)** | **{mae_km:.1f}** | **{mae_days:.2f}** | **{coverage:.1f}%** |
| Fixed OEM interval (`{OEM_OIL_INTERVAL_KM:.0f}` km) | {mae_oem_km:.1f} | {mae_oem_days:.2f} | — |

## 3. Outputs
- Saved per-bus forecast: `{forecast_path.name}` (`{len(forecast_df)}` buses)
"""
    report_path.write_text(report_md, encoding="utf-8")

    return {
        "mae_km": mae_km,
        "mae_days": mae_days,
        "coverage": coverage,
        "mae_oem_km": mae_oem_km,
        "mae_oem_days": mae_oem_days,
        "forecast_df": forecast_df,
    }


if __name__ == "__main__":
    res = train_and_evaluate_oil_model()
    print(
        f"Oil HGBR -> MAE={res['mae_km']:.1f} km ({res['mae_days']:.2f} d), "
        f"10-90% cov={res['coverage']:.1f}% | OEM baseline MAE={res['mae_oem_km']:.1f} km ({res['mae_oem_days']:.2f} d)"
    )
