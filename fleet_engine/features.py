"""Causal feature engineering and target creation for Module 1.

All features for a bus on day t are computed strictly from data on days <= t
(no future leakage). Clean baselines over t-45..t-15 exclude any day d falling
within 14 days before a breakdown using breakdown flags known only up to t-1.
Right-censored rows (day > max_day - HORIZON) receive target_7d = NaN and
is_right_censored = True.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from fleet_engine.config import (
    ADBLUE_CONSUMPTION_WINDOW,
    ADBLUE_REFILL_JUMP_PCT,
    BASELINE_END_LAG,
    BASELINE_MASK_PRE_BREAKDOWN_DAYS,
    BASELINE_MIN_VALID_DAYS,
    BASELINE_START_LAG,
    CENSORED_COL,
    DATA_PATH,
    EVENT_STUDY_SENSORS,
    EXCLUDED_ABLATION_SENSORS,
    FEATURES_PATH,
    FEATURE_TARGET_COL,
    HORIZON,
    ID_COL,
    INCLUDE_FAULT_CODE_FEATURES,
    INCLUDE_RPM_AND_INTAKE_FEATURES,
    OUTPUTS_DIR,
    ROLLING_WINDOWS,
    TARGET_COL,
    TIME_COL,
    WARMUP_DAYS,
)

META_COLS: list[str] = [ID_COL, TIME_COL, TARGET_COL, FEATURE_TARGET_COL, CENSORED_COL]
BASELINE_STATS_PATH: Path = OUTPUTS_DIR / "baseline_fallback_stats.json"


def _rolling_slope_vectorized(series: pd.Series, window: int) -> pd.Series:
    """Compute causal OLS linear slope over a trailing window of length `window`."""
    if window < 2:
        return pd.Series(0.0, index=series.index)
    x = np.arange(window, dtype=float)
    xc = x - x.mean()
    weights = xc / np.sum(xc**2)

    result = pd.Series(0.0, index=series.index, dtype=float)
    for k in range(window):
        result = result + weights[k] * series.shift(window - 1 - k)
    return result


def _days_since_last_event(days: pd.Series, event_mask: pd.Series) -> pd.Series:
    """Compute causal days elapsed since the most recent True event on or before day t."""
    event_days = days.where(event_mask)
    last_event_day = event_days.ffill()
    first_day = days.iloc[0] if len(days) > 0 else 0
    return (days - last_event_day.fillna(first_day)).astype(float)


def _compute_adblue_consumption(
    adblue: pd.Series,
    refill_threshold: float = ADBLUE_REFILL_JUMP_PCT,
    window: int = ADBLUE_CONSUMPTION_WINDOW,
) -> pd.Series:
    """Compute causal rolling AdBlue consumption rate (%/day), ignoring refill jumps."""
    diff = adblue.diff()
    daily_consumption = (-diff).where(diff < 0)
    daily_consumption = daily_consumption.where(diff < refill_threshold)
    rolling_rate = daily_consumption.rolling(window=window, min_periods=1).mean()
    return rolling_rate.ffill().fillna(0.0)


def _compute_clean_baselines_for_bus(
    days: np.ndarray,
    bd_flags: np.ndarray,
    sensor_matrix: np.ndarray,
    baseline_start_lag: int = BASELINE_START_LAG,
    baseline_end_lag: int = BASELINE_END_LAG,
    mask_pre_bd_days: int = BASELINE_MASK_PRE_BREAKDOWN_DAYS,
    min_valid_days: int = BASELINE_MIN_VALID_DAYS,
) -> tuple[np.ndarray, np.ndarray, dict[str, int]]:
    """Compute leak-free masked baselines over [t-45, t-15] for all sensors of one bus.

    For day t, excludes any candidate day d in [t-45, t-15] if a breakdown occurred
    on any day b in [d, min(d + mask_pre_bd_days, t - 1)]. If fewer than
    `min_valid_days` remain, carries forward the bus's last valid baseline; if none
    exists yet, falls back to the unmasked baseline over [t-45, t-15].
    """
    n_rows, n_sensors = sensor_matrix.shape
    means = np.zeros((n_rows, n_sensors), dtype=float)
    stds = np.zeros((n_rows, n_sensors), dtype=float)

    last_valid_mean: np.ndarray | None = None
    last_valid_std: np.ndarray | None = None
    stats = {"clean": 0, "carried_forward": 0, "unmasked_fallback": 0}

    bd_days = days[bd_flags == 1]

    for i in range(n_rows):
        t = days[i]
        win_start = t - baseline_start_lag
        win_end = t - baseline_end_lag
        in_win = (days >= win_start) & (days <= win_end)

        if not np.any(in_win):
            # Before day baseline_end_lag (dropped during warm-up)
            means[i] = sensor_matrix[i]
            stds[i] = 0.0
            stats["unmasked_fallback"] += 1
            continue

        win_days = days[in_win]
        win_vals = sensor_matrix[in_win]

        # Breakdowns known strictly up to day t - 1 (zero future leakage)
        known_bd_days = bd_days[bd_days < t]
        if known_bd_days.size > 0:
            # A day d is invalid if any known breakdown b satisfies d <= b <= d + mask_pre_bd_days
            # Equivalently: 0 <= b - d <= mask_pre_bd_days
            deltas = known_bd_days[None, :] - win_days[:, None]
            is_masked = np.any((deltas >= 0) & (deltas <= mask_pre_bd_days), axis=1)
            valid_mask = ~is_masked
        else:
            valid_mask = np.ones(win_days.size, dtype=bool)

        n_valid = int(np.sum(valid_mask))
        if n_valid >= min_valid_days:
            cur_mean = win_vals[valid_mask].mean(axis=0)
            cur_std = win_vals[valid_mask].std(axis=0, ddof=0)
            last_valid_mean = cur_mean
            last_valid_std = cur_std
            means[i] = cur_mean
            stds[i] = cur_std
            stats["clean"] += 1
        elif last_valid_mean is not None and last_valid_std is not None:
            means[i] = last_valid_mean
            stds[i] = last_valid_std
            stats["carried_forward"] += 1
        else:
            means[i] = win_vals.mean(axis=0)
            stds[i] = win_vals.std(axis=0, ddof=0)
            stats["unmasked_fallback"] += 1

    return means, stds, stats


def _compute_bus_features(
    bus_df: pd.DataFrame,
    sensors: Sequence[str] = EVENT_STUDY_SENSORS,
    windows: Sequence[int] = ROLLING_WINDOWS,
    baseline_start_lag: int = BASELINE_START_LAG,
    baseline_end_lag: int = BASELINE_END_LAG,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Compute all causal features and clean baselines for a single bus sorted by day."""
    g = bus_df.sort_values(TIME_COL).copy()
    feat_cols: dict[str, pd.Series] = {}

    days_arr = g[TIME_COL].to_numpy(dtype=int)
    bd_arr = g[TARGET_COL].to_numpy(dtype=int)
    sensor_mat = g[list(sensors)].to_numpy(dtype=float)

    base_means, base_stds, fb_stats = _compute_clean_baselines_for_bus(
        days=days_arr,
        bd_flags=bd_arr,
        sensor_matrix=sensor_mat,
        baseline_start_lag=baseline_start_lag,
        baseline_end_lag=baseline_end_lag,
    )

    for s_idx, col in enumerate(sensors):
        s = g[col].astype(float)

        for w in windows:
            roll = s.rolling(window=w, min_periods=w)
            feat_cols[f"{col}_roll_mean_{w}d"] = roll.mean()
            feat_cols[f"{col}_roll_std_{w}d"] = roll.std(ddof=0)
            feat_cols[f"{col}_roll_slope_{w}d"] = _rolling_slope_vectorized(s, w)

        base_mean = pd.Series(base_means[:, s_idx], index=g.index, dtype=float)
        base_std = pd.Series(base_stds[:, s_idx], index=g.index, dtype=float)
        diff = s - base_mean
        zscore = pd.Series(
            np.where(base_std > 1e-9, diff / base_std, 0.0),
            index=g.index,
            dtype=float,
        )
        feat_cols[f"{col}_base_diff"] = diff
        feat_cols[f"{col}_base_zscore"] = zscore

    # Fault-code specific features
    fc = g["fault_codes"].astype(float)
    feat_cols["fault_codes_sum_7d"] = fc.rolling(window=7, min_periods=1).sum()
    feat_cols["fault_codes_sum_14d"] = fc.rolling(window=14, min_periods=1).sum()
    feat_cols["days_since_last_fault"] = _days_since_last_event(g[TIME_COL], fc > 0)

    # Operational & breakdown history features (strictly causal)
    feat_cols["engine_hours"] = g["engine_hours"].astype(float)
    feat_cols["days_since_last_breakdown"] = _days_since_last_event(
        g[TIME_COL], g[TARGET_COL].shift(1).fillna(0) == 1
    )
    feat_cols["breakdown_count_so_far"] = (
        g[TARGET_COL].shift(1).fillna(0).cumsum().astype(float)
    )
    feat_cols["adblue_consumption_rate_7d"] = _compute_adblue_consumption(
        g["adblue_level_pct"].astype(float)
    )

    # Raw ablation-controlled sensors
    for raw_col in EXCLUDED_ABLATION_SENSORS:
        if raw_col in g.columns:
            feat_cols[raw_col] = g[raw_col].astype(float)

    meta = g[[ID_COL, TIME_COL, TARGET_COL]].copy()
    feat_df = pd.DataFrame(feat_cols, index=g.index)
    return pd.concat([meta, feat_df], axis=1), fb_stats


