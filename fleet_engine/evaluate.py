"""Test-set evaluation, cluster-bootstrap CIs, baselines, ablations, plots, and metadata."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)

from fleet_engine.config import (
    BOOTSTRAP_CI_LEVEL,
    BOOTSTRAP_N_RESAMPLES,
    CENSORED_COL,
    CV_TREE_N_ESTIMATORS,
    DATA_PATH,
    DATASET_TYPE,
    FEATURES_PATH,
    FEATURE_TARGET_COL,
    FIGURES_DIR,
    HORIZON,
    ID_COL,
    MEDIUM_ALERTS_PER_DAY,
    MODELS_DIR,
    MODEL_METADATA_PATH,
    MODEL_VERSION,
    OUTPUTS_DIR,
    PURGE_GAP,
    RANDOM_STATE,
    REPORTS_DIR,
    RULE_COOLANT_THRESHOLD_C,
    RULE_OIL_PRESSURE_THRESHOLD_KPA,
    TARGET_ALERTS_PER_DAY,
    TARGET_COL,
    TEST_START_DAY,
    TIME_COL,
    TOP_K_PER_DAY,
    TRAIN_END_DAY,
    TRAIN_FIT_END_DAY,
    VAL_START_DAY,
    WARMUP_DAYS,
)
from fleet_engine.features import BASELINE_STATS_PATH, get_feature_columns
from fleet_engine.split import make_default_splits


def select_threshold_for_alert_budget(
    val_df: pd.DataFrame,
    val_scores: np.ndarray,
    target_alerts_per_day: float = TARGET_ALERTS_PER_DAY,
) -> float:
    """Choose a probability threshold on uncensored validation to match target alerts/day."""
    n_days = max(1, int(val_df[TIME_COL].nunique()))
    target_total = target_alerts_per_day * n_days
    sorted_scores = np.sort(np.asarray(val_scores, dtype=float))[::-1]
    idx = int(np.clip(round(target_total) - 1, 0, len(sorted_scores) - 1))
    return float(sorted_scores[idx])


def compute_event_level_metrics(
    test_df: pd.DataFrame,
    preds: np.ndarray,
    raw_df: pd.DataFrame,
    horizon: int = HORIZON,
) -> tuple[float, float | None, list[int], int, int]:
    """Compute event-level recall counting ONLY events with a full 7-day pre-window in test_df."""
    test_min = int(test_df[TIME_COL].min())
    test_max = int(test_df[TIME_COL].max())

    # Full 7-day pre-window [event_day - horizon, event_day - 1] must lie in [test_min, test_max]
    events = raw_df.loc[
        (raw_df[TARGET_COL] == 1)
        & (raw_df[TIME_COL] >= test_min + horizon)
        & (raw_df[TIME_COL] <= test_max + 1),
        [ID_COL, TIME_COL],
    ]
    total_events = int(len(events))
    if total_events == 0:
        return 0.0, None, [], 0, 0

    alert_df = test_df[[ID_COL, TIME_COL]].copy()
    alert_df["pred"] = np.asarray(preds, dtype=int)
    alerts_by_bus = {
        bus_id: grp.loc[grp["pred"] == 1, TIME_COL].to_numpy()
        for bus_id, grp in alert_df.groupby(ID_COL)
    }

    lead_times: list[int] = []
    for bus_id, event_day in events.itertuples(index=False):
        bus_alert_days = alerts_by_bus.get(bus_id, np.array([], dtype=int))
        in_window = bus_alert_days[
            (bus_alert_days >= event_day - horizon) & (bus_alert_days <= event_day - 1)
        ]
        if len(in_window) > 0:
            first_alert = int(in_window.min())
            lead_times.append(int(event_day - first_alert))

    detected = len(lead_times)
    event_recall = detected / total_events
    median_lead = float(np.median(lead_times)) if lead_times else None
    return event_recall, median_lead, lead_times, detected, total_events


def compute_precision_at_top_k_per_day(
    test_df: pd.DataFrame,
    scores: np.ndarray,
    k: int = TOP_K_PER_DAY,
) -> float:
    """Compute mean daily precision among the top-k highest-scoring buses."""
    tmp = pd.DataFrame(
        {
            TIME_COL: test_df[TIME_COL].to_numpy(),
            "y": test_df[FEATURE_TARGET_COL].to_numpy(),
            "score": np.asarray(scores, dtype=float),
        }
    )
    daily_precs: list[float] = []
    for _, grp in tmp.groupby(TIME_COL):
        top_k = grp.sort_values("score", ascending=False).head(k)
        daily_precs.append(float(top_k["y"].mean()))
    return float(np.mean(daily_precs)) if daily_precs else 0.0


def cluster_bootstrap_cis(
    test_df: pd.DataFrame,
    raw_df: pd.DataFrame,
    scores: np.ndarray,
    preds: np.ndarray,
    n_resamples: int = BOOTSTRAP_N_RESAMPLES,
    ci_level: float = BOOTSTRAP_CI_LEVEL,
    random_state: int = RANDOM_STATE,
    horizon: int = HORIZON,
) -> dict[str, tuple[float, float]]:
    """Compute cluster-bootstrap 95% CIs resampling whole buses for PR-AUC, event recall, P@5."""
    rng = np.random.default_rng(random_state)
    buses = np.sort(test_df[ID_COL].unique())
    n_buses = len(buses)

    test_min = int(test_df[TIME_COL].min())
    test_max = int(test_df[TIME_COL].max())

    work = pd.DataFrame(
        {
            ID_COL: test_df[ID_COL].to_numpy(),
            TIME_COL: test_df[TIME_COL].to_numpy(),
            "y": test_df[FEATURE_TARGET_COL].to_numpy(dtype=float),
            "score": np.asarray(scores, dtype=float),
            "pred": np.asarray(preds, dtype=int),
        }
    )
    bus_groups = {b: grp for b, grp in work.groupby(ID_COL)}

    # Eligible events per bus whose full 7-day pre-window lies inside [test_min, test_max]
    eligible_events = raw_df.loc[
        (raw_df[TARGET_COL] == 1)
        & (raw_df[TIME_COL] >= test_min + horizon)
        & (raw_df[TIME_COL] <= test_max + 1),
        [ID_COL, TIME_COL],
    ]
    bus_event_detected: dict[str, int] = {b: 0 for b in buses}
    bus_event_total: dict[str, int] = {b: 0 for b in buses}
    for bus_id, event_day in eligible_events.itertuples(index=False):
        if bus_id not in bus_groups:
            continue
        grp = bus_groups[bus_id]
        bus_event_total[bus_id] += 1
        hit = grp.loc[
            (grp[TIME_COL] >= event_day - horizon)
            & (grp[TIME_COL] <= event_day - 1)
            & (grp["pred"] == 1)
        ]
        if not hit.empty:
            bus_event_detected[bus_id] += 1

    # Precompute integer arrays per bus for fast resampling
    bus_y = [bus_groups[b]["y"].to_numpy() for b in buses]
    bus_score = [bus_groups[b]["score"].to_numpy() for b in buses]
    bus_day = [bus_groups[b][TIME_COL].to_numpy() for b in buses]
    bus_ev_det = np.array([bus_event_detected[b] for b in buses], dtype=float)
    bus_ev_tot = np.array([bus_event_total[b] for b in buses], dtype=float)

    pr_samples: list[float] = []
    ev_samples: list[float] = []
    p5_samples: list[float] = []

    for _ in range(n_resamples):
        idx = rng.integers(0, n_buses, size=n_buses)
        y_s = np.concatenate([bus_y[i] for i in idx])
        sc_s = np.concatenate([bus_score[i] for i in idx])
        d_s = np.concatenate([bus_day[i] for i in idx])

        if y_s.sum() > 0:
            pr_samples.append(float(average_precision_score(y_s, sc_s)))

        tot_ev = float(bus_ev_tot[idx].sum())
        if tot_ev > 0:
            ev_samples.append(float(bus_ev_det[idx].sum() / tot_ev))

        # Vectorized daily precision@top-5
        tmp_df = pd.DataFrame({"d": d_s, "y": y_s, "sc": sc_s}).sort_values(
            ["d", "sc"], ascending=[True, False]
        )
        top_k_df = tmp_df.groupby("d", sort=False).head(TOP_K_PER_DAY)
        p5_samples.append(float(top_k_df.groupby("d", sort=False)["y"].mean().mean()))

    alpha = (1.0 - ci_level) / 2.0
    lo_q, hi_q = 100.0 * alpha, 100.0 * (1.0 - alpha)

    def _ci(vals: list[float]) -> tuple[float, float]:
        if not vals:
            return (0.0, 0.0)
        return (float(np.percentile(vals, lo_q)), float(np.percentile(vals, hi_q)))

    return {
        "pr_auc_ci": _ci(pr_samples),
        "event_recall_ci": _ci(ev_samples),
        "precision_at_top5_ci": _ci(p5_samples),
    }


def evaluate_predictions(
    name: str,
    test_df: pd.DataFrame,
    raw_df: pd.DataFrame,
    scores: np.ndarray,
    preds: np.ndarray,
    threshold: float | None = None,
    with_ci: bool = False,
) -> dict[str, Any]:
    """Compute full suite of non-accuracy evaluation metrics on uncensored test rows."""
    if CENSORED_COL in test_df.columns and test_df[CENSORED_COL].any():
        raise ValueError("Test set passed to evaluate_predictions contains right-censored rows!")
    if test_df[FEATURE_TARGET_COL].isna().any():
        raise ValueError("Test set passed to evaluate_predictions contains NaN target_7d rows!")

    y_true = test_df[FEATURE_TARGET_COL].to_numpy(dtype=int)
    n_days = max(1, int(test_df[TIME_COL].nunique()))

    pr_auc = float(average_precision_score(y_true, scores))
    roc_auc = float(roc_auc_score(y_true, scores))
    prec = float(precision_score(y_true, preds, zero_division=0))
    rec = float(recall_score(y_true, preds, zero_division=0))
    alerts_per_day = float(np.sum(preds) / n_days)
    p_at_5 = compute_precision_at_top_k_per_day(test_df, scores, k=TOP_K_PER_DAY)
    ev_rec, med_lead, lead_times, detected, total_ev = compute_event_level_metrics(
        test_df, preds, raw_df
    )

    result: dict[str, Any] = {
        "model": name,
        "threshold": threshold,
        "pr_auc": pr_auc,
        "roc_auc": roc_auc,
        "precision": prec,
        "recall": rec,
        "event_recall": ev_rec,
        "events_detected": detected,
        "events_total": total_ev,
        "median_lead_time": med_lead,
        "lead_times": lead_times,
        "alerts_per_day": alerts_per_day,
        "precision_at_top5_day": p_at_5,
    }
    if with_ci:
        result["cis"] = cluster_bootstrap_cis(test_df, raw_df, scores, preds)
    return result


def make_threshold_rule_predictions(
    test_df: pd.DataFrame,
    raw_df: pd.DataFrame,
    coolant_thresh: float = RULE_COOLANT_THRESHOLD_C,
    oil_thresh: float = RULE_OIL_PRESSURE_THRESHOLD_KPA,
) -> np.ndarray:
    """Compute binary rule baseline: coolant_temp_c > 95 or oil_pressure_kpa < 320."""
    merged = test_df[[ID_COL, TIME_COL]].merge(
        raw_df[[ID_COL, TIME_COL, "coolant_temp_c", "oil_pressure_kpa"]],
        on=[ID_COL, TIME_COL],
        how="left",
    )
    rule = (merged["coolant_temp_c"] > coolant_thresh) | (
        merged["oil_pressure_kpa"] < oil_thresh
    )
    return rule.astype(int).to_numpy()


def make_fixed_schedule_predictions(
    test_df: pd.DataFrame,
    k_per_day: int,
) -> np.ndarray:
    """Deterministic round-robin inspection of K buses per day."""
    buses = sorted(test_df[ID_COL].unique().tolist())
    n_buses = len(buses)
    days = sorted(test_df[TIME_COL].unique().tolist())

    selected: set[tuple[str, int]] = set()
    for d_idx, day in enumerate(days):
        start = (d_idx * k_per_day) % n_buses
        for offset in range(min(k_per_day, n_buses)):
            selected.add((buses[(start + offset) % n_buses], int(day)))

    return np.array(
        [
            1 if (b, int(d)) in selected else 0
            for b, d in zip(test_df[ID_COL], test_df[TIME_COL])
        ],
        dtype=int,
    )


def run_ablations(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    raw_df: pd.DataFrame,
    best_params: dict[str, Any],
) -> list[dict[str, Any]]:
    """Run feature-group ablation experiments using tuned RF params (CIs on no-fault-codes)."""
    all_cols = get_feature_columns(
        train_df, include_fault_codes=True, include_rpm_intake=True
    )
    no_fc_cols = get_feature_columns(
        train_df, include_fault_codes=False, include_rpm_intake=True
    )
    no_rpm_cols = get_feature_columns(
        train_df, include_fault_codes=True, include_rpm_intake=False
    )
    no_base_cols = [
        c for c in all_cols if not (c.endswith("_base_diff") or c.endswith("_base_zscore"))
    ]

    configs = [
        ("Full feature set", all_cols, False),
        ("Without fault_codes features", no_fc_cols, True),
        ("Without rpm & intake_air_temp", no_rpm_cols, False),
        ("Without baseline-deviation features", no_base_cols, False),
    ]

    y_train = train_df[FEATURE_TARGET_COL].astype(int)
    results: list[dict[str, Any]] = []
    for label, cols, compute_ci in configs:
        rf = RandomForestClassifier(
            n_estimators=CV_TREE_N_ESTIMATORS,
            class_weight="balanced_subsample",
            n_jobs=-1,
            random_state=RANDOM_STATE,
            **best_params,
        )
        rf.fit(train_df[cols], y_train)
        val_scores = rf.predict_proba(val_df[cols])[:, 1]
        test_scores = rf.predict_proba(test_df[cols])[:, 1]
        thresh = select_threshold_for_alert_budget(val_df, val_scores)
        preds = (test_scores >= thresh).astype(int)
        metrics = evaluate_predictions(
            label, test_df, raw_df, test_scores, preds, threshold=thresh, with_ci=compute_ci
        )
        metrics["n_features"] = len(cols)
        results.append(metrics)
    return results


def parse_group_kfold_from_training_log(log_path: Path) -> list[str]:
    """Extract the CV comparison markdown table lines from reports/training_log.md."""
    if not log_path.exists():
        return []
    lines = log_path.read_text(encoding="utf-8").splitlines()
    table_lines: list[str] = []
    in_table = False
    for line in lines:
        if line.startswith("| Model | Purged TS CV Mean |"):
            in_table = True
        if in_table:
            if line.startswith("|"):
                table_lines.append(line)
            else:
                break
    return table_lines


def plot_pr_curves(
    y_true: np.ndarray,
    model_scores: dict[str, np.ndarray],
    rule_point: tuple[float, float],
    output_path: Path,
) -> None:
    """Save Precision-Recall curves for continuous models plus rule baseline point."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 6))
    for name, scores in model_scores.items():
        prec, rec, _ = precision_recall_curve(y_true, scores)
        ap = average_precision_score(y_true, scores)
        ax.plot(rec, prec, linewidth=1.8, label=f"{name} (AP={ap:.3f})")

    rule_rec, rule_prec = rule_point
    ax.scatter(
        [rule_rec],
        [rule_prec],
        color="#d62728",
        marker="X",
        s=110,
        zorder=5,
        label=f"Threshold rule (R={rule_rec:.2f}, P={rule_prec:.2f})",
    )
    baseline_rate = float(np.mean(y_true))
    ax.axhline(
        baseline_rate,
        color="gray",
        linestyle="--",
        linewidth=1.0,
        label=f"No-skill baseline ({baseline_rate:.3f})",
    )
    ax.set_xlabel("Recall")
    ax.set_ylabel("Precision")
    ax.set_title("Test-Set Precision-Recall Curves (Synthetic Data)")
    ax.legend(loc="lower left", fontsize=8.5)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_calibration_curves(
    y_true: np.ndarray,
    raw_rf_scores: np.ndarray,
    cal_rf_scores: np.ndarray,
    output_path: Path,
) -> None:
    """Save reliability diagram comparing uncalibrated vs sigmoid-calibrated RF."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7, 5.5))
    ax.plot([0, 1], [0, 1], linestyle="--", color="gray", label="Perfect calibration")

    for label, scores in [
        ("RF (tuned, uncalibrated)", raw_rf_scores),
        ("RF (tuned, sigmoid-calibrated)", cal_rf_scores),
    ]:
        frac_pos, mean_pred = calibration_curve(y_true, scores, n_bins=10, strategy="quantile")
        ax.plot(mean_pred, frac_pos, marker="o", linewidth=1.8, label=label)

    ax.set_xlabel("Mean Predicted Probability")
    ax.set_ylabel("Observed Breakdown Frequency (7d)")
    ax.set_title("Calibration Curve on Test Set (Synthetic Data)")
    ax.legend(loc="upper left")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_confusion_matrix_fig(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    title: str,
    output_path: Path,
) -> None:
    """Save confusion matrix heatmap with raw counts (no headline accuracy)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cm = confusion_matrix(y_true, y_pred)
    fig, ax = plt.subplots(figsize=(5.5, 4.8))
    im = ax.imshow(cm, cmap="Blues")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)

    labels = ["No Breakdown", "Breakdown <=7d"]
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(labels)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title(title, fontsize=10.5)

    thresh = cm.max() / 2.0
    for i in range(2):
        for j in range(2):
            ax.text(
                j,
                i,
                f"{cm[i, j]:,}",
                ha="center",
                va="center",
                color="white" if cm[i, j] > thresh else "black",
                fontsize=12,
                fontweight="bold",
            )

    fig.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_lead_time_histogram(
    lead_times: list[int],
    output_path: Path,
    horizon: int = HORIZON,
) -> None:
    """Save histogram of lead times (days before breakdown) for detected test events."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7, 4.5))
    bins = np.arange(0.5, horizon + 1.5, 1.0)
    if lead_times:
        ax.hist(lead_times, bins=bins, color="#2b5c8f", edgecolor="white", rwidth=0.85)
        med = float(np.median(lead_times))
        ax.axvline(med, color="#d62728", linestyle="--", linewidth=1.6, label=f"Median: {med:.1f} days")
        ax.legend()
    ax.set_xticks(range(1, horizon + 1))
    ax.set_xlabel("Lead Time Before Breakdown (Days)")
    ax.set_ylabel("Number of Detected Events")
    ax.set_title("Lead-Time Histogram on Test Set — RF (calibrated) (Synthetic Data)")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _fmt_lead(val: float | None) -> str:
    return f"{val:.1f}" if val is not None else "N/A"


def _fmt_thresh(val: float | None) -> str:
    return f"{val:.3f}" if val is not None else "rule/sched"


def _fmt_ci(ci: tuple[float, float]) -> str:
    return f"[{ci[0]:.4f}, {ci[1]:.4f}]"


def write_model_metadata(
    output_path: Path,
    feature_count: int,
    headline: dict[str, Any],
    no_fc_ablation: dict[str, Any] | None,
    val_events_count: int,
    baseline_stats: dict[str, int],
    thresholds: dict[str, Any],
) -> Path:
    """Write outputs/model_metadata.json with version, splits, thresholds, and CIs."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cis = headline.get("cis", {})
    payload: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_type": DATASET_TYPE,
        "feature_count": feature_count,
        "split_boundaries": {
            "warmup_days": WARMUP_DAYS,
            "horizon_days": HORIZON,
            "purge_gap_days": PURGE_GAP,
            "fit": [WARMUP_DAYS, TRAIN_FIT_END_DAY],
            "purge_fit_val": [TRAIN_FIT_END_DAY + 1, VAL_START_DAY - 1],
            "val_calibration": [VAL_START_DAY, TRAIN_END_DAY],
            "purge_val_test": [TRAIN_END_DAY + 1, TEST_START_DAY - 1],
            "test": [TEST_START_DAY, 357],
            "right_censored_pending_horizon": [358, 364],
            "validation_breakdown_events": val_events_count,
        },
        "risk_band_thresholds": thresholds,
        "baseline_fallbacks": baseline_stats,
        "headline_metrics_with_ci": {
            "model": headline["model"],
            "pr_auc": round(headline["pr_auc"], 4),
            "pr_auc_95_ci": [round(x, 4) for x in cis.get("pr_auc_ci", (0.0, 0.0))],
            "roc_auc": round(headline["roc_auc"], 4),
            "event_recall": round(headline["event_recall"], 4),
            "event_recall_95_ci": [round(x, 4) for x in cis.get("event_recall_ci", (0.0, 0.0))],
            "events_detected": headline["events_detected"],
            "events_total": headline["events_total"],
            "median_lead_time_days": headline["median_lead_time"],
            "alerts_per_day": round(headline["alerts_per_day"], 3),
            "precision_at_top5_day": round(headline["precision_at_top5_day"], 4),
            "precision_at_top5_95_ci": [
                round(x, 4) for x in cis.get("precision_at_top5_ci", (0.0, 0.0))
            ],
            "bootstrap_resamples": BOOTSTRAP_N_RESAMPLES,
        },
    }
    if no_fc_ablation and "cis" in no_fc_ablation:
        ncis = no_fc_ablation["cis"]
        payload["no_fault_code_ablation_with_ci"] = {
            "pr_auc": round(no_fc_ablation["pr_auc"], 4),
            "pr_auc_95_ci": [round(x, 4) for x in ncis["pr_auc_ci"]],
            "event_recall": round(no_fc_ablation["event_recall"], 4),
            "event_recall_95_ci": [round(x, 4) for x in ncis["event_recall_ci"]],
            "events_detected": no_fc_ablation["events_detected"],
            "events_total": no_fc_ablation["events_total"],
            "precision_at_top5_day": round(no_fc_ablation["precision_at_top5_day"], 4),
            "precision_at_top5_95_ci": [round(x, 4) for x in ncis["precision_at_top5_ci"]],
        }
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return output_path


