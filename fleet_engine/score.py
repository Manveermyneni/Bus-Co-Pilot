"""Scoring pipeline producing outputs/bus_risk_table.parquet for Module 1.

Scores all test-period and right-censored rows (day >= TEST_START_DAY), tagging
right-censored rows with verification_status="pending_horizon" and uncensored rows
with verification_status="verified".
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from fleet_engine.config import (
    CENSORED_COL,
    FEATURES_PATH,
    ID_COL,
    MEDIUM_ALERTS_PER_DAY,
    MODELS_DIR,
    OUTPUTS_DIR,
    RISK_TABLE_PATH,
    TARGET_ALERTS_PER_DAY,
    TEST_START_DAY,
    TIME_COL,
)
from fleet_engine.evaluate import select_threshold_for_alert_budget
from fleet_engine.explain import explain_with_tree_shap
from fleet_engine.split import make_default_splits

THRESHOLDS_PATH: Path = OUTPUTS_DIR / "risk_thresholds.json"


def assign_risk_band(
    probs: np.ndarray,
    high_thresh: float,
    medium_thresh: float,
) -> list[str]:
    """Map calibrated probabilities to Low/Medium/High risk bands."""
    bands: list[str] = []
    for p in probs:
        if p >= high_thresh:
            bands.append("High")
        elif p >= medium_thresh:
            bands.append("Medium")
        else:
            bands.append("Low")
    return bands


def _extract_underlying_rf(calibrated_model: Any, fallback_rf: Any) -> Any:
    """Retrieve the underlying uncalibrated RandomForest from CalibratedClassifierCV."""
    if hasattr(calibrated_model, "calibrated_classifiers_"):
        inner = calibrated_model.calibrated_classifiers_[0].estimator
        if hasattr(inner, "estimator"):
            return inner.estimator
        return inner
    return fallback_rf


def score_dataframe(
    target_df: pd.DataFrame,
    feature_cols: list[str],
    calibrated_model: Any,
    underlying_rf: Any,
    high_thresh: float,
    medium_thresh: float,
) -> pd.DataFrame:
    """Score bus-day rows with calibrated risk score (0-100), risk band, status, and 3 reasons."""
    X = target_df[feature_cols]
    cal_probs = calibrated_model.predict_proba(X)[:, 1]
    risk_score = np.round(100.0 * cal_probs, 1)
    risk_band = assign_risk_band(cal_probs, high_thresh=high_thresh, medium_thresh=medium_thresh)

    if CENSORED_COL in target_df.columns:
        is_censored = target_df[CENSORED_COL].astype(bool).to_numpy()
    else:
        is_censored = np.zeros(len(target_df), dtype=bool)
    verification_status = np.where(is_censored, "pending_horizon", "verified")

    _, reasons_df = explain_with_tree_shap(underlying_rf, X, top_n=3)

    out = pd.DataFrame(
        {
            ID_COL: target_df[ID_COL].to_numpy(),
            TIME_COL: target_df[TIME_COL].to_numpy(),
            "risk_score": risk_score,
            "risk_band": risk_band,
            "verification_status": verification_status,
            "top_reason_1": reasons_df["top_reason_1"].to_numpy(),
            "top_reason_2": reasons_df["top_reason_2"].to_numpy(),
            "top_reason_3": reasons_df["top_reason_3"].to_numpy(),
        }
    )
    return out


def run_scoring(
    features_path: Path = FEATURES_PATH,
    models_dir: Path = MODELS_DIR,
    output_path: Path = RISK_TABLE_PATH,
    thresholds_path: Path = THRESHOLDS_PATH,
) -> dict[str, Any]:
    """Compute validation thresholds, score test + pending-horizon rows, and save parquet."""
    df = pd.read_parquet(features_path)
    feature_cols = joblib.load(models_dir / "feature_cols.joblib")
    rf_cal = joblib.load(models_dir / "rf_calibrated.joblib")
    rf_fallback = joblib.load(models_dir / "rf_tuned_fit.joblib")
    underlying_rf = _extract_underlying_rf(rf_cal, rf_fallback)

    # Validation slice is strictly uncensored (days 211..250)
    _, _, val_df, _ = make_default_splits(df)

    val_probs = rf_cal.predict_proba(val_df[feature_cols])[:, 1]
    high_thresh = select_threshold_for_alert_budget(
        val_df, val_probs, target_alerts_per_day=TARGET_ALERTS_PER_DAY
    )
    medium_thresh = select_threshold_for_alert_budget(
        val_df, val_probs, target_alerts_per_day=MEDIUM_ALERTS_PER_DAY
    )
    if medium_thresh > high_thresh:
        medium_thresh = high_thresh

    thresholds_path.parent.mkdir(parents=True, exist_ok=True)
    thresholds_path.write_text(
        json.dumps(
            {
                "medium_threshold": round(float(medium_thresh), 6),
                "high_threshold": round(float(high_thresh), 6),
                "medium_target_alerts_per_day": MEDIUM_ALERTS_PER_DAY,
                "high_target_alerts_per_day": TARGET_ALERTS_PER_DAY,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Score ALL rows from TEST_START_DAY onward (including right-censored days 358..364)
    score_df = df.loc[df[TIME_COL] >= TEST_START_DAY].reset_index(drop=True)
    print(
        f"Validation thresholds: Medium >= {medium_thresh:.3f} ({MEDIUM_ALERTS_PER_DAY:.1f}/d), "
        f"High >= {high_thresh:.3f} ({TARGET_ALERTS_PER_DAY:.1f}/d)",
        flush=True,
    )
    n_pending = int(score_df[CENSORED_COL].sum()) if CENSORED_COL in score_df.columns else 0
    print(
        f"Scoring {len(score_df):,} rows ({n_pending} pending_horizon) with SHAP TreeExplainer...",
        flush=True,
    )

    risk_df = score_dataframe(
        target_df=score_df,
        feature_cols=feature_cols,
        calibrated_model=rf_cal,
        underlying_rf=underlying_rf,
        high_thresh=high_thresh,
        medium_thresh=medium_thresh,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    risk_df.to_parquet(output_path, index=False)
    return {
        "output_path": output_path,
        "rows": len(risk_df),
        "pending_horizon_rows": n_pending,
        "high_thresh": high_thresh,
        "medium_thresh": medium_thresh,
        "band_counts": risk_df["risk_band"].value_counts().to_dict(),
    }


if __name__ == "__main__":
    info = run_scoring()
    print(f"Saved {info['rows']:,} rows ({info['pending_horizon_rows']} pending_horizon) to {info['output_path']}")
    print(f"Risk band counts: {info['band_counts']}")