def compute_features(
    df: pd.DataFrame,
    return_stats: bool = False,
) -> pd.DataFrame | tuple[pd.DataFrame, dict[str, int]]:
    """Compute causal features for all buses without dropping rows or adding labels."""
    ordered = df.sort_values([ID_COL, TIME_COL]).reset_index(drop=True)
    parts: list[pd.DataFrame] = []
    total_stats = {"clean": 0, "carried_forward": 0, "unmasked_fallback": 0}

    for _, bus_df in ordered.groupby(ID_COL, sort=False):
        part, fb = _compute_bus_features(bus_df)
        parts.append(part)
        for k in total_stats:
            total_stats[k] += fb[k]

    result = pd.concat(parts, ignore_index=True)
    if return_stats:
        return result, total_stats
    return result


def add_target_7d(
    df: pd.DataFrame,
    horizon: int = HORIZON,
    drop_incomplete_horizon: bool = False,
) -> pd.DataFrame:
    """Add target_7d and is_right_censored; right-censored rows get target_7d = NaN."""
    ordered = df.sort_values([ID_COL, TIME_COL]).reset_index(drop=True)
    targets: list[pd.Series] = []
    censored_masks: list[pd.Series] = []

    for _, bus_df in ordered.groupby(ID_COL, sort=False):
        bd = bus_df[TARGET_COL].astype(int)
        max_day = int(bus_df[TIME_COL].max())
        is_censored = bus_df[TIME_COL] > (max_day - horizon)

        future_any = pd.Series(0, index=bus_df.index, dtype=int)
        for step in range(1, horizon + 1):
            future_any = future_any | (bd.shift(-step).fillna(0).astype(int))

        target_series = future_any.astype(float)
        target_series.loc[is_censored] = np.nan

        targets.append(target_series)
        censored_masks.append(is_censored)

    out = ordered.copy()
    out[CENSORED_COL] = pd.concat(censored_masks).sort_index().astype(bool)
    out[FEATURE_TARGET_COL] = pd.concat(targets).sort_index()
    if drop_incomplete_horizon:
        out = out.loc[~out[CENSORED_COL]].reset_index(drop=True)
    return out


