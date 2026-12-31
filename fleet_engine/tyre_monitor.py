"""Rule-based tyre-pressure monitor and evaluator (independent of engine RF).

Computes causal per-bus, per-tyre baselines (median of clean past days excluding
the last 14 days and any reading below the flat threshold), classifies daily status,
flags rear dual-tyre mismatches (>35 kPa), saves outputs/tyre_status.parquet, and
writes reports/tyre_report.md.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from fleet_engine.config import (
    ID_COL,
    TIME_COL,
    TYRE_BASELINE_EXCLUDE_RECENT_DAYS,
    TYRE_CRITICAL_PCT,
    TYRE_DATA_PATH,
    TYRE_DUAL_MISMATCH_KPA,
    TYRE_EVENTS_PATH,
    TYRE_FLAT_THRESHOLD_KPA,
    TYRE_LEAK_SLOPE_KPA_PER_DAY,
    TYRE_LEAK_SLOPE_WINDOW_DAYS,
    TYRE_POSITIONS,
    TYRE_REPAIRED_WATCH_DAYS,
    TYRE_REPORT_PATH,
    TYRE_STATUS_PATH,
    TYRE_SUDDEN_LOSS_PCT,
    TYRE_WATCH_PCT,
    TYRE_WATCH_PCT_TIGHT,
)

POSITION_LABELS: dict[str, str] = {
    "tyre_fl_kpa": "Front left",
    "tyre_fr_kpa": "Front right",
    "tyre_rlo_kpa": "Rear left outer",
    "tyre_rli_kpa": "Rear left inner",
    "tyre_rri_kpa": "Rear right inner",
    "tyre_rro_kpa": "Rear right outer",
}


def compute_causal_tyre_baseline(
    days: np.ndarray,
    pressures: np.ndarray,
    exclude_recent_days: int = TYRE_BASELINE_EXCLUDE_RECENT_DAYS,
    flat_threshold: float = TYRE_FLAT_THRESHOLD_KPA,
) -> np.ndarray:
    """Compute causal median baseline for one tyre using clean days <= t - exclude_recent_days."""
    n = len(pressures)
    baselines = np.zeros(n, dtype=float)
    last_valid = float(pressures[0]) if n > 0 else 0.0

    for i in range(n):
        cutoff_day = days[i] - exclude_recent_days
        past_mask = (days <= cutoff_day) & (pressures >= flat_threshold)
        if np.any(past_mask):
            val = float(np.median(pressures[past_mask]))
            last_valid = val
            baselines[i] = val
        else:
            # Before sufficient clean history exists, use causal past median or current reading
            any_past = (days < days[i]) & (pressures >= flat_threshold)
            if np.any(any_past):
                baselines[i] = float(np.median(pressures[any_past]))
            else:
                baselines[i] = last_valid
    return baselines


def _repaired_watch_mask(
    days: np.ndarray,
    bus_id: str,
    tyre_pos: str,
    events_df: pd.DataFrame | None,
    watch_days: int = TYRE_REPAIRED_WATCH_DAYS,
) -> np.ndarray:
    """Return boolean array indicating days within watch_days after a repair/retread."""
    mask = np.zeros(len(days), dtype=bool)
    if events_df is None or events_df.empty:
        return mask
    sub = events_df.loc[
        (events_df[ID_COL] == bus_id)
        & (events_df["tyre_position"] == tyre_pos)
        & (events_df["inspection_status"].isin(["repaired", "retreaded"]))
        & (events_df["resolution_day"].notna())
    ]
    for res_day in sub["resolution_day"].astype(int).tolist():
        mask |= (days >= res_day) & (days <= res_day + watch_days)
    return mask


def _format_status_message(
    tyre_pos: str,
    status: str,
    pct_below: float,
    slope_3d: float,
    drop_1d_pct: float,
    dual_mismatch: bool,
    dual_diff: float,
) -> str:
    """Build a clear plain-English message for a tyre-day reading."""
    label = POSITION_LABELS.get(tyre_pos, tyre_pos)
    if status == "Sudden loss":
        msg = f"{label} tyre dropped {drop_1d_pct:.0f}% in one day (possible puncture)"
    elif status == "Leak suspected":
        msg = f"{label} tyre is falling {slope_3d:.1f} kPa/day over 3 days (leak suspected)"
    elif status == "Critical":
        msg = f"{label} tyre pressure is {pct_below:.0f}% below this bus's normal"
    elif status == "Watch":
        msg = f"{label} tyre pressure is {pct_below:.0f}% below this bus's normal"
    else:
        msg = f"{label} tyre pressure is within this bus's normal range"

    if dual_mismatch:
        msg += f"; dual-tyre mismatch ({dual_diff:.0f} kPa difference on same side)"
    return msg


def monitor_tyre_pressures(
    tyre_df: pd.DataFrame,
    events_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Evaluate daily tyre statuses and dual-tyre mismatches across all buses."""
    ordered = tyre_df.sort_values([ID_COL, TIME_COL]).reset_index(drop=True)
    records: list[dict[str, Any]] = []

    for bus_id, grp in ordered.groupby(ID_COL, sort=False):
        days = grp[TIME_COL].to_numpy(dtype=int)
        # Dual-tyre mismatch per day
        rlo = grp["tyre_rlo_kpa"].to_numpy(dtype=float)
        rli = grp["tyre_rli_kpa"].to_numpy(dtype=float)
        rri = grp["tyre_rri_kpa"].to_numpy(dtype=float)
        rro = grp["tyre_rro_kpa"].to_numpy(dtype=float)
        left_diff = np.abs(rlo - rli)
        right_diff = np.abs(rro - rri)

        for pos in TYRE_POSITIONS:
            p = grp[pos].to_numpy(dtype=float)
            base = compute_causal_tyre_baseline(days, p)
            tight_watch = _repaired_watch_mask(days, str(bus_id), pos, events_df)

            for i in range(len(days)):
                pressure = float(p[i])
                baseline = float(base[i])
                pct_below = (
                    100.0 * (baseline - pressure) / baseline if baseline > 0 else 0.0
                )
                drop_1d_pct = (
                    100.0 * (p[i - 1] - pressure) / p[i - 1]
                    if i >= 1 and p[i - 1] > 0
                    else 0.0
                )
                slope_3d = (
                    (p[i - TYRE_LEAK_SLOPE_WINDOW_DAYS] - pressure)
                    / float(TYRE_LEAK_SLOPE_WINDOW_DAYS)
                    if i >= TYRE_LEAK_SLOPE_WINDOW_DAYS
                    else 0.0
                )
                watch_thresh = TYRE_WATCH_PCT_TIGHT if tight_watch[i] else TYRE_WATCH_PCT

                if drop_1d_pct >= TYRE_SUDDEN_LOSS_PCT:
                    status = "Sudden loss"
                elif slope_3d >= TYRE_LEAK_SLOPE_KPA_PER_DAY:
                    status = "Leak suspected"
                elif pct_below >= TYRE_CRITICAL_PCT:
                    status = "Critical"
                elif pct_below >= watch_thresh:
                    status = "Watch"
                else:
                    status = "OK"

                if pos in ("tyre_rlo_kpa", "tyre_rli_kpa"):
                    dual_diff = float(left_diff[i])
                    dual_mismatch = dual_diff > TYRE_DUAL_MISMATCH_KPA
                elif pos in ("tyre_rri_kpa", "tyre_rro_kpa"):
                    dual_diff = float(right_diff[i])
                    dual_mismatch = dual_diff > TYRE_DUAL_MISMATCH_KPA
                else:
                    dual_diff = 0.0
                    dual_mismatch = False

                msg = _format_status_message(
                    pos, status, pct_below, slope_3d, drop_1d_pct, dual_mismatch, dual_diff
                )
                records.append(
                    {
                        ID_COL: str(bus_id),
                        TIME_COL: int(days[i]),
                        "tyre_position": pos,
                        "pressure_kpa": round(pressure, 1),
                        "baseline_kpa": round(baseline, 1),
                        "pct_below": round(pct_below, 2),
                        "status": status,
                        "dual_mismatch": bool(dual_mismatch),
                        "message": msg,
                    }
                )

    return pd.DataFrame(records)


