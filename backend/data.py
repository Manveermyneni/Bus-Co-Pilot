"""Startup data store loading parquet, CSV, report metrics, metadata, and governance."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from backend.positions import CsvPositionProvider, PositionProvider
from backend.schemas import (
    AblationRow,
    GroupKFoldRow,
    ImportanceItem,
    ModelComparisonRow,
)
from fleet_engine.config import (
    BASELINE_END_LAG,
    BASELINE_START_LAG,
    BUS_POSITIONS_PATH,
    DATA_PATH,
    EVENT_STUDY_SENSORS,
    FIGURES_DIR,
    MODELS_DIR,
    MODEL_METADATA_PATH,
    REPORTS_DIR,
    RISK_TABLE_PATH,
    ROSTER_PATH,
    TYRE_DATA_PATH,
    TYRE_EVENTS_PATH,
    TYRE_HISTORY_PATH,
    TYRE_STATUS_PATH,
)
from fleet_engine.score import THRESHOLDS_PATH, _extract_underlying_rf

GOVERNANCE_PATH: Path = Path(__file__).resolve().parent / "governance.json"


def _parse_float(raw: str) -> float | None:
    cleaned = raw.strip()
    if not cleaned or cleaned.upper() == "N/A":
        return None
    return float(cleaned)


def _parse_markdown_table(text: str, header_prefix: str) -> list[list[str]]:
    """Extract data rows from a markdown table whose header starts with header_prefix."""
    lines = text.splitlines()
    rows: list[list[str]] = []
    in_table = False
    header_seen = False
    for line in lines:
        if line.startswith(header_prefix):
            in_table = True
            header_seen = False
            continue
        if in_table:
            if not line.startswith("|"):
                break
            if not header_seen and re.match(r"^\|\s*:?---", line):
                header_seen = True
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            rows.append(cells)
    return rows


def parse_model_report(
    report_path: Path,
) -> tuple[list[ModelComparisonRow], list[AblationRow], list[GroupKFoldRow]]:
    """Parse comparison, ablation, and GroupKFold tables from reports/model_report.md."""
    if not report_path.exists():
        return [], [], []
    text = report_path.read_text(encoding="utf-8")

    comparison_rows: list[ModelComparisonRow] = []
    for cells in _parse_markdown_table(text, "| Model / Baseline |"):
        if len(cells) < 10:
            continue
        comparison_rows.append(
            ModelComparisonRow(
                model=cells[0],
                threshold=cells[1],
                pr_auc=float(cells[2]),
                roc_auc=float(cells[3]),
                precision=float(cells[4]),
                recall=float(cells[5]),
                event_recall=cells[6],
                median_lead_time_days=_parse_float(cells[7]),
                alerts_per_day=float(cells[8]),
                precision_at_top5=float(cells[9]),
            )
        )

    gkf_rows: list[GroupKFoldRow] = []
    for cells in _parse_markdown_table(text, "| Model | Purged TS CV Mean |"):
        if len(cells) < 5:
            continue
        gkf_rows.append(
            GroupKFoldRow(
                model=cells[0],
                purged_ts_mean=float(cells[1]),
                purged_ts_std=float(cells[2]),
                group_kfold_mean=float(cells[3]),
                group_kfold_std=float(cells[4]),
            )
        )

    ablation_rows: list[AblationRow] = []
    for cells in _parse_markdown_table(text, "| Feature Set |"):
        if len(cells) < 8:
            continue
        ablation_rows.append(
            AblationRow(
                feature_set=cells[0],
                n_features=int(cells[1]),
                pr_auc=float(cells[2]),
                roc_auc=float(cells[3]),
                event_recall=cells[4],
                median_lead_time_days=_parse_float(cells[5]),
                alerts_per_day=float(cells[6]),
                precision_at_top5=float(cells[7]),
            )
        )

    return comparison_rows, ablation_rows, gkf_rows


def compute_sensor_baselines_df(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Precompute causal t-45..t-15 rolling mean and std for the 6 main sensors per bus."""
    ordered = raw_df.sort_values(["bus_id", "day"]).reset_index(drop=True)
    window = BASELINE_START_LAG - BASELINE_END_LAG + 1
    out_parts: list[pd.DataFrame] = []

    for _, grp in ordered.groupby("bus_id", sort=False):
        part = grp[["bus_id", "day", *EVENT_STUDY_SENSORS]].copy()
        for col in EVENT_STUDY_SENSORS:
            s = grp[col].astype(float)
            shifted = s.shift(BASELINE_END_LAG)
            roll = shifted.rolling(window=window, min_periods=1)
            mean_s = roll.mean().bfill().fillna(s)
            std_s = roll.std(ddof=0).fillna(0.0)
            part[f"{col}__base_mean"] = mean_s
            part[f"{col}__base_lower"] = mean_s - 2.0 * std_s
            part[f"{col}__base_upper"] = mean_s + 2.0 * std_s
        out_parts.append(part)

    return pd.concat(out_parts, ignore_index=True)