def get_feature_columns(
    df: pd.DataFrame,
    include_fault_codes: bool = INCLUDE_FAULT_CODE_FEATURES,
    include_rpm_intake: bool = INCLUDE_RPM_AND_INTAKE_FEATURES,
) -> list[str]:
    """Return model feature column names respecting ablation switches."""
    cols = [c for c in df.columns if c not in META_COLS]
    if not include_fault_codes:
        cols = [
            c for c in cols
            if "fault_codes" not in c and c != "days_since_last_fault"
        ]
    if not include_rpm_intake:
        cols = [c for c in cols if c not in EXCLUDED_ABLATION_SENSORS]
    return cols


def build_feature_table(
    df: pd.DataFrame,
    horizon: int = HORIZON,
    warmup_days: int = WARMUP_DAYS,
    drop_incomplete_horizon: bool = False,
    return_stats: bool = False,
) -> pd.DataFrame | tuple[pd.DataFrame, dict[str, int]]:
    """Build labeled feature table with clean baselines, dropping first warmup_days and bd==1."""
    feat_df, raw_stats = compute_features(df, return_stats=True)
    labeled = add_target_7d(
        feat_df,
        horizon=horizon,
        drop_incomplete_horizon=drop_incomplete_horizon,
    )

    # Recompute fallback stats specifically on kept rows (after warm-up & bd==0 filter)
    raw_first_day = df.groupby(ID_COL)[TIME_COL].min()
    bus_first_day = labeled[ID_COL].map(raw_first_day)
    kept_mask = (labeled[TIME_COL] >= bus_first_day + warmup_days) & (labeled[TARGET_COL] == 0)
    labeled = labeled.loc[kept_mask].reset_index(drop=True)

    if return_stats:
        return labeled, raw_stats
    return labeled


def run_feature_pipeline(
    data_path: Path = DATA_PATH,
    output_path: Path = FEATURES_PATH,
    stats_path: Path = BASELINE_STATS_PATH,
) -> tuple[pd.DataFrame, float, dict[str, int]]:
    """Load raw CSV, build feature table (retaining right-censored rows as NaN), and save."""
    raw_df = pd.read_csv(data_path)
    feat_df, fb_stats = build_feature_table(
        raw_df,
        drop_incomplete_horizon=False,
        return_stats=True,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    feat_df.to_parquet(output_path, index=False)

    stats_path.parent.mkdir(parents=True, exist_ok=True)
    stats_path.write_text(json.dumps(fb_stats, indent=2), encoding="utf-8")

    uncensored = feat_df.loc[~feat_df[CENSORED_COL]]
    positive_rate = float(uncensored[FEATURE_TARGET_COL].mean())
    return feat_df, positive_rate, fb_stats


if __name__ == "__main__":
    features_df, pos_rate, stats = run_feature_pipeline()
    feature_cols = get_feature_columns(features_df)
    n_censored = int(features_df[CENSORED_COL].sum())
    n_pos = int(features_df.loc[~features_df[CENSORED_COL], FEATURE_TARGET_COL].sum())
    print(f"Saved {len(features_df):,} rows x {len(features_df.columns)} cols to {FEATURES_PATH}")
    print(f"Active feature columns: {len(feature_cols)}")
    print(f"Right-censored rows (target_7d=NaN): {n_censored:,}")
    print(f"Uncensored target_7d positive count: {n_pos:,}")
    print(f"Uncensored target_7d positive rate: {100.0 * pos_rate:.3f}%")
    print(f"Baseline fallback stats (pre-filter all bus-days): {stats}")
