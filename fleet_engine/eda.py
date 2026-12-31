"""Exploratory Data Analysis (EDA) for Bus Engine-Health Model (Module 1).

Generates data quality checks, breakdown event statistics, an event-study plot
for days -30..0 before breakdowns, between-bus vs within-bus variance
decomposition, AdBlue refill-jump analysis, and a markdown summary report.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fleet_engine.config import (
    ADBLUE_REFILL_JUMP_PCT,
    DATA_PATH,
    EVENT_STUDY_SENSORS,
    EVENT_STUDY_WINDOW_DAYS,
    FIGURES_DIR,
    ID_COL,
    REPORTS_DIR,
    SENSOR_COLS,
    TARGET_COL,
    TIME_COL,
)


def load_data(path: Path = DATA_PATH) -> pd.DataFrame:
    """Load daily bus readings CSV and sort chronologically per bus."""
    df = pd.read_csv(path)
    df = df.sort_values([ID_COL, TIME_COL]).reset_index(drop=True)
    return df


def compute_data_quality(df: pd.DataFrame) -> dict[str, Any]:
    """Compute shape, dtypes, nulls, duplicates, and monotonic engine_hours checks."""
    ordered = df.sort_values([ID_COL, TIME_COL])
    eh_diffs = ordered.groupby(ID_COL)["engine_hours"].diff().dropna()
    non_monotonic_rows = int((eh_diffs < 0).sum())
    buses_with_drop = int(
        ordered.loc[eh_diffs[eh_diffs < 0].index, ID_COL].nunique()
    ) if non_monotonic_rows > 0 else 0

    return {
        "shape": df.shape,
        "n_buses": int(df[ID_COL].nunique()),
        "day_min": int(df[TIME_COL].min()),
        "day_max": int(df[TIME_COL].max()),
        "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
        "null_counts": {col: int(cnt) for col, cnt in df.isna().sum().items()},
        "total_nulls": int(df.isna().sum().sum()),
        "duplicate_rows": int(df.duplicated().sum()),
        "duplicate_bus_day": int(df.duplicated(subset=[ID_COL, TIME_COL]).sum()),
        "engine_hours_monotonic": non_monotonic_rows == 0,
        "engine_hours_negative_diffs": non_monotonic_rows,
        "engine_hours_buses_with_drop": buses_with_drop,
        "engine_hours_min_diff": float(eh_diffs.min()) if len(eh_diffs) else 0.0,
        "engine_hours_max_diff": float(eh_diffs.max()) if len(eh_diffs) else 0.0,
    }


def analyze_breakdown_events(
    df: pd.DataFrame,
    fig_path: Path | None = None,
) -> dict[str, Any]:
    """Analyze breakdown event counts per bus and inter-event spacing."""
    events_per_bus = df.groupby(ID_COL)[TARGET_COL].sum()
    breakdown_rows = df[df[TARGET_COL] == 1].sort_values([ID_COL, TIME_COL])
    spacings = (
        breakdown_rows.groupby(ID_COL)[TIME_COL]
        .diff()
        .dropna()
        .astype(int)
    )

    if fig_path is not None:
        fig_path.parent.mkdir(parents=True, exist_ok=True)
        fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))

        counts_dist = events_per_bus.value_counts().sort_index()
        axes[0].bar(counts_dist.index.astype(str), counts_dist.values, color="#2b5c8f")
        axes[0].set_title("Breakdown Events per Bus")
        axes[0].set_xlabel("Number of Breakdowns")
        axes[0].set_ylabel("Number of Buses")
        axes[0].grid(axis="y", alpha=0.3)

        if len(spacings) > 0:
            axes[1].hist(spacings.values, bins=20, color="#c44e52", edgecolor="white")
        axes[1].set_title("Spacing Between Consecutive Breakdowns (Same Bus)")
        axes[1].set_xlabel("Days Between Events")
        axes[1].set_ylabel("Frequency")
        axes[1].grid(axis="y", alpha=0.3)

        fig.suptitle("Breakdown Event Distribution (Synthetic Data)", fontsize=12, y=1.02)
        fig.tight_layout()
        fig.savefig(fig_path, dpi=150, bbox_inches="tight")
        plt.close(fig)

    return {
        "total_events": int(df[TARGET_COL].sum()),
        "total_rows": int(len(df)),
        "breakdown_rate_pct": float(100.0 * df[TARGET_COL].mean()),
        "buses_with_zero_events": int((events_per_bus == 0).sum()),
        "events_per_bus_min": int(events_per_bus.min()),
        "events_per_bus_median": float(events_per_bus.median()),
        "events_per_bus_mean": float(events_per_bus.mean()),
        "events_per_bus_max": int(events_per_bus.max()),
        "n_intervals": int(len(spacings)),
        "spacing_min_days": int(spacings.min()) if len(spacings) else None,
        "spacing_median_days": float(spacings.median()) if len(spacings) else None,
        "spacing_mean_days": float(spacings.mean()) if len(spacings) else None,
        "spacing_max_days": int(spacings.max()) if len(spacings) else None,
    }


def compute_event_study(
    df: pd.DataFrame,
    window_days: int = EVENT_STUDY_WINDOW_DAYS,
    sensors: list[str] | None = None,
) -> tuple[pd.DataFrame, pd.Series]:
    """Compute average sensor values for days -window_days..0 before breakdowns."""
    sensors = sensors or EVENT_STUDY_SENSORS
    events = df.loc[df[TARGET_COL] == 1, [ID_COL, TIME_COL]]
    fleet_avg = df[sensors].mean()

    indexed = df.set_index([ID_COL, TIME_COL])
    frames: list[pd.DataFrame] = []
    for bus_id, event_day in events.itertuples(index=False):
        bus_df = indexed.loc[bus_id]
        window = bus_df.loc[
            (bus_df.index >= event_day - window_days) & (bus_df.index <= event_day),
            sensors,
        ].copy()
        window["rel_day"] = window.index - event_day
        frames.append(window)

    if not frames:
        empty = pd.DataFrame(columns=sensors, index=pd.Index([], name="rel_day"))
        return empty, fleet_avg

    combined = pd.concat(frames, ignore_index=True)
    event_curve = combined.groupby("rel_day")[sensors].mean().sort_index()
    return event_curve, fleet_avg


def plot_event_study(
    df: pd.DataFrame,
    fig_path: Path,
    window_days: int = EVENT_STUDY_WINDOW_DAYS,
    sensors: list[str] | None = None,
) -> tuple[pd.DataFrame, pd.Series]:
    """Plot event-study trajectories (-30..0 days) vs fleet average."""
    sensors = sensors or EVENT_STUDY_SENSORS
    event_curve, fleet_avg = compute_event_study(df, window_days=window_days, sensors=sensors)

    fig_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 3, figsize=(14, 8), sharex=True)
    axes_flat = axes.ravel()

    for ax, sensor in zip(axes_flat, sensors):
        ax.plot(
            event_curve.index,
            event_curve[sensor],
            color="#1f77b4",
            linewidth=2.0,
            label="Pre-breakdown mean",
        )
        ax.axhline(
            fleet_avg[sensor],
            color="#d62728",
            linestyle="--",
            linewidth=1.4,
            label=f"Fleet avg ({fleet_avg[sensor]:.2f})",
        )
        ax.axvline(0, color="black", linestyle=":", linewidth=1.0, alpha=0.7)
        ax.set_title(sensor)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8, loc="best")

    for ax in axes[1, :]:
        ax.set_xlabel("Days Relative to Breakdown (0 = Breakdown Day)")

    fig.suptitle(
        f"Event Study: Sensor Averages Days -{window_days}..0 Before Breakdown (Synthetic Data)",
        fontsize=13,
        y=1.01,
    )
    fig.tight_layout()
    fig.savefig(fig_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return event_curve, fleet_avg


def compute_variance_decomposition(
    df: pd.DataFrame,
    sensors: list[str] | None = None,
) -> pd.DataFrame:
    """Compute between-bus and within-bus variance for each sensor."""
    sensors = sensors or SENSOR_COLS
    rows: list[dict[str, Any]] = []
    grouped = df.groupby(ID_COL)

    for col in sensors:
        bus_means = grouped[col].mean()
        between_var = float(bus_means.var(ddof=1))
        within_var = float(grouped[col].var(ddof=1).mean())
        total_var = float(df[col].var(ddof=1))
        denom = between_var + within_var
        between_pct = 100.0 * between_var / denom if denom > 0 else 0.0
        within_pct = 100.0 * within_var / denom if denom > 0 else 0.0
        rows.append(
            {
                "sensor": col,
                "between_bus_var": between_var,
                "within_bus_var": within_var,
                "total_var": total_var,
                "between_pct": between_pct,
                "within_pct": within_pct,
            }
        )

    return pd.DataFrame(rows)


def plot_variance_decomposition(
    df: pd.DataFrame,
    fig_path: Path,
    sensors: list[str] | None = None,
) -> pd.DataFrame:
    """Plot between-bus vs within-bus variance share for each sensor."""
    var_df = compute_variance_decomposition(df, sensors=sensors).sort_values(
        "between_pct", ascending=True
    )

    fig_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(10, 5.5))

    y = np.arange(len(var_df))
    ax.barh(y, var_df["between_pct"], color="#2b5c8f", label="Between-bus variance (%)")
    ax.barh(
        y,
        var_df["within_pct"],
        left=var_df["between_pct"],
        color="#e08b4f",
        label="Within-bus variance (%)",
    )

    for idx, row in enumerate(var_df.itertuples(index=False)):
        ax.text(
            2,
            idx,
            f"{row.between_pct:.1f}%",
            va="center",
            ha="left",
            color="white" if row.between_pct > 12 else "black",
            fontsize=8,
            fontweight="bold",
        )
        ax.text(
            98,
            idx,
            f"{row.within_pct:.1f}%",
            va="center",
            ha="right",
            color="white" if row.within_pct > 12 else "black",
            fontsize=8,
            fontweight="bold",
        )

    ax.set_yticks(y)
    ax.set_yticklabels(var_df["sensor"])
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of Variance (%)")
    ax.set_title("Between-Bus vs Within-Bus Variance Share per Sensor (Synthetic Data)")
    ax.legend(loc="lower right")
    ax.grid(axis="x", alpha=0.3)

    fig.tight_layout()
    fig.savefig(fig_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return var_df


def analyze_adblue_behaviour(
    df: pd.DataFrame,
    fig_path: Path | None = None,
    refill_threshold: float = ADBLUE_REFILL_JUMP_PCT,
) -> dict[str, Any]:
    """Detect AdBlue refill jumps and summarize daily consumption behaviour."""
    ordered = df.sort_values([ID_COL, TIME_COL]).copy()
    ordered["adblue_diff"] = ordered.groupby(ID_COL)["adblue_level_pct"].diff()

    diffs = ordered["adblue_diff"].dropna()
    refill_mask = diffs >= refill_threshold
    refill_jumps = diffs[refill_mask]
    consumption_diffs = diffs[diffs < 0]

    refill_rows = ordered.loc[refill_jumps.index]
    refills_per_bus = refill_rows.groupby(ID_COL).size()

    if fig_path is not None:
        fig_path.parent.mkdir(parents=True, exist_ok=True)
        fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))

        axes[0].hist(diffs.values, bins=40, color="#3b7a57", edgecolor="white")
        axes[0].axvline(
            refill_threshold,
            color="#d62728",
            linestyle="--",
            linewidth=1.5,
            label=f"Refill threshold (+{refill_threshold:.0f}%)",
        )
        axes[0].set_title("Distribution of Daily AdBlue Level Changes")
        axes[0].set_xlabel("Daily Change in AdBlue Level (% pts)")
        axes[0].set_ylabel("Frequency")
        axes[0].legend()
        axes[0].grid(alpha=0.3)

        sample_buses = ordered[ID_COL].drop_duplicates().iloc[:3].tolist()
        for bus_id in sample_buses:
            sub = ordered[(ordered[ID_COL] == bus_id) & (ordered[TIME_COL] < 90)]
            axes[1].plot(sub[TIME_COL], sub["adblue_level_pct"], label=bus_id, linewidth=1.4)
        axes[1].set_title("Sample AdBlue Trajectories (First 90 Days)")
        axes[1].set_xlabel("Day")
        axes[1].set_ylabel("AdBlue Level (%)")
        axes[1].legend()
        axes[1].grid(alpha=0.3)

        fig.suptitle("AdBlue Consumption & Refill Behaviour (Synthetic Data)", fontsize=12, y=1.02)
        fig.tight_layout()
        fig.savefig(fig_path, dpi=150, bbox_inches="tight")
        plt.close(fig)

    return {
        "min_level_pct": float(ordered["adblue_level_pct"].min()),
        "max_level_pct": float(ordered["adblue_level_pct"].max()),
        "mean_level_pct": float(ordered["adblue_level_pct"].mean()),
        "median_daily_drop_pct": float(-consumption_diffs.median()) if len(consumption_diffs) else 0.0,
        "mean_daily_drop_pct": float(-consumption_diffs.mean()) if len(consumption_diffs) else 0.0,
        "refill_threshold_pct": float(refill_threshold),
        "n_refill_jumps": int(len(refill_jumps)),
        "buses_with_refills": int(refills_per_bus.shape[0]),
        "mean_refill_jump_pct": float(refill_jumps.mean()) if len(refill_jumps) else 0.0,
        "min_refill_jump_pct": float(refill_jumps.min()) if len(refill_jumps) else 0.0,
        "max_refill_jump_pct": float(refill_jumps.max()) if len(refill_jumps) else 0.0,
    }


def write_eda_summary(
    quality: dict[str, Any],
    breakdowns: dict[str, Any],
    event_curve: pd.DataFrame,
    fleet_avg: pd.Series,
    var_df: pd.DataFrame,
    adblue: dict[str, Any],
    output_path: Path,
) -> Path:
    """Write EDA findings to reports/eda_summary.md."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    lines: list[str] = [
        "# Exploratory Data Analysis Summary (Module 1)",
        "",
        "> **Note:** All data analyzed in this report (`data/bus_daily_readings.csv`) is **synthetic**.",
        "",
        "## 1. Data Quality Summary",
        f"- **Shape:** {quality['shape'][0]:,} rows × {quality['shape'][1]} columns",
        f"- **Fleet & Horizon:** {quality['n_buses']} buses, days {quality['day_min']} to {quality['day_max']}",
        f"- **Missing Values (Nulls):** {quality['total_nulls']} total nulls across all columns",
        f"- **Duplicate Rows:** {quality['duplicate_rows']} exact duplicate rows; {quality['duplicate_bus_day']} duplicate `(bus_id, day)` pairs",
        (
            f"- **Monotonic `engine_hours`:** {'PASS' if quality['engine_hours_monotonic'] else 'FAIL'} "
            f"({quality['engine_hours_negative_diffs']} negative daily diffs across "
            f"{quality['engine_hours_buses_with_drop']} buses; daily diff range: "
            f"[{quality['engine_hours_min_diff']:.2f}, {quality['engine_hours_max_diff']:.2f}] hrs)"
        ),
        "",
        "### Column Data Types",
        "| Column | Dtype | Nulls |",
        "| :--- | :--- | ---: |",
    ]
    for col, dtype in quality["dtypes"].items():
        lines.append(f"| `{col}` | `{dtype}` | {quality['null_counts'][col]} |")

    lines.extend(
        [
            "",
            "## 2. Breakdown Events & Inter-Event Spacing",
            f"- **Total Breakdowns:** {breakdowns['total_events']} events across {breakdowns['total_rows']:,} bus-days ({breakdowns['breakdown_rate_pct']:.3f}%)",
            (
                f"- **Events per Bus:** min={breakdowns['events_per_bus_min']}, "
                f"median={breakdowns['events_per_bus_median']:.1f}, "
                f"mean={breakdowns['events_per_bus_mean']:.2f}, "
                f"max={breakdowns['events_per_bus_max']} "
                f"({breakdowns['buses_with_zero_events']} buses with 0 events)"
            ),
            (
                f"- **Spacing Between Consecutive Events (n={breakdowns['n_intervals']} intervals):** "
                f"min={breakdowns['spacing_min_days']} days, "
                f"median={breakdowns['spacing_median_days']:.1f} days, "
                f"mean={breakdowns['spacing_mean_days']:.1f} days, "
                f"max={breakdowns['spacing_max_days']} days"
                if breakdowns["n_intervals"] > 0
                else "- **Spacing Between Consecutive Events:** No bus had multiple breakdowns."
            ),
            "- **Figure:** `reports/figures/breakdown_events_distribution.png`",
            "",
            "## 3. Event Study (Days -30 to 0 Before Breakdown vs Fleet Average)",
            "| Sensor | Fleet Avg | Day -30 | Day -7 | Day -1 | Day 0 (Breakdown) |",
            "| :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )

    for sensor in EVENT_STUDY_SENSORS:
        d30 = event_curve.loc[-30, sensor] if -30 in event_curve.index else float("nan")
        d7 = event_curve.loc[-7, sensor] if -7 in event_curve.index else float("nan")
        d1 = event_curve.loc[-1, sensor] if -1 in event_curve.index else float("nan")
        d0 = event_curve.loc[0, sensor] if 0 in event_curve.index else float("nan")
        lines.append(
            f"| `{sensor}` | {fleet_avg[sensor]:.2f} | {d30:.2f} | {d7:.2f} | {d1:.2f} | {d0:.2f} |"
        )

    lines.extend(
        [
            "- **Figure:** `reports/figures/event_study.png`",
            "",
            "## 4. Between-Bus vs Within-Bus Variance",
            "| Sensor | Between-Bus Var | Within-Bus Var | Between Share | Within Share |",
            "| :--- | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in var_df.sort_values("between_pct", ascending=False).itertuples(index=False):
        lines.append(
            f"| `{row.sensor}` | {row.between_bus_var:.3f} | {row.within_bus_var:.3f} | "
            f"{row.between_pct:.1f}% | {row.within_pct:.1f}% |"
        )

    lines.extend(
        [
            "- **Figure:** `reports/figures/sensor_variance_decomposition.png`",
            "",
            "## 5. AdBlue Behaviour (Refill Jump Detection)",
            f"- **Level Range:** {adblue['min_level_pct']:.1f}% to {adblue['max_level_pct']:.1f}% (mean {adblue['mean_level_pct']:.1f}%)",
            f"- **Daily Consumption (negative diffs):** median drop {adblue['median_daily_drop_pct']:.2f}%/day (mean {adblue['mean_daily_drop_pct']:.2f}%/day)",
            (
                f"- **Refill Jumps (daily diff >= +{adblue['refill_threshold_pct']:.0f}%):** "
                f"{adblue['n_refill_jumps']} jumps detected across {adblue['buses_with_refills']} buses "
                f"(mean jump +{adblue['mean_refill_jump_pct']:.1f}%, range [+{adblue['min_refill_jump_pct']:.1f}%, +{adblue['max_refill_jump_pct']:.1f}%])"
            ),
            "- **Figure:** `reports/figures/adblue_behaviour.png`",
            "",
        ]
    )

    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def run_eda(
    data_path: Path = DATA_PATH,
    reports_dir: Path = REPORTS_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> dict[str, Any]:
    """Run the full EDA pipeline and write all artifacts."""
    df = load_data(data_path)
    quality = compute_data_quality(df)
    breakdowns = analyze_breakdown_events(
        df, fig_path=figures_dir / "breakdown_events_distribution.png"
    )
    event_curve, fleet_avg = plot_event_study(
        df, fig_path=figures_dir / "event_study.png"
    )
    var_df = plot_variance_decomposition(
        df, fig_path=figures_dir / "sensor_variance_decomposition.png"
    )
    adblue = analyze_adblue_behaviour(
        df, fig_path=figures_dir / "adblue_behaviour.png"
    )
    summary_path = write_eda_summary(
        quality=quality,
        breakdowns=breakdowns,
        event_curve=event_curve,
        fleet_avg=fleet_avg,
        var_df=var_df,
        adblue=adblue,
        output_path=reports_dir / "eda_summary.md",
    )
    return {
        "quality": quality,
        "breakdowns": breakdowns,
        "adblue": adblue,
        "summary_path": summary_path,
    }


if __name__ == "__main__":
    results = run_eda()
    print(f"EDA complete. Summary written to {results['summary_path']}")
