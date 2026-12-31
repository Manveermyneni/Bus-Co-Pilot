"""Training, tuning, comparison, and calibration pipeline for Module 1."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from imblearn.ensemble import BalancedRandomForestClassifier
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.model_selection import RandomizedSearchCV, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from fleet_engine.config import (
    BRF_N_ESTIMATORS,
    CALIBRATION_METHOD,
    CV_N_SPLITS,
    CV_TREE_N_ESTIMATORS,
    FEATURES_PATH,
    FEATURE_TARGET_COL,
    GROUP_KFOLD_SPLITS,
    ID_COL,
    MODELS_DIR,
    PURGE_GAP,
    RANDOM_STATE,
    REPORTS_DIR,
    RF_N_ESTIMATORS,
    RF_TUNING_N_ESTIMATORS,
    RF_TUNING_N_ITER,
    TIME_COL,
    WARMUP_DAYS,
)
from fleet_engine.features import get_feature_columns
from fleet_engine.split import (
    PurgedTimeSeriesSplit,
    get_group_kfold_splits,
    make_default_splits,
    verify_split_integrity,
)


def _sklearn_version_tuple() -> tuple[int, int]:
    parts = sklearn.__version__.split(".")
    return int(parts[0]), int(parts[1])


def _make_prefit_calibrator(estimator: Any, method: str = CALIBRATION_METHOD) -> CalibratedClassifierCV:
    """Build CalibratedClassifierCV compatible with scikit-learn >=1.6 and older versions."""
    if _sklearn_version_tuple() >= (1, 6):
        from sklearn.frozen import FrozenEstimator

        return CalibratedClassifierCV(estimator=FrozenEstimator(estimator), method=method)
    return CalibratedClassifierCV(estimator=estimator, method=method, cv="prefit")


def _make_baseline_rf(n_estimators: int = RF_N_ESTIMATORS) -> RandomForestClassifier:
    """Create the baseline RandomForestClassifier defined in project specs."""
    return RandomForestClassifier(
        n_estimators=n_estimators,
        max_features="sqrt",
        class_weight="balanced_subsample",
        n_jobs=-1,
        random_state=RANDOM_STATE,
    )


def _make_brf(n_estimators: int = BRF_N_ESTIMATORS) -> BalancedRandomForestClassifier:
    """Create BalancedRandomForestClassifier for class-imbalance comparison."""
    return BalancedRandomForestClassifier(
        n_estimators=n_estimators,
        max_features="sqrt",
        min_samples_leaf=5,
        n_jobs=-1,
        random_state=RANDOM_STATE,
    )


def _make_logreg_pipeline() -> Pipeline:
    """Create scaled LogisticRegression pipeline for linear baseline comparison."""
    return Pipeline(
        [
            ("scaler", StandardScaler()),
            (
                "clf",
                LogisticRegression(
                    class_weight="balanced",
                    max_iter=2000,
                    random_state=RANDOM_STATE,
                ),
            ),
        ]
    )


def _evaluate_cv_pr_auc(
    estimator: Any,
    X: pd.DataFrame,
    y: pd.Series,
    cv: Any,
    groups: pd.Series | None = None,
) -> tuple[float, float, list[float]]:
    """Evaluate average_precision (PR-AUC) across CV folds."""
    scores = cross_val_score(
        estimator,
        X,
        y,
        cv=cv,
        groups=groups,
        scoring="average_precision",
        n_jobs=1,
    )
    return float(np.mean(scores)), float(np.std(scores)), [float(s) for s in scores]


def tune_random_forest(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    days_train: pd.Series,
    cv: PurgedTimeSeriesSplit,
    n_iter: int = RF_TUNING_N_ITER,
) -> RandomizedSearchCV:
    """Tune RandomForest hyperparameters with RandomizedSearchCV on PR-AUC."""
    param_distributions = {
        "min_samples_leaf": list(range(5, 31)),
        "max_depth": [None, 6, 8, 10, 12, 16, 20, 25],
        "max_features": ["sqrt", "log2", 0.2, 0.3, 0.5],
    }
    search = RandomizedSearchCV(
        estimator=_make_baseline_rf(n_estimators=RF_TUNING_N_ESTIMATORS),
        param_distributions=param_distributions,
        n_iter=n_iter,
        scoring="average_precision",
        cv=cv,
        random_state=RANDOM_STATE,
        n_jobs=1,
        refit=False,
        verbose=1,
    )
    search.fit(X_train, y_train, groups=days_train)
    return search


def calibrate_on_validation(
    best_params: dict[str, Any],
    X_fit: pd.DataFrame,
    y_fit: pd.Series,
    X_val: pd.DataFrame,
    y_val: pd.Series,
    method: str = CALIBRATION_METHOD,
) -> tuple[RandomForestClassifier, CalibratedClassifierCV, dict[str, float]]:
    """Fit tuned RF on train_fit and sigmoid-calibrate it on the validation slice."""
    rf_fit = _make_baseline_rf(n_estimators=RF_N_ESTIMATORS).set_params(**best_params)
    rf_fit.fit(X_fit, y_fit)

    calibrator = _make_prefit_calibrator(rf_fit, method=method)
    calibrator.fit(X_val, y_val)

    raw_val_prob = rf_fit.predict_proba(X_val)[:, 1]
    cal_val_prob = calibrator.predict_proba(X_val)[:, 1]

    val_metrics = {
        "raw_val_pr_auc": float(average_precision_score(y_val, raw_val_prob)),
        "cal_val_pr_auc": float(average_precision_score(y_val, cal_val_prob)),
        "raw_val_brier": float(brier_score_loss(y_val, raw_val_prob)),
        "cal_val_brier": float(brier_score_loss(y_val, cal_val_prob)),
        "val_positive_rate": float(y_val.mean()),
        "val_positive_rows": float(y_val.sum()),
    }
    return rf_fit, calibrator, val_metrics


def write_training_log(
    output_path: Path,
    split_info: dict[str, int],
    val_info: dict[str, int],
    feature_cols: list[str],
    cv_results: dict[str, dict[str, Any]],
    best_params: dict[str, Any],
    best_cv_score: float,
    val_metrics: dict[str, float],
    model_paths: dict[str, Path],
) -> Path:
    """Write training parameters, CV scores, and calibration stats to reports/training_log.md."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cal_api = (
        f"FrozenEstimator (sklearn {sklearn.__version__})"
        if _sklearn_version_tuple() >= (1, 6)
        else f"cv='prefit' (sklearn {sklearn.__version__})"
    )
    lines: list[str] = [
        "# Training Log (Module 1)",
        "",
        "> **Note:** All models in this report were trained on **synthetic** bus telemetry data (`data/features.parquet`).",
        "",
        "## 1. Chronological Split & Purge Gap",
        f"- **Warm-up Dropped:** first `{WARMUP_DAYS}` days per bus (all modeled rows have full 31-day baseline window `t-45..t-15`)",
        "- **Right-censored Rows (`target_7d = NaN`):** excluded from training, calibration, threshold selection, GroupKFold, and test metrics",
        f"- **Features Used:** {len(feature_cols)} columns",
        (
            f"- **Train Set:** {split_info['train_rows']:,} rows "
            f"(days {split_info['train_min_day']}–{split_info['train_max_day']})"
        ),
        (
            f"- **Purge Gap (Train→Test):** {split_info['actual_purge_gap_days']} days "
            f"(configured `PURGE_GAP={PURGE_GAP}`)"
        ),
        (
            f"- **Test Set:** {split_info['test_rows']:,} rows "
            f"(days {split_info['test_min_day']}–{split_info['test_max_day']})"
        ),
        (
            f"- **Train-Fit Slice (pre-calibration):** {val_info['train_fit_rows']:,} rows "
            f"(days {val_info['train_fit_min_day']}–{val_info['train_fit_max_day']})"
        ),
        (
            f"- **Validation Slice (calibration/threshold):** {val_info['val_rows']:,} rows "
            f"(days {val_info['val_min_day']}–{val_info['val_max_day']}, "
            f"purge gap={val_info['fit_val_purge_gap']} days)"
        ),
        "",
        "## 2. Cross-Validation Comparison (PR-AUC / `average_precision`)",
        f"Purged Time-Series CV: `{CV_N_SPLITS}` expanding-window folds, `purge_gap={PURGE_GAP}` days. "
        f"Robustness check: `{GROUP_KFOLD_SPLITS}`-fold `GroupKFold` by `{ID_COL}` (right-censored rows excluded).",
        "",
        "| Model | Purged TS CV Mean | Purged TS CV Std | GroupKFold Mean | GroupKFold Std |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for name, res in cv_results.items():
        lines.append(
            f"| {name} | {res['ts_mean']:.4f} | {res['ts_std']:.4f} | "
            f"{res['gkf_mean']:.4f} | {res['gkf_std']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## 3. Tuned RandomForest Hyperparameters",
            f"- **Best Purged TS CV PR-AUC (`RandomizedSearchCV`, n_iter={RF_TUNING_N_ITER}):** `{best_cv_score:.4f}`",
            "- **Best Params:**",
        ]
    )
    for k, v in sorted(best_params.items()):
        lines.append(f"  - `{k}`: `{v}`")

    lines.extend(
        [
            "",
            f"## 4. Calibration on Validation Slice (`method={CALIBRATION_METHOD}`, `{cal_api}`)",
            "> **Note:** The validation slice contains only ~20 breakdown events, so probability calibration is approximate.",
            f"- **Validation Positive Rows:** {int(val_metrics['val_positive_rows'])} ({100.0 * val_metrics['val_positive_rate']:.3f}%)",
            f"- **PR-AUC (uncalibrated RF on val):** {val_metrics['raw_val_pr_auc']:.4f}",
            f"- **PR-AUC (sigmoid-calibrated RF on val):** {val_metrics['cal_val_pr_auc']:.4f}",
            f"- **Brier Score (uncalibrated RF on val):** {val_metrics['raw_val_brier']:.5f}",
            f"- **Brier Score (sigmoid-calibrated RF on val):** {val_metrics['cal_val_brier']:.5f}",
            "",
            "## 5. Saved Model Artifacts",
        ]
    )
    for label, path in model_paths.items():
        lines.append(f"- `{label}`: `{path}`")

    lines.append("")
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def run_training(
    features_path: Path = FEATURES_PATH,
    models_dir: Path = MODELS_DIR,
    reports_dir: Path = REPORTS_DIR,
    n_iter: int = RF_TUNING_N_ITER,
) -> dict[str, Any]:
    """Execute full training, CV comparison, calibration, and artifact persistence."""
    df = pd.read_parquet(features_path)
    feature_cols = get_feature_columns(df)

    train_df, train_fit_df, val_df, test_df = make_default_splits(df)
    assert (train_df[TIME_COL] >= WARMUP_DAYS).all(), "Training contains rows with day < WARMUP_DAYS"
    assert train_df[FEATURE_TARGET_COL].notna().all(), "Training contains NaN target_7d rows"
    assert val_df[FEATURE_TARGET_COL].notna().all(), "Validation contains NaN target_7d rows"
    assert test_df[FEATURE_TARGET_COL].notna().all(), "Test contains NaN target_7d rows"

    split_info = verify_split_integrity(train_df, test_df, purge_gap=PURGE_GAP)
    val_info = {
        "train_fit_rows": int(len(train_fit_df)),
        "train_fit_min_day": int(train_fit_df[TIME_COL].min()),
        "train_fit_max_day": int(train_fit_df[TIME_COL].max()),
        "val_rows": int(len(val_df)),
        "val_min_day": int(val_df[TIME_COL].min()),
        "val_max_day": int(val_df[TIME_COL].max()),
        "fit_val_purge_gap": int(val_df[TIME_COL].min() - train_fit_df[TIME_COL].max() - 1),
    }

    X_train, y_train = train_df[feature_cols], train_df[FEATURE_TARGET_COL].astype(int)
    days_train = train_df[TIME_COL]
    X_fit, y_fit = train_fit_df[feature_cols], train_fit_df[FEATURE_TARGET_COL].astype(int)
    X_val, y_val = val_df[feature_cols], val_df[FEATURE_TARGET_COL].astype(int)

    ts_cv = PurgedTimeSeriesSplit(n_splits=CV_N_SPLITS, purge_gap=PURGE_GAP)
    gkf_splits = get_group_kfold_splits(train_df, n_splits=GROUP_KFOLD_SPLITS)

    print(
        f"[1/5] Tuning RandomForest ({n_iter} iters x {CV_N_SPLITS} folds, "
        f"{RF_TUNING_N_ESTIMATORS} trees)...",
        flush=True,
    )
    search = tune_random_forest(X_train, y_train, days_train, cv=ts_cv, n_iter=n_iter)
    best_params = dict(search.best_params_)
    best_cv_score = float(search.best_score_)
    print(f"      Best CV PR-AUC: {best_cv_score:.4f} | params={best_params}", flush=True)

    print("[2/5] Running CV comparison (Purged TS CV + GroupKFold)...", flush=True)
    candidates = {
        "RandomForest (baseline)": _make_baseline_rf(n_estimators=CV_TREE_N_ESTIMATORS),
        "RandomForest (tuned)": _make_baseline_rf(n_estimators=CV_TREE_N_ESTIMATORS).set_params(
            **best_params
        ),
        "BalancedRandomForest": _make_brf(n_estimators=CV_TREE_N_ESTIMATORS),
        "LogisticRegression (scaled)": _make_logreg_pipeline(),
    }
    cv_results: dict[str, dict[str, Any]] = {}
    for name, est in candidates.items():
        ts_mean, ts_std, ts_folds = _evaluate_cv_pr_auc(
            est, X_train, y_train, cv=ts_cv, groups=days_train
        )
        gkf_mean, gkf_std, gkf_folds = _evaluate_cv_pr_auc(
            est, X_train, y_train, cv=gkf_splits
        )
        cv_results[name] = {
            "ts_mean": ts_mean,
            "ts_std": ts_std,
            "ts_folds": ts_folds,
            "gkf_mean": gkf_mean,
            "gkf_std": gkf_std,
            "gkf_folds": gkf_folds,
        }
        print(
            f"      {name}: TS={ts_mean:.4f}+/-{ts_std:.4f}, "
            f"GKF={gkf_mean:.4f}+/-{gkf_std:.4f}",
            flush=True,
        )

    print("[3/5] Fitting final models (500 trees) on full train set...", flush=True)
    rf_baseline = _make_baseline_rf(n_estimators=RF_N_ESTIMATORS).fit(X_train, y_train)
    rf_tuned = (
        _make_baseline_rf(n_estimators=RF_N_ESTIMATORS)
        .set_params(**best_params)
        .fit(X_train, y_train)
    )
    brf = _make_brf(n_estimators=BRF_N_ESTIMATORS).fit(X_train, y_train)
    logreg = _make_logreg_pipeline().fit(X_train, y_train)

    print(
        f"[4/5] Calibrating tuned RF (sigmoid, sklearn {sklearn.__version__}) on validation slice...",
        flush=True,
    )
    rf_tuned_fit, rf_calibrated, val_metrics = calibrate_on_validation(
        best_params=best_params,
        X_fit=X_fit,
        y_fit=y_fit,
        X_val=X_val,
        y_val=y_val,
        method=CALIBRATION_METHOD,
    )

    print("[5/5] Saving models and writing training_log.md...", flush=True)
    models_dir.mkdir(parents=True, exist_ok=True)
    model_paths = {
        "rf_baseline": models_dir / "rf_baseline.joblib",
        "rf_tuned": models_dir / "rf_tuned.joblib",
        "rf_tuned_fit": models_dir / "rf_tuned_fit.joblib",
        "rf_calibrated": models_dir / "rf_calibrated.joblib",
        "brf": models_dir / "brf.joblib",
        "logreg": models_dir / "logreg.joblib",
        "feature_cols": models_dir / "feature_cols.joblib",
    }
    joblib.dump(rf_baseline, model_paths["rf_baseline"])
    joblib.dump(rf_tuned, model_paths["rf_tuned"])
    joblib.dump(rf_tuned_fit, model_paths["rf_tuned_fit"])
    joblib.dump(rf_calibrated, model_paths["rf_calibrated"])
    joblib.dump(brf, model_paths["brf"])
    joblib.dump(logreg, model_paths["logreg"])
    joblib.dump(feature_cols, model_paths["feature_cols"])

    log_path = write_training_log(
        output_path=reports_dir / "training_log.md",
        split_info=split_info,
        val_info=val_info,
        feature_cols=feature_cols,
        cv_results=cv_results,
        best_params=best_params,
        best_cv_score=best_cv_score,
        val_metrics=val_metrics,
        model_paths=model_paths,
    )
    return {
        "log_path": log_path,
        "best_params": best_params,
        "best_cv_score": best_cv_score,
        "cv_results": cv_results,
        "val_metrics": val_metrics,
    }


if __name__ == "__main__":
    results = run_training()
    print(f"Training complete. Log saved to {results['log_path']}")
    print(f"Best tuned RF Purged TS CV PR-AUC: {results['best_cv_score']:.4f}")
    print(f"Best params: {results['best_params']}")
    print(
        f"Calibrated val Brier: {results['val_metrics']['cal_val_brier']:.5f} "
        f"(raw: {results['val_metrics']['raw_val_brier']:.5f})"
    )
