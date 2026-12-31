"""Rule-based tyre condition history tracker (NOT an input to engine RandomForest).

Rules (all thresholds in src/config.py):
- After a puncture or any reading < 300 kPa -> "Inspect before reuse" until inspection is logged.
- After repaired or retreaded -> "Previously punctured - watch" for 30 days (tighter 7% Watch).
- >= 2 damage events on the same tyre in 180 days -> "Repeated damage - consider replacement".
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from fleet_engine.config import (
    ID_COL,
    TIME_COL,
    TYRE_DATA_PATH,
    TYRE_EVENTS_PATH,
    TYRE_FLAT_THRESHOLD_KPA,
    TYRE_HISTORY_PATH,
    TYRE_POSITIONS,
    TYRE_REPAIRED_WATCH_DAYS,
    TYRE_REPEAT_DAMAGE_COUNT,
    TYRE_REPEAT_DAMAGE_WINDOW_DAYS,
    TYRE_WATCH_PCT_TIGHT,
)

RESOLVED_STATUSES = {"inspected_ok", "repaired", "replaced", "retreaded"}


def build_tyre_history(
    tyre_df: pd.DataFrame,
    events_df: pd.DataFrame,
    as_of_day: int | None = None,
) -> pd.DataFrame:
    """Build per-(bus_id, tyre_position) condition record and maintenance flag."""
    if as_of_day is None:
        as_of_day = int(tyre_df[TIME_COL].max())

    buses = sorted(tyre_df[ID_COL].unique().tolist())
    records: list[dict[str, object]] = []

    for bus_id in buses:
        b_read = tyre_df.loc[
            (tyre_df[ID_COL] == bus_id) & (tyre_df[TIME_COL] <= as_of_day)
        ]
        b_ev = (
            events_df.loc[
                (events_df[ID_COL] == bus_id) & (events_df[TIME_COL] <= as_of_day)
            ]
            if not events_df.empty
            else pd.DataFrame()
        )

        for pos in TYRE_POSITIONS:
            pos_ev = (
                b_ev.loc[b_ev["tyre_position"] == pos].sort_values(TIME_COL)
                if not b_ev.empty
                else pd.DataFrame()
            )
            low_days = b_read.loc[b_read[pos] < TYRE_FLAT_THRESHOLD_KPA, TIME_COL]
            last_low_day = int(low_days.max()) if not low_days.empty else None

            win_start = as_of_day - TYRE_REPEAT_DAMAGE_WINDOW_DAYS
            ev_count_180d = (
                int((pos_ev[TIME_COL] >= win_start).sum()) if not pos_ev.empty else 0
            )

            if pos_ev.empty and last_low_day is None:
                records.append(
                    {
                        ID_COL: bus_id,
                        "tyre_position": pos,
                        "last_event_day": None,
                        "cause": "none",
                        "inspection_status": "none",
                        "flag": "OK",
                        "message": "No damage events recorded",
                        "event_count_180d": 0,
                    }
                )
                continue

            if not pos_ev.empty:
                latest = pos_ev.iloc[-1]
                last_event_day = int(latest[TIME_COL])
                cause = str(latest["cause"])
                insp_status = str(latest["inspection_status"])
                res_day = (
                    int(latest["resolution_day"])
                    if pd.notna(latest["resolution_day"])
                    else None
                )
            else:
                last_event_day = int(last_low_day)  # type: ignore[arg-type]
                cause = "low_pressure"
                insp_status = "pending"
                res_day = None

            uninspected_low = (
                last_low_day is not None
                and (res_day is None or last_low_day > res_day)
                and insp_status not in RESOLVED_STATUSES
            )
            needs_inspect = insp_status == "pending" or uninspected_low

            if ev_count_180d >= TYRE_REPEAT_DAMAGE_COUNT:
                flag = "Repeated damage - consider replacement"
                msg = (
                    f"{ev_count_180d} damage events in the last "
                    f"{TYRE_REPEAT_DAMAGE_WINDOW_DAYS} days; consider tyre replacement"
                )
            elif needs_inspect:
                flag = "Inspect before reuse"
                msg = (
                    f"Uninspected {cause} / reading below {TYRE_FLAT_THRESHOLD_KPA:.0f} kPa "
                    f"on day {last_event_day}; inspect before reuse"
                )
            elif (
                insp_status in ("repaired", "retreaded")
                and res_day is not None
                and (as_of_day - res_day) <= TYRE_REPAIRED_WATCH_DAYS
            ):
                flag = "Previously punctured - watch"
                msg = (
                    f"Repaired on day {res_day}; tighter Watch threshold "
                    f"({TYRE_WATCH_PCT_TIGHT:.0f}%) active for {TYRE_REPAIRED_WATCH_DAYS} days"
                )
            else:
                flag = "OK"
                msg = f"Last event ({cause}) on day {last_event_day} resolved ({insp_status})"

            records.append(
                {
                    ID_COL: bus_id,
                    "tyre_position": pos,
                    "last_event_day": last_event_day,
                    "cause": cause,
                    "inspection_status": insp_status,
                    "flag": flag,
                    "message": msg,
                    "event_count_180d": ev_count_180d,
                }
            )

    return pd.DataFrame(records)


def run_tyre_history(
    tyre_data_path: Path = TYRE_DATA_PATH,
    events_path: Path = TYRE_EVENTS_PATH,
    output_path: Path = TYRE_HISTORY_PATH,
) -> dict[str, object]:
    """Generate and save outputs/tyre_history.parquet."""
    tyre_df = pd.read_csv(tyre_data_path)
    events_df = pd.read_csv(events_path) if events_path.exists() else pd.DataFrame()
    hist_df = build_tyre_history(tyre_df, events_df)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    hist_df.to_parquet(output_path, index=False)
    return {
        "output_path": output_path,
        "rows": len(hist_df),
        "flag_counts": hist_df["flag"].value_counts().to_dict(),
    }


if __name__ == "__main__":
    info = run_tyre_history()
    print(f"Saved {info['rows']} rows to {info['output_path']}")
    print(f"Flag counts: {info['flag_counts']}")
