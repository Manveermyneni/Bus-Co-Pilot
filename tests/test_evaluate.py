"""Unit tests for src/evaluate.py."""

import numpy as np
import pandas as pd

from fleet_engine.config import FEATURE_TARGET_COL, ID_COL, TARGET_COL, TIME_COL
from fleet_engine.evaluate import (
    compute_event_level_metrics,
    compute_precision_at_top_k_per_day,
    make_fixed_schedule_predictions,
    select_threshold_for_alert_budget,
)


def test_select_threshold_for_alert_budget():
    """Verify threshold selection targets the requested alerts/day."""
    val_df = pd.DataFrame({TIME_COL: [0] * 10 + [1] * 10})
    scores = np.linspace(0.05, 1.0, 20)
    thresh = select_threshold_for_alert_budget(val_df, scores, target_alerts_per_day=3.0)
    alerts_per_day = (scores >= thresh).sum() / 2
    assert alerts_per_day == 3.0


def test_compute_event_level_metrics():
    """Verify event-level recall and median lead time calculation."""
    test_df = pd.DataFrame(
        {
            ID_COL: ["BUS-001"] * 10 + ["BUS-002"] * 10,
            TIME_COL: list(range(10)) + list(range(10)),
        }
    )
    preds = np.zeros(20, dtype=int)
    # Alert for BUS-001 on day 4 (event on day 8 -> lead time = 4 days)
    preds[4] = 1
    raw_df = pd.DataFrame(
        {
            ID_COL: ["BUS-001", "BUS-002"],
            TIME_COL: [8, 8],
            TARGET_COL: [1, 1],
        }
    )
    ev_rec, med_lead, lead_times, detected, total = compute_event_level_metrics(
        test_df, preds, raw_df, horizon=7
    )
    assert detected == 1
    assert total == 2
    assert ev_rec == 0.5
    assert med_lead == 4.0
    assert lead_times == [4]


def test_precision_at_top_k_per_day():
    """Verify precision@top-k averages daily top-k precision."""
    df = pd.DataFrame(
        {
            TIME_COL: [0, 0, 0, 1, 1, 1],
            FEATURE_TARGET_COL: [1, 1, 0, 1, 0, 0],
        }
    )
    scores = np.array([0.9, 0.8, 0.1, 0.9, 0.7, 0.2])
    p_at_2 = compute_precision_at_top_k_per_day(df, scores, k=2)
    # Day 0 top-2: [1, 1] -> 1.0; Day 1 top-2: [1, 0] -> 0.5; Mean = 0.75
    assert np.isclose(p_at_2, 0.75)


def test_fixed_schedule_round_robin():
    """Verify round-robin schedule inspects exactly K buses per day."""
    df = pd.DataFrame(
        {
            ID_COL: [f"BUS-{b:02d}" for _ in range(4) for b in range(6)],
            TIME_COL: [d for d in range(4) for _ in range(6)],
        }
    )
    preds = make_fixed_schedule_predictions(df, k_per_day=2)
    assert preds.sum() == 8