@dataclass
class DataStore:
    """In-memory snapshot of all model outputs and reports loaded once at startup."""

    risk_df: pd.DataFrame
    raw_df: pd.DataFrame
    sensors_df: pd.DataFrame
    tyre_raw_df: pd.DataFrame
    tyre_status_df: pd.DataFrame
    tyre_history_df: pd.DataFrame
    tyre_events_df: pd.DataFrame
    available_days: list[int]
    bus_ids: list[str]
    comparison_table: list[ModelComparisonRow]
    ablation_results: list[AblationRow]
    group_kfold_results: list[GroupKFoldRow]
    importance_items: list[ImportanceItem]
    plot_paths: dict[str, str]
    metadata: dict[str, Any]
    governance: dict[str, Any]
    rf_calibrated: Any
    underlying_rf: Any
    feature_cols: list[str]
    high_threshold: float
    medium_threshold: float
    roster_df: pd.DataFrame
    position_provider: PositionProvider


def load_data_store(
    risk_path: Path = RISK_TABLE_PATH,
    raw_path: Path = DATA_PATH,
    reports_dir: Path = REPORTS_DIR,
    figures_dir: Path = FIGURES_DIR,
    metadata_path: Path = MODEL_METADATA_PATH,
    governance_path: Path = GOVERNANCE_PATH,
) -> DataStore:
    """Load parquet risk table, raw sensor CSV with baselines, report metrics, and metadata."""
    risk_df = pd.read_parquet(risk_path).sort_values(["bus_id", "day"]).reset_index(drop=True)
    if "verification_status" not in risk_df.columns:
        risk_df["verification_status"] = "verified"
    risk_df["prev_risk_score"] = risk_df.groupby("bus_id")["risk_score"].shift(1)
    risk_df["delta"] = np.where(
        risk_df["prev_risk_score"].notna(),
        np.round(risk_df["risk_score"] - risk_df["prev_risk_score"], 1),
        np.nan,
    )

    raw_df = pd.read_csv(raw_path)
    sensors_df = compute_sensor_baselines_df(raw_df)

    available_days = sorted(int(d) for d in risk_df["day"].unique().tolist())
    bus_ids = sorted(str(b) for b in risk_df["bus_id"].unique().tolist())

    comparison, ablations, gkf = parse_model_report(reports_dir / "model_report.md")

    imp_path = reports_dir / "permutation_importance.csv"
    importance_items: list[ImportanceItem] = []
    if imp_path.exists():
        imp_df = pd.read_csv(imp_path)
        for row in imp_df.itertuples(index=False):
            importance_items.append(
                ImportanceItem(
                    feature=str(row.feature),
                    importance_mean=float(row.importance_mean),
                    importance_std=float(row.importance_std),
                )
            )

    plot_paths: dict[str, str] = {}
    if figures_dir.exists():
        for png in sorted(figures_dir.glob("*.png")):
            plot_paths[png.stem] = f"/static/figures/{png.name}"

    metadata: dict[str, Any] = {}
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

    governance: dict[str, Any] = {}
    if governance_path.exists():
        governance = json.loads(governance_path.read_text(encoding="utf-8"))

    tyre_raw_df = pd.read_csv(TYRE_DATA_PATH) if TYRE_DATA_PATH.exists() else pd.DataFrame()
    tyre_status_df = (
        pd.read_parquet(TYRE_STATUS_PATH) if TYRE_STATUS_PATH.exists() else pd.DataFrame()
    )
    tyre_history_df = (
        pd.read_parquet(TYRE_HISTORY_PATH) if TYRE_HISTORY_PATH.exists() else pd.DataFrame()
    )
    tyre_events_df = pd.read_csv(TYRE_EVENTS_PATH) if TYRE_EVENTS_PATH.exists() else pd.DataFrame()

    rf_calibrated = None
    underlying_rf = None
    feature_cols: list[str] = []
    if (MODELS_DIR / "rf_calibrated.joblib").exists() and (MODELS_DIR / "feature_cols.joblib").exists():
        rf_calibrated = joblib.load(MODELS_DIR / "rf_calibrated.joblib")
        rf_fallback = (
            joblib.load(MODELS_DIR / "rf_tuned_fit.joblib")
            if (MODELS_DIR / "rf_tuned_fit.joblib").exists()
            else None
        )
        underlying_rf = _extract_underlying_rf(rf_calibrated, rf_fallback)
        feature_cols = list(joblib.load(MODELS_DIR / "feature_cols.joblib"))

    high_thresh = 0.5
    medium_thresh = 0.04
    if THRESHOLDS_PATH.exists():
        t_data = json.loads(THRESHOLDS_PATH.read_text(encoding="utf-8"))
        high_thresh = float(t_data.get("high_threshold", high_thresh))
        medium_thresh = float(t_data.get("medium_threshold", medium_thresh))

    roster_df = pd.read_csv(ROSTER_PATH) if ROSTER_PATH.exists() else pd.DataFrame()
    position_provider = CsvPositionProvider(BUS_POSITIONS_PATH)

    return DataStore(
        risk_df=risk_df,
        raw_df=raw_df,
        sensors_df=sensors_df,
        tyre_raw_df=tyre_raw_df,
        tyre_status_df=tyre_status_df,
        tyre_history_df=tyre_history_df,
        tyre_events_df=tyre_events_df,
        available_days=available_days,
        bus_ids=bus_ids,
        comparison_table=comparison,
        ablation_results=ablations,
        group_kfold_results=gkf,
        importance_items=importance_items,
        plot_paths=plot_paths,
        metadata=metadata,
        governance=governance,
        rf_calibrated=rf_calibrated,
        underlying_rf=underlying_rf,
        feature_cols=feature_cols,
        high_threshold=high_thresh,
        medium_threshold=medium_thresh,
        roster_df=roster_df,
        position_provider=position_provider,
    )
