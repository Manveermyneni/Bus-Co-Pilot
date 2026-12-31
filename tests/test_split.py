"""Unit tests for src/split.py."""

import numpy as np
import pandas as pd

from fleet_engine.config import ID_COL, PURGE_GAP, TIME_COL
from fleet_engine.split import (
    PurgedTimeSeriesSplit,
    chronological_split,
    get_group_kfold_splits,
    split_train_val_chronological,
    verify_split_integrity,
)


def _make_panel_df(n_buses: int = 10, n_days: int = 320) -> pd.DataFrame:
    """Create a simple bus-day panel DataFrame for split tests."""
    rows = [
        {ID_COL: f"BUS-{b:03d}", TIME_COL: d, "x": float(d)}
        for b in range(n_buses)
        for d in range(30, n_days)
    ]
    return pd.DataFrame(rows)


def test_chronological_split_purge_gap():
    """Verify train <= 250, 7-day purge gap, and test >= 258."""
    df = _make_panel_df()
    train_df, test_df = chronological_split(df, train_end_day=250, purge_gap=7)
    info = verify_split_integrity(train_df, test_df, purge_gap=7)

    assert info["train_max_day"] == 250
    assert info["test_min_day"] == 258
    assert info["actual_purge_gap_days"] == 7


def test_train_val_split_purge_gap():
    """Verify validation slice is the last ~40 days of train with a purge gap."""
    df = _make_panel_df()
    train_df, _ = chronological_split(df, train_end_day=250, purge_gap=7)
    train_fit_df, val_df = split_train_val_chronological(
        train_df, val_start_day=211, train_fit_end_day=203, purge_gap=7
    )

    assert train_fit_df[TIME_COL].max() == 203
    assert val_df[TIME_COL].min() == 211
    assert val_df[TIME_COL].max() == 250
    assert val_df[TIME_COL].min() - train_fit_df[TIME_COL].max() - 1 >= PURGE_GAP


def test_purged_timeseries_split_ordering_and_gap():
    """Verify every fold in PurgedTimeSeriesSplit is chronological with purge gap."""
    df = _make_panel_df(n_buses=5, n_days=251)
    splitter = PurgedTimeSeriesSplit(n_splits=4, purge_gap=7)
    days = df[TIME_COL].to_numpy()

    folds = list(splitter.split(df, groups=days))
    assert len(folds) == 4
    for train_idx, val_idx in folds:
        tr_max = days[train_idx].max()
        va_min = days[val_idx].min()
        assert va_min - tr_max - 1 >= 7
        assert len(np.intersect1d(train_idx, val_idx)) == 0


def test_group_kfold_disjoint_buses():
    """Verify GroupKFold keeps each bus strictly in train or val per fold."""
    df = _make_panel_df(n_buses=10, n_days=100)
    splits = get_group_kfold_splits(df, n_splits=5)
    assert len(splits) == 5
    for train_idx, val_idx in splits:
        tr_buses = set(df.iloc[train_idx][ID_COL].unique())
        va_buses = set(df.iloc[val_idx][ID_COL].unique())
        assert tr_buses.isdisjoint(va_buses)
