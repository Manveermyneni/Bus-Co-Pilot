"""Unit tests for src/tyre_monitor.py and src/tyre_history.py."""

import numpy as np
import pandas as pd

from fleet_engine.config import TYRE_POSITIONS
from fleet_engine.tyre_history import build_tyre_history
from fleet_engine.tyre_monitor import compute_causal_tyre_baseline, monitor_tyre_pressures


def _make_flat_tyre_df(n_days: int = 40, base: float = 800.0) -> pd.DataFrame:
    rows = []
    for d in range(n_days):
        row = {"bus_id": "BUS-001", "day": d}
        for pos in TYRE_POSITIONS:
            row[pos] = base
        rows.append(row)
    return pd.DataFrame(rows)


def test_tyre_baseline_no_future_leakage():
    """Mutating future readings (> t) must not change baseline or status on day t."""
    df_orig = _make_flat_tyre_df(n_days=50, base=800.0)
    df_mod = df_orig.copy()
    df_mod.loc[df_mod["day"] > 25, "tyre_fl_kpa"] = 100.0

    b_orig = compute_causal_tyre_baseline(
        df_orig["day"].to_numpy(), df_orig["tyre_fl_kpa"].to_numpy()
    )
    b_mod = compute_causal_tyre_baseline(
        df_mod["day"].to_numpy(), df_mod["tyre_fl_kpa"].to_numpy()
    )
    np.testing.assert_array_equal(b_orig[:26], b_mod[:26])

    s_orig = monitor_tyre_pressures(df_orig)
    s_mod = monitor_tyre_pressures(df_mod)
    pd.testing.assert_frame_equal(
        s_orig.loc[s_orig["day"] <= 25].reset_index(drop=True),
        s_mod.loc[s_mod["day"] <= 25].reset_index(drop=True),
    )


def test_tyre_monitor_thresholds_and_dual_mismatch():
    """Verify OK, Watch, Critical, Leak suspected, Sudden loss, and dual-tyre mismatch."""
    df = _make_flat_tyre_df(n_days=30, base=800.0)
    # Hold steady Watch (>=10% below 800 => 710) for 4 days so 3d slope is 0
    df.loc[(df["day"] >= 17) & (df["day"] <= 20), "tyre_fl_kpa"] = 710.0
    # Hold steady Critical (>=20% below 800 => 630) for 4 days so 3d slope is 0
    df.loc[(df["day"] >= 17) & (df["day"] <= 20), "tyre_fr_kpa"] = 630.0
    # Leak suspected (falls >=15 kPa/day over 3 days: 800 -> 780 -> 760 -> 740 => 20 kPa/day)
    df.loc[df["day"] == 21, "tyre_rlo_kpa"] = 780.0
    df.loc[df["day"] == 22, "tyre_rlo_kpa"] = 760.0
    df.loc[df["day"] == 23, "tyre_rlo_kpa"] = 740.0
    # Dual mismatch on day 23 (rlo=740, rli=800 => diff=60 > 35)
    # Sudden loss (>=30% drop in 1 day: 800 -> 500 => 37.5% drop)
    df.loc[df["day"] == 25, "tyre_rro_kpa"] = 500.0

    status_df = monitor_tyre_pressures(df)

    def _get(day: int, pos: str):
        return status_df.loc[(status_df["day"] == day) & (status_df["tyre_position"] == pos)].iloc[0]

    assert _get(16, "tyre_fl_kpa")["status"] == "OK"
    assert _get(20, "tyre_fl_kpa")["status"] == "Watch"
    assert _get(20, "tyre_fr_kpa")["status"] == "Critical"
    assert _get(23, "tyre_rlo_kpa")["status"] == "Leak suspected"
    assert bool(_get(23, "tyre_rlo_kpa")["dual_mismatch"]) is True
    assert bool(_get(23, "tyre_rli_kpa")["dual_mismatch"]) is True
    assert _get(25, "tyre_rro_kpa")["status"] == "Sudden loss"


def test_repaired_tyre_uses_tighter_7pct_watch_threshold():
    """After repair, Watch fires at >=7% below baseline (e.g. 740 vs 800 = 7.5%)."""
    df = _make_flat_tyre_df(n_days=40, base=800.0)
    # Hold steady 740 (7.5% below 800) for 4 days so 3d slope is 0
    df.loc[(df["day"] >= 27) & (df["day"] <= 30), "tyre_fl_kpa"] = 740.0

    # Without repair event -> OK (<10%)
    no_ev = monitor_tyre_pressures(df, events_df=pd.DataFrame())
    assert (
        no_ev.loc[(no_ev["day"] == 30) & (no_ev["tyre_position"] == "tyre_fl_kpa"), "status"].iloc[0]
        == "OK"
    )

    # With repair resolved on day 20 (10 days prior <= 30) -> Watch (>=7%)
    events_df = pd.DataFrame(
        [
            {
                "bus_id": "BUS-001",
                "day": 18,
                "tyre_position": "tyre_fl_kpa",
                "cause": "external_puncture",
                "inspection_status": "repaired",
                "resolution_day": 20,
            }
        ]
    )
    with_ev = monitor_tyre_pressures(df, events_df=events_df)
    assert (
        with_ev.loc[
            (with_ev["day"] == 30) & (with_ev["tyre_position"] == "tyre_fl_kpa"), "status"
        ].iloc[0]
        == "Watch"
    )


def test_tyre_history_rules():
    """Verify all three tyre_history condition rules."""
    df = _make_flat_tyre_df(n_days=200, base=800.0)
    # Uninspected low reading on tyre_rri_kpa
    df.loc[df["day"] == 190, "tyre_rri_kpa"] = 250.0

    events_df = pd.DataFrame(
        [
            # Pending puncture -> Inspect before reuse
            {
                "bus_id": "BUS-001",
                "day": 185,
                "tyre_position": "tyre_fl_kpa",
                "cause": "external_puncture",
                "inspection_status": "pending",
                "resolution_day": np.nan,
            },
            # Repaired 10 days ago -> Previously punctured - watch
            {
                "bus_id": "BUS-001",
                "day": 186,
                "tyre_position": "tyre_fr_kpa",
                "cause": "external_puncture",
                "inspection_status": "repaired",
                "resolution_day": 189,
            },
            # Two damage events within 180 days -> Repeated damage - consider replacement
            {
                "bus_id": "BUS-001",
                "day": 100,
                "tyre_position": "tyre_rlo_kpa",
                "cause": "slow_leak",
                "inspection_status": "repaired",
                "resolution_day": 102,
            },
            {
                "bus_id": "BUS-001",
                "day": 170,
                "tyre_position": "tyre_rlo_kpa",
                "cause": "external_puncture",
                "inspection_status": "repaired",
                "resolution_day": 172,
            },
        ]
    )

    hist = build_tyre_history(df, events_df, as_of_day=199).set_index("tyre_position")
    assert hist.loc["tyre_fl_kpa", "flag"] == "Inspect before reuse"
    assert hist.loc["tyre_rri_kpa", "flag"] == "Inspect before reuse"
    assert hist.loc["tyre_fr_kpa", "flag"] == "Previously punctured - watch"
    assert hist.loc["tyre_rlo_kpa", "flag"] == "Repeated damage - consider replacement"
    assert hist.loc["tyre_rro_kpa", "flag"] == "OK"