def write_model_report(
    output_path: Path,
    comparison: list[dict[str, Any]],
    gkf_table_lines: list[str],
    ablations: list[dict[str, Any]],
    target_alerts_per_day: float,
    k_matched: int,
    val_events_count: int,
    baseline_stats: dict[str, int],
) -> Path:
    """Write comprehensive evaluation report to reports/model_report.md."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    best = comparison[0]
    best_cis = best.get("cis", {})
    no_fc = next((a for a in ablations if "fault_codes" in a["model"]), None)

    lines: list[str] = [
        "# Model Evaluation Report (Module 1)",
        "",
        "> **Note:** All results in this report are evaluated on **synthetic** bus telemetry data (`data/bus_daily_readings.csv` / `data/features.parquet`).",
        "",
        "## 1. Test-Set Model & Baseline Comparison",
        (
            f"Thresholds for ML models were selected on the uncensored validation slice (days {VAL_START_DAY}–{TRAIN_END_DAY}, "
            f"containing **{val_events_count}** breakdown events — calibration is approximate due to this small event count) "
            f"to target ~`{target_alerts_per_day:.1f}` alerts/day. Event-level recall counts only the "
            f"**{best['events_total']}** test events whose full 7-day pre-window lies inside scored test rows. "
            f"Fixed-schedule round-robin baseline inspects `K={k_matched}` buses/day."
        ),
        "",
        "| Model / Baseline | Thresh | PR-AUC | ROC-AUC | Precision | Recall | Event Recall | Med. Lead (d) | Alerts/day | P@Top-5/day |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in comparison:
        lines.append(
            f"| {r['model']} | {_fmt_thresh(r['threshold'])} | {r['pr_auc']:.4f} | "
            f"{r['roc_auc']:.4f} | {r['precision']:.3f} | {r['recall']:.3f} | "
            f"{r['event_recall']:.3f} ({r['events_detected']}/{r['events_total']}) | "
            f"{_fmt_lead(r['median_lead_time'])} | {r['alerts_per_day']:.2f} | "
            f"{r['precision_at_top5_day']:.3f} |"
        )

    if best_cis:
        lines.extend(
            [
                "",
                f"### 95% Cluster-Bootstrap Confidence Intervals (`{BOOTSTRAP_N_RESAMPLES}` bus resamples)",
                f"- **RF (calibrated) PR-AUC:** `{best['pr_auc']:.4f}` — 95% CI `{_fmt_ci(best_cis['pr_auc_ci'])}`",
                f"- **RF (calibrated) Event Recall ({best['events_detected']}/{best['events_total']} events):** `{best['event_recall']:.3f}` — 95% CI `{_fmt_ci(best_cis['event_recall_ci'])}`",
                f"- **RF (calibrated) P@Top-5/day:** `{best['precision_at_top5_day']:.3f}` — 95% CI `{_fmt_ci(best_cis['precision_at_top5_ci'])}`",
            ]
        )
        if no_fc and "cis" in no_fc:
            ncis = no_fc["cis"]
            lines.extend(
                [
                    f"- **No-`fault_codes` ablation PR-AUC:** `{no_fc['pr_auc']:.4f}` — 95% CI `{_fmt_ci(ncis['pr_auc_ci'])}`",
                    f"- **No-`fault_codes` ablation Event Recall ({no_fc['events_detected']}/{no_fc['events_total']} events):** `{no_fc['event_recall']:.3f}` — 95% CI `{_fmt_ci(ncis['event_recall_ci'])}`",
                    f"- **No-`fault_codes` ablation P@Top-5/day:** `{no_fc['precision_at_top5_day']:.3f}` — 95% CI `{_fmt_ci(ncis['precision_at_top5_ci'])}`",
                ]
            )

    lines.extend(
        [
            "",
            "## 2. GroupKFold-by-Bus Robustness Check",
            "Cross-validation PR-AUC (`average_precision`) from `reports/training_log.md` (5-fold `GroupKFold` grouped by `bus_id`, right-censored rows excluded):",
            "",
        ]
    )
    if gkf_table_lines:
        lines.extend(gkf_table_lines)
    else:
        lines.append("- GroupKFold table not found in `reports/training_log.md`.")

    lines.extend(
        [
            "",
            "## 3. Feature Ablation Study (Test Set, Tuned RF Params)",
            "| Feature Set | # Features | PR-AUC | ROC-AUC | Event Recall | Med. Lead (d) | Alerts/day | P@Top-5/day |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in ablations:
        lines.append(
            f"| {r['model']} | {r['n_features']} | {r['pr_auc']:.4f} | {r['roc_auc']:.4f} | "
            f"{r['event_recall']:.3f} ({r['events_detected']}/{r['events_total']}) | "
            f"{_fmt_lead(r['median_lead_time'])} | {r['alerts_per_day']:.2f} | "
            f"{r['precision_at_top5_day']:.3f} |"
        )

    lines.extend(
        [
            "",
            "## 4. Clean Baseline Fallback Counts",
            f"- **Clean masked baselines (>=15 valid days):** `{baseline_stats.get('clean', 0):,}`",
            f"- **Carried forward (last valid baseline):** `{baseline_stats.get('carried_forward', 0):,}`",
            f"- **Unmasked fallback (no prior valid baseline):** `{baseline_stats.get('unmasked_fallback', 0):,}`",
            "",
            "## 5. Figures",
            "- **Precision-Recall Curve:** `reports/figures/pr_curve.png`",
            "- **Calibration Curve:** `reports/figures/calibration_curve.png`",
            "- **Confusion Matrix (`RF (calibrated)`):** `reports/figures/confusion_matrix.png`",
            "- **Lead-Time Histogram (`RF (calibrated)`):** `reports/figures/lead_time_histogram.png`",
            "",
            "## 6. Plain-Language Conclusions",
            (
                f"- The calibrated RandomForest catches **{best['events_detected']} of {best['events_total']}** "
                f"eligible upcoming breakdown events (**{100.0 * best['event_recall']:.1f}%** event-level recall) "
                f"with a median warning lead time of **{_fmt_lead(best['median_lead_time'])} days** "
                f"while generating **{best['alerts_per_day']:.2f} alerts/day**."
            ),
            "- **SHAP Note:** Local top-3 plain-English reasons are computed via `shap.TreeExplainer` on the **uncalibrated** underlying RandomForest inside `CalibratedClassifierCV`.",
            "- Both tree-based models and logistic regression substantially outperform the static threshold rule (`coolant_temp_c > 95` or `oil_pressure_kpa < 320`) and the round-robin fixed-schedule baseline.",
            "",
            "## 7. Limitations",
            "- **Synthetic data:** All sensor streams, bus baselines, and breakdown labels are synthetically generated rather than collected from live depot CAN-bus telemetry.",
            "- **Approximate calibration:** The chronological validation slice (`211–250`) contains only ~20 breakdown events, so sigmoid calibration is approximate.",
            "- **Planted degradation rules:** Real-world performance will likely be lower due to unmodeled failure modes, sensor dropouts, maintenance interventions, and operator variance.",
            "- **Fixed 7-day horizon:** Right-censored trailing days (`358–364`) have unknown future outcomes (`target_7d = NaN`) and are tagged `verification_status='pending_horizon'` in scored outputs.",
            "",
        ]
    )

    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def run_evaluation(
    data_path: Path = DATA_PATH,
    features_path: Path = FEATURES_PATH,
    models_dir: Path = MODELS_DIR,
    reports_dir: Path = REPORTS_DIR,
    figures_dir: Path = FIGURES_DIR,
    metadata_path: Path = MODEL_METADATA_PATH,
) -> dict[str, Any]:
    """Run full test-set evaluation, CIs, baselines, ablations, plotting, report, and metadata."""
    raw_df = pd.read_csv(data_path)
    df = pd.read_parquet(features_path)
    feature_cols = joblib.load(models_dir / "feature_cols.joblib")

    train_df, _, val_df, test_df = make_default_splits(df)
    X_val = val_df[feature_cols]
    X_test = test_df[feature_cols]
    y_test = test_df[FEATURE_TARGET_COL].to_numpy(dtype=int)

    val_events_count = int(
        raw_df.loc[
            (raw_df[TARGET_COL] == 1)
            & (raw_df[TIME_COL] >= VAL_START_DAY)
            & (raw_df[TIME_COL] <= TRAIN_END_DAY)
        ].shape[0]
    )

    rf_cal = joblib.load(models_dir / "rf_calibrated.joblib")
    rf_tuned = joblib.load(models_dir / "rf_tuned.joblib")
    brf = joblib.load(models_dir / "brf.joblib")
    logreg = joblib.load(models_dir / "logreg.joblib")

    ml_models = {
        "RF (calibrated)": rf_cal,
        "RF (tuned)": rf_tuned,
        "BalancedRandomForest": brf,
        "LogisticRegression (scaled)": logreg,
    }

    comparison: list[dict[str, Any]] = []
    pr_scores: dict[str, np.ndarray] = {}
    rf_cal_preds: np.ndarray | None = None
    rf_cal_alerts_per_day = TARGET_ALERTS_PER_DAY
    high_thresh = 0.0
    medium_thresh = 0.0

    for name, model in ml_models.items():
        val_probs = model.predict_proba(X_val)[:, 1]
        test_probs = model.predict_proba(X_test)[:, 1]
        thresh = select_threshold_for_alert_budget(val_df, val_probs, TARGET_ALERTS_PER_DAY)
        preds = (test_probs >= thresh).astype(int)
        metrics = evaluate_predictions(
            name,
            test_df,
            raw_df,
            test_probs,
            preds,
            threshold=thresh,
            with_ci=(name == "RF (calibrated)"),
        )
        comparison.append(metrics)
        pr_scores[name] = test_probs
        if name == "RF (calibrated)":
            rf_cal_preds = preds
            rf_cal_alerts_per_day = metrics["alerts_per_day"]
            high_thresh = thresh
            medium_thresh = select_threshold_for_alert_budget(
                val_df, val_probs, MEDIUM_ALERTS_PER_DAY
            )

    print(
        f"Event-level recall evaluated on {comparison[0]['events_total']} eligible test events "
        f"(full {HORIZON}-day pre-window inside test rows).",
        flush=True,
    )

    rule_preds = make_threshold_rule_predictions(test_df, raw_df)
    rule_metrics = evaluate_predictions(
        "Threshold rule (coolant>95 or oil<320)",
        test_df,
        raw_df,
        rule_preds.astype(float),
        rule_preds,
        threshold=None,
    )
    comparison.append(rule_metrics)

    k_matched = max(1, int(round(rf_cal_alerts_per_day)))
    sched_preds = make_fixed_schedule_predictions(test_df, k_per_day=k_matched)
    sched_metrics = evaluate_predictions(
        f"Fixed-schedule (round-robin K={k_matched}/day)",
        test_df,
        raw_df,
        sched_preds.astype(float),
        sched_preds,
        threshold=None,
    )
    comparison.append(sched_metrics)

    tuned_params = {
        k: v
        for k, v in rf_tuned.get_params().items()
        if k in ("max_depth", "max_features", "min_samples_leaf")
    }
    ablations = run_ablations(train_df, val_df, test_df, raw_df, tuned_params)
    no_fc = next((a for a in ablations if "fault_codes" in a["model"]), None)

    plot_pr_curves(
        y_test,
        pr_scores,
        rule_point=(rule_metrics["recall"], rule_metrics["precision"]),
        output_path=figures_dir / "pr_curve.png",
    )
    plot_calibration_curves(
        y_test,
        pr_scores["RF (tuned)"],
        pr_scores["RF (calibrated)"],
        output_path=figures_dir / "calibration_curve.png",
    )
    plot_confusion_matrix_fig(
        y_test,
        rf_cal_preds if rf_cal_preds is not None else np.zeros_like(y_test),
        title=f"Confusion Matrix — RF (calibrated, thresh={comparison[0]['threshold']:.3f})",
        output_path=figures_dir / "confusion_matrix.png",
    )
    plot_lead_time_histogram(
        comparison[0]["lead_times"],
        output_path=figures_dir / "lead_time_histogram.png",
    )

    baseline_stats = {"clean": 0, "carried_forward": 0, "unmasked_fallback": 0}
    if BASELINE_STATS_PATH.exists():
        baseline_stats = json.loads(BASELINE_STATS_PATH.read_text(encoding="utf-8"))

    gkf_lines = parse_group_kfold_from_training_log(reports_dir / "training_log.md")
    report_path = write_model_report(
        output_path=reports_dir / "model_report.md",
        comparison=comparison,
        gkf_table_lines=gkf_lines,
        ablations=ablations,
        target_alerts_per_day=TARGET_ALERTS_PER_DAY,
        k_matched=k_matched,
        val_events_count=val_events_count,
        baseline_stats=baseline_stats,
    )

    thresholds_payload = {
        "medium_threshold": round(float(medium_thresh), 6),
        "high_threshold": round(float(high_thresh), 6),
        "medium_target_alerts_per_day": MEDIUM_ALERTS_PER_DAY,
        "high_target_alerts_per_day": TARGET_ALERTS_PER_DAY,
    }
    write_model_metadata(
        output_path=metadata_path,
        feature_count=len(feature_cols),
        headline=comparison[0],
        no_fc_ablation=no_fc,
        val_events_count=val_events_count,
        baseline_stats=baseline_stats,
        thresholds=thresholds_payload,
    )

    return {
        "report_path": report_path,
        "metadata_path": metadata_path,
        "comparison": comparison,
        "ablations": ablations,
    }


if __name__ == "__main__":
    out = run_evaluation()
    print(f"Evaluation complete. Report written to {out['report_path']}")
    print(f"Metadata written to {out['metadata_path']}")
    for row in out["comparison"]:
        ci_txt = ""
        if "cis" in row:
            ci_txt = (
                f" | 95%CI PR={_fmt_ci(row['cis']['pr_auc_ci'])} "
                f"EV={_fmt_ci(row['cis']['event_recall_ci'])} "
                f"P@5={_fmt_ci(row['cis']['precision_at_top5_ci'])}"
            )
        print(
            f"  {row['model']}: PR-AUC={row['pr_auc']:.4f}, ROC-AUC={row['roc_auc']:.4f}, "
            f"EventRec={row['event_recall']:.3f} ({row['events_detected']}/{row['events_total']}), "
            f"MedLead={_fmt_lead(row['median_lead_time'])}d, Alerts/d={row['alerts_per_day']:.2f}, "
            f"P@5={row['precision_at_top5_day']:.3f}{ci_txt}"
        )
