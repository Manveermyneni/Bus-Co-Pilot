"""Unit tests for causal feature engineering, clean baselines, and right-censoring."""

import numpy as np
import pandas as pd
import pytest

from fleet_engine.config import (
    CENSORED_COL,
    EXCLUDED_ABLATION_SENSORS,
    FEATURE_TARGET_COL,
    ID_COL,
    SENSOR_COLS,
    TARGET_COL,
    TIME_COL,
    WARMUP_DAYS,
)
from fleet_engine.evaluate import evaluate_predictions
from fleet_engine.features import (
    META_COLS,
    build_feature_table,
    compute_features,
    get_feature_columns,
)
from fleet_engine.split import exclude_censored, get_group_kfold_splits, make_default_splits


def _make_synthetic_df(n_buses: int = 2, n_days: int = 80) -> pd.DataFrame:
    """Create a deterministic synthetic bus telemetry DataFrame."""
    rng = np.random.default_rng(42)
    rows = []
    for b in range(n_buses):
        bus_id = f"BUS-{b + 1:03d}"
        adblue = 90.0
        for d in range(n_days):
            adblue -= 5.0
            if adblue < 20.0:
                adblue = 95.0
            bd = 1 if (b == 0 and d == 55) or (b == 1 and d == 65) else 0
            fc = 0 if d < 40 else int(d % 7 == 0)
            rows.append(
                {
                    ID_COL: bus_id,
                    TIME_COL: d,
                    "engine_hours": 10000.0 + b * 2000.0 + d * 12.0,
                    "engine_rpm": 1400.0 + rng.normal(0, 15.0),
                    "coolant_temp_c": 86.0 + rng.normal(0, 1.5),
                    "oil_pressure_kpa": 380.0 + rng.normal(0, 8.0),
                    "fuel_rate_lph": 21.0 + rng.normal(0, 0.5),
                    "engine_load_pct": 55.0 + rng.normal(0, 1.0),
                    "battery_voltage": 27.5 + rng.normal(0, 0.2),
                    "intake_air_temp_c": 35.0 + rng.normal(0, 1.0),
                    "adblue_level_pct": adblue,
                    "fault_codes": fc,
                    TARGET_COL: bd,
                }
            )
    return pd.DataFrame(rows)


def test_no_future_leakage_including_clean_baselines():
    """Mutating future rows (day > t) must not change baselines or features on day t."""
    df_orig = _make_synthetic_df(n_buses=2, n_days=90)
    df_mod = df_orig.copy()
    cutoff_day = 50

    future_mask = df_mod[TIME_COL] > cutoff_day
    for col in SENSOR_COLS:
        if col == "fault_codes":
            df_mod.loc[future_mask, col] = 99
        else:
            df_mod.loc[future_mask, col] = df_mod.loc[future_mask, col] * 10.0 + 500.0
    # Inject breakdown flags immediately after cutoff_day to test clean-baseline masking
    df_mod.loc[future_mask, TARGET_COL] = 1

    feat_orig = compute_features(df_orig)
    feat_mod = compute_features(df_mod)

    feature_cols = [c for c in feat_orig.columns if c not in META_COLS]
    past_orig = feat_orig.loc[feat_orig[TIME_COL] <= cutoff_day, feature_cols].reset_index(
        drop=True
    )
    past_mod = feat_mod.loc[feat_mod[TIME_COL] <= cutoff_day, feature_cols].reset_index(
        drop=True
    )

    pd.testing.assert_frame_equal(past_orig, past_mod, check_exact=False, rtol=1e-12, atol=1e-12)


def test_no_nans_or_infs_after_warmup():
    """Feature columns must have no NaNs or Infs after WARMUP_DAYS = 45."""
    df = _make_synthetic_df(n_buses=2, n_days=90)
    table = build_feature_table(df, warmup_days=WARMUP_DAYS)
    feature_cols = get_feature_columns(table, include_fault_codes=True, include_rpm_intake=True)

    assert (table[TIME_COL] >= 45).all()
    assert table[feature_cols].isna().sum().sum() == 0
    assert np.isfinite(table[feature_cols].to_numpy()).all()


def test_right_censored_rows_have_nan_label_and_are_excluded():
    """Right-censored rows get target_7d=NaN and never enter splits, GroupKFold, or metrics."""
    df = _make_synthetic_df(n_buses=2, n_days=365)
    table = build_feature_table(df, horizon=7, warmup_days=45, drop_incomplete_horizon=False)

    censored = table.loc[table[CENSORED_COL]]
    assert len(censored) == 2 * 7
    assert (censored[TIME_COL] >= 358).all()
    assert censored[FEATURE_TARGET_COL].isna().all()

    train_df, train_fit_df, val_df, test_df = make_default_splits(table)
    assert (train_df[TIME_COL] >= 45).all()
    assert (train_fit_df[TIME_COL] >= 45).all()
    assert not train_df[CENSORED_COL].any()
    assert not val_df[CENSORED_COL].any()
    assert not test_df[CENSORED_COL].any()
    assert train_df[FEATURE_TARGET_COL].notna().all()
    assert test_df[FEATURE_TARGET_COL].notna().all()

    with pytest.raises(ValueError, match="right-censored"):
        get_group_kfold_splits(table, n_splits=2)

    with pytest.raises(ValueError, match="right-censored"):
        evaluate_predictions(
            "bad",
            table.tail(20),
            df,
            np.zeros(20),
            np.zeros(20, dtype=int),
        )

    assert exclude_censored(table)[FEATURE_TARGET_COL].notna().all()


def test_ablation_feature_switches():
    """Verify config switches cleanly exclude fault_codes and rpm/intake features."""
    df = _make_synthetic_df(n_buses=1, n_days=70)
    table = build_feature_table(df)

    all_cols = get_feature_columns(table, include_fault_codes=True, include_rpm_intake=True)
    no_fc_cols = get_feature_columns(table, include_fault_codes=False, include_rpm_intake=True)
    no_rpm_cols = get_feature_columns(table, include_fault_codes=True, include_rpm_intake=False)

    assert any("fault_codes" in c for c in all_cols)
    assert not any("fault_codes" in c for c in no_fc_cols)
    assert "days_since_last_fault" not in no_fc_cols

    for col in EXCLUDED_ABLATION_SENSORS:
        assert col in all_cols
        assert col not in no_rpm_cols


def test_adblue_consumption_ignores_refill_jumps():
    """Verify AdBlue consumption rate stays near true drain rate despite refill jumps."""
    df = _make_synthetic_df(n_buses=1, n_days=70)
    table = build_feature_table(df)
    rates = table["adblue_consumption_rate_7d"]
    assert np.allclose(rates, 5.0, atol=1e-6)
