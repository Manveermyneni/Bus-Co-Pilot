"""SHAP explanations and permutation importance for Module 1."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from sklearn.inspection import permutation_importance

from fleet_engine.config import (
    FEATURES_PATH,
    FEATURE_TARGET_COL,
    FIGURES_DIR,
    MODELS_DIR,
    RANDOM_STATE,
    REPORTS_DIR,
)
from fleet_engine.split import make_default_splits

SENSOR_DISPLAY: dict[str, tuple[str, str]] = {
    "coolant_temp_c": ("Coolant temperature", " C"),
    "oil_pressure_kpa": ("Oil pressure", " kPa"),
    "fuel_rate_lph": ("Fuel rate", " L/h"),
    "engine_load_pct": ("Engine load", "%"),
    "battery_voltage": ("Battery voltage", " V"),
    "fault_codes": ("Fault codes", ""),
    "engine_rpm": ("Engine RPM", " RPM"),
    "intake_air_temp_c": ("Intake air temperature", " C"),
}


def extract_positive_shap_values(shap_values: Any) -> np.ndarray:
    """Extract positive-class SHAP values across legacy, 3D array, and Explanation outputs.

    - Legacy SHAP: list of two 2D arrays [class_0, class_1] -> returns class_1.
    - New SHAP ndarray: 3D (n_samples, n_features, 2) -> returns [:, :, 1].
    - shap.Explanation object: unwraps `.values` and handles 2D or 3D shapes.
    - 2D ndarray fallback: (n_samples, n_features) -> returned directly.
    """
    if isinstance(shap_values, list):
        if len(shap_values) == 2:
            return np.asarray(shap_values[1], dtype=float)
        return np.asarray(shap_values[-1], dtype=float)

    raw = shap_values.values if hasattr(shap_values, "values") else shap_values
    arr = np.asarray(raw, dtype=float)
    if arr.ndim == 3 and arr.shape[2] == 2:
        return arr[:, :, 1]
    if arr.ndim == 2:
        return arr
    raise ValueError(f"Unsupported SHAP output shape: {arr.shape}")


def format_plain_english_reason(feature_name: str, feature_value: float) -> str:
    """Format a single engineered feature and its value into a plain-English reason."""
    direction = "above" if feature_value >= 0 else "below"

    # Baseline difference: e.g. coolant_temp_c_base_diff
    if feature_name.endswith("_base_diff"):
        sensor = feature_name[: -len("_base_diff")]
        label, unit = SENSOR_DISPLAY.get(sensor, (sensor.replace("_", " ").capitalize(), ""))
        if sensor == "fault_codes":
            return f"Fault codes are {abs(feature_value):.1f} {direction} this bus's normal"
        return f"{label} is {abs(feature_value):.1f}{unit} {direction} this bus's normal"

    # Baseline z-score
    if feature_name.endswith("_base_zscore"):
        sensor = feature_name[: -len("_base_zscore")]
        label, _ = SENSOR_DISPLAY.get(sensor, (sensor.replace("_", " ").capitalize(), ""))
        return f"{label} is {abs(feature_value):.1f} std devs {direction} this bus's normal"

    # Rolling mean / std / slope
    m = re.match(r"^(?P<sensor>.+)_roll_(?P<stat>mean|std|slope)_(?P<w>\d+)d$", feature_name)
    if m:
        sensor = m.group("sensor")
        stat = m.group("stat")
        w = m.group("w")
        label, unit = SENSOR_DISPLAY.get(sensor, (sensor.replace("_", " ").capitalize(), ""))
        if stat == "mean":
            return f"{w}-day average {label.lower()} is {feature_value:.2f}{unit}"
        if stat == "std":
            return f"{w}-day {label.lower()} volatility is {feature_value:.2f}{unit}"
        trend = "rising" if feature_value >= 0 else "falling"
        return f"{label} is {trend} ({feature_value:+.3f}{unit}/day over {w}d)"

    # Fault code counts
    m_fc = re.match(r"^fault_codes_sum_(?P<w>\d+)d$", feature_name)
    if m_fc:
        w = m_fc.group("w")
        return f"{feature_value:.0f} fault code(s) recorded in the last {w} days"

    if feature_name == "days_since_last_fault":
        return f"{feature_value:.0f} day(s) since last non-zero fault code"
    if feature_name == "days_since_last_breakdown":
        return f"{feature_value:.0f} day(s) since last breakdown"
    if feature_name == "breakdown_count_so_far":
        return f"{feature_value:.0f} prior breakdown(s) recorded on this bus"
    if feature_name == "engine_hours":
        return f"Cumulative engine usage is {feature_value:,.0f} hours"
    if feature_name == "adblue_consumption_rate_7d":
        return f"AdBlue consumption rate is {feature_value:.2f}%/day over 7d"
    if feature_name == "engine_rpm":
        return f"Engine RPM is {feature_value:.0f} RPM"
    if feature_name == "intake_air_temp_c":
        return f"Intake air temperature is {feature_value:.1f} C"

    return f"{feature_name.replace('_', ' ')} is {feature_value:.2f}"


def compute_top_reasons_from_shap(
    X: pd.DataFrame,
    pos_shap: np.ndarray,
    top_n: int = 3,
) -> pd.DataFrame:
    """Build top-N plain-English reason columns from positive-class SHAP values."""
    feature_names = list(X.columns)
    values = X.to_numpy(dtype=float)
    n_rows = values.shape[0]
    if values.shape[1] < top_n:
        raise ValueError(f"Need at least {top_n} features to produce {top_n} reasons.")

    # Rank features by signed positive-class SHAP contribution descending
    top_indices = np.argsort(-pos_shap, axis=1)[:, :top_n]
    records: list[dict[str, str]] = []
    for i in range(n_rows):
        row_dict: dict[str, str] = {}
        for rank in range(top_n):
            f_idx = int(top_indices[i, rank])
            row_dict[f"top_reason_{rank + 1}"] = format_plain_english_reason(
                feature_names[f_idx], float(values[i, f_idx])
            )
        records.append(row_dict)
    return pd.DataFrame(records, index=X.index)


def explain_with_tree_shap(
    rf_model: Any,
    X: pd.DataFrame,
    top_n: int = 3,
) -> tuple[np.ndarray, pd.DataFrame]:
    """Run shap.TreeExplainer on an underlying RandomForest and return (pos_shap, reasons_df)."""
    explainer = shap.TreeExplainer(rf_model)
    raw_shap = explainer.shap_values(X, check_additivity=False)
    pos_shap = extract_positive_shap_values(raw_shap)
    reasons_df = compute_top_reasons_from_shap(X, pos_shap, top_n=top_n)
    return pos_shap, reasons_df


def compute_and_plot_permutation_importance(
    rf_model: Any,
    X_test: pd.DataFrame,
    y_test: np.ndarray,
    fig_path: Path,
    n_repeats: int = 3,
    top_n: int = 20,
) -> pd.DataFrame:
    """Compute test-set permutation importance (PR-AUC) and save a global importance plot."""
    perm = permutation_importance(
        rf_model,
        X_test,
        y_test,
        scoring="average_precision",
        n_repeats=n_repeats,
        random_state=RANDOM_STATE,
        n_jobs=1,
    )
    imp_df = (
        pd.DataFrame(
            {
                "feature": list(X_test.columns),
                "importance_mean": perm.importances_mean,
                "importance_std": perm.importances_std,
            }
        )
        .sort_values("importance_mean", ascending=False)
        .reset_index(drop=True)
    )

    top_df = imp_df.head(top_n).iloc[::-1]
    fig_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9, 6.5))
    ax.barh(
        top_df["feature"],
        top_df["importance_mean"],
        xerr=top_df["importance_std"],
        color="#2b5c8f",
        alpha=0.9,
        ecolor="#444444",
        capsize=2.5,
    )
    ax.set_xlabel("Mean Decrease in Test PR-AUC (average_precision)")
    ax.set_title(
        f"Global Permutation Importance — Top {top_n} Features (Synthetic Data)"
    )
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(fig_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return imp_df


def run_explain(
    features_path: Path = FEATURES_PATH,
    models_dir: Path = MODELS_DIR,
    figures_dir: Path = FIGURES_DIR,
    reports_dir: Path = REPORTS_DIR,
) -> dict[str, Any]:
    """Compute permutation importance on the test set and save global importance plot."""
    df = pd.read_parquet(features_path)
    feature_cols = joblib.load(models_dir / "feature_cols.joblib")
    rf_tuned = joblib.load(models_dir / "rf_tuned.joblib")
    rf_tuned.n_jobs = 1  # avoid repeated thread-pool overhead across 225 scoring calls

    _, _, _, test_df = make_default_splits(df)
    X_test = test_df[feature_cols]
    y_test = test_df[FEATURE_TARGET_COL].to_numpy()

    fig_path = figures_dir / "global_importance.png"
    print(f"Computing permutation importance (n_repeats=3, {len(feature_cols)} features)...", flush=True)
    imp_df = compute_and_plot_permutation_importance(
        rf_tuned, X_test, y_test, fig_path=fig_path, n_repeats=3, top_n=20
    )

    csv_path = reports_dir / "permutation_importance.csv"
    imp_df.to_csv(csv_path, index=False)
    return {"fig_path": fig_path, "csv_path": csv_path, "top_features": imp_df.head(10)}


if __name__ == "__main__":
    result = run_explain()
    print(f"Saved global importance plot to {result['fig_path']}")
    print("Top 10 features by test permutation importance (PR-AUC):")
    for row in result["top_features"].itertuples(index=False):
        print(f"  {row.feature}: {row.importance_mean:.5f} +/- {row.importance_std:.5f}")