def evaluate_and_write_report(
    status_df: pd.DataFrame,
    events_df: pd.DataFrame,
    output_path: Path = TYRE_REPORT_PATH,
) -> dict[str, Any]:
    """Evaluate warning lead times for slow leaks & detection delay for punctures."""
    alert_statuses = {"Watch", "Critical", "Leak suspected", "Sudden loss"}
    slow_warnings: list[int] = []
    puncture_delays: list[int] = []

    for ev in events_df.itertuples(index=False):
        bus_id = str(ev.bus_id)
        pos = str(ev.tyre_position)
        ev_day = int(ev.day)
        cause = str(ev.cause)

        sub = status_df.loc[
            (status_df[ID_COL] == bus_id)
            & (status_df["tyre_position"] == pos)
            & (status_df["status"].isin(alert_statuses))
        ]

        if cause == "slow_leak":
            leak_start = int(getattr(ev, "leak_start_day", max(0, ev_day - 20)))
            pre_alerts = sub.loc[(sub[TIME_COL] >= leak_start) & (sub[TIME_COL] < ev_day)]
            if not pre_alerts.empty:
                first_alert = int(pre_alerts[TIME_COL].min())
                slow_warnings.append(ev_day - first_alert)
            else:
                slow_warnings.append(0)
        elif cause == "external_puncture":
            post_alerts = sub.loc[sub[TIME_COL] >= ev_day]
            if not post_alerts.empty:
                first_alert = int(post_alerts[TIME_COL].min())
                puncture_delays.append(first_alert - ev_day)

    status_counts = status_df["status"].value_counts().to_dict()
    mismatch_count = int(status_df["dual_mismatch"].sum())

    lines: list[str] = [
        "# Tyre-Pressure Monitoring Report (Rule-Based)",
        "",
        "> **Note:** All tyre readings and events in this report are **synthetic** and completely independent of the engine RandomForest pipeline.",
        "",
        "## 1. Daily Status Summary",
        f"- **Total Bus-Tyre-Days Evaluated:** {len(status_df):,}",
        f"- **Dual-Tyre Mismatch Flags (> {TYRE_DUAL_MISMATCH_KPA:.0f} kPa):** {mismatch_count:,}",
        "",
        "| Status | Count |",
        "| :--- | ---: |",
    ]
    for k, v in sorted(status_counts.items()):
        lines.append(f"| {k} | {v:,} |")

    n_slow_warned = sum(1 for w in slow_warnings if w > 0)
    med_slow_warn = float(np.median(slow_warnings)) if slow_warnings else 0.0
    max_slow_warn = int(max(slow_warnings)) if slow_warnings else 0
    med_punc_delay = float(np.median(puncture_delays)) if puncture_delays else 0.0

    lines.extend(
        [
            "",
            "## 2. Slow-Leak Events (Predictable)",
            f"- **Events Evaluated:** {len(slow_warnings)}",
            f"- **Warned Before Flat (< {TYRE_FLAT_THRESHOLD_KPA:.0f} kPa):** {n_slow_warned}/{len(slow_warnings)}",
            f"- **Median Warning Lead Time:** {med_slow_warn:.1f} days (max {max_slow_warn} days)",
            "",
            "## 3. External Puncture Events (NOT Predictable by Design)",
            "External punctures (e.g. nails/road debris) cause sudden pressure drops with no prior trend, so they are **not predictable in advance** by design.",
            f"- **Events Evaluated:** {len(puncture_delays)}",
            f"- **Median Detection Delay:** {med_punc_delay:.1f} days (same-day alert = `0.0` days)",
            "",
        ]
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return {
        "slow_leaks_total": len(slow_warnings),
        "slow_leaks_warned": n_slow_warned,
        "median_slow_leak_warning_days": med_slow_warn,
        "punctures_total": len(puncture_delays),
        "median_puncture_detection_delay_days": med_punc_delay,
    }


def run_tyre_monitor(
    tyre_data_path: Path = TYRE_DATA_PATH,
    events_path: Path = TYRE_EVENTS_PATH,
    output_path: Path = TYRE_STATUS_PATH,
    report_path: Path = TYRE_REPORT_PATH,
) -> dict[str, Any]:
    """Run tyre monitoring pipeline, save tyre_status.parquet, and write tyre_report.md."""
    tyre_df = pd.read_csv(tyre_data_path)
    events_df = pd.read_csv(events_path) if events_path.exists() else pd.DataFrame()
    status_df = monitor_tyre_pressures(tyre_df, events_df=events_df)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    status_df.to_parquet(output_path, index=False)

    summary = evaluate_and_write_report(status_df, events_df, output_path=report_path)
    return {"status_path": output_path, "report_path": report_path, **summary}


if __name__ == "__main__":
    out = run_tyre_monitor()
    print(f"Saved tyre status table to {out['status_path']}")
    print(f"Saved tyre report to {out['report_path']}")
    print(
        f"Slow leaks warned: {out['slow_leaks_warned']}/{out['slow_leaks_total']} "
        f"(median {out['median_slow_leak_warning_days']:.1f}d warning) | "
        f"Punctures median detection delay: {out['median_puncture_detection_delay_days']:.1f}d"
    )
