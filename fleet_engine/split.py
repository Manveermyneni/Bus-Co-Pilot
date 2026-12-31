"""Chronological, purged time-series, and GroupKFold splitting utilities."""

from __future__ import annotations

from typing import Iterator

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from fleet_engine.config import (
    CENSORED_COL,
    CV_N_SPLITS,
    FEATURE_TARGET_COL,
    GROUP_KFOLD_SPLITS,
    ID_COL,
    PURGE_GAP,
    TEST_START_DAY,
    TIME_COL,
    TRAIN_END_DAY,
    TRAIN_FIT_END_DAY,
    VAL_START_DAY,
)


def exclude_censored(df: pd.DataFrame) -> pd.DataFrame:
    """Drop right-censored rows and rows with NaN target_7d."""
    mask = pd.Series(True, index=df.index)
    if CENSORED_COL in df.columns:
        mask = mask & (~df[CENSORED_COL].astype(bool))
    if FEATURE_TARGET_COL in df.columns:
        mask = mask & df[FEATURE_TARGET_COL].notna()
    return df.loc[mask].reset_index(drop=True)


def chronological_split(
    df: pd.DataFrame,
    train_end_day: int = TRAIN_END_DAY,
    purge_gap: int = PURGE_GAP,
    test_start_day: int | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split uncensored rows chronologically with a purge gap between train and test."""
    if test_start_day is None:
        test_start_day = train_end_day + purge_gap + 1
    if test_start_day <= train_end_day + purge_gap:
        raise ValueError(
            f"test_start_day ({test_start_day}) must be > train_end_day + purge_gap "
            f"({train_end_day + purge_gap})"
        )

    clean = exclude_censored(df)
    train_df = clean.loc[clean[TIME_COL] <= train_end_day].reset_index(drop=True)
    test_df = clean.loc[clean[TIME_COL] >= test_start_day].reset_index(drop=True)
    return train_df, test_df


def split_train_val_chronological(
    train_df: pd.DataFrame,
    val_start_day: int = VAL_START_DAY,
    train_fit_end_day: int = TRAIN_FIT_END_DAY,
    purge_gap: int = PURGE_GAP,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split training set into earlier fit slice and validation slice with purge gap."""
    if val_start_day <= train_fit_end_day + purge_gap:
        raise ValueError(
            f"val_start_day ({val_start_day}) must be > train_fit_end_day + purge_gap "
            f"({train_fit_end_day + purge_gap})"
        )

    clean = exclude_censored(train_df)
    train_fit_df = clean.loc[clean[TIME_COL] <= train_fit_end_day].reset_index(drop=True)
    val_df = clean.loc[clean[TIME_COL] >= val_start_day].reset_index(drop=True)
    return train_fit_df, val_df


class PurgedTimeSeriesSplit:
    """Expanding-window, day-level purged time-series CV splitter."""

    def __init__(self, n_splits: int = CV_N_SPLITS, purge_gap: int = PURGE_GAP) -> None:
        self.n_splits = n_splits
        self.purge_gap = purge_gap

    def get_n_splits(
        self,
        X: object = None,
        y: object = None,
        groups: object = None,
    ) -> int:
        """Return the number of CV splits."""
        return self.n_splits

    def split(
        self,
        X: object,
        y: object = None,
        groups: np.ndarray | pd.Series | None = None,
    ) -> Iterator[tuple[np.ndarray, np.ndarray]]:
        """Yield (train_idx, val_idx) arrays respecting day ordering and purge gap."""
        if groups is None:
            raise ValueError("PurgedTimeSeriesSplit requires `groups` containing day values.")

        days = np.asarray(groups)
        unique_days = np.sort(np.unique(days))
        n_days = len(unique_days)
        if n_days < self.n_splits + 2:
            raise ValueError(f"Not enough unique days ({n_days}) for {self.n_splits} splits.")

        val_size = max(1, (n_days - self.purge_gap) // (self.n_splits + 1))

        for fold in range(self.n_splits):
            val_start_pos = (fold + 1) * val_size + self.purge_gap
            val_end_pos = val_start_pos + val_size if fold < self.n_splits - 1 else n_days
            if val_start_pos >= n_days:
                break

            val_start_day = unique_days[val_start_pos]
            val_end_day = unique_days[val_end_pos - 1]
            train_end_day = val_start_day - self.purge_gap - 1

            train_idx = np.where(days <= train_end_day)[0]
            val_idx = np.where((days >= val_start_day) & (days <= val_end_day))[0]
            if len(train_idx) == 0 or len(val_idx) == 0:
                continue
            yield train_idx, val_idx


def get_group_kfold_splits(
    df: pd.DataFrame,
    n_splits: int = GROUP_KFOLD_SPLITS,
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Generate GroupKFold splits grouped by bus_id, excluding right-censored rows."""
    if CENSORED_COL in df.columns and df[CENSORED_COL].any():
        raise ValueError(
            "GroupKFold input contains right-censored rows. Call exclude_censored(df) first."
        )
    if FEATURE_TARGET_COL in df.columns and df[FEATURE_TARGET_COL].isna().any():
        raise ValueError(
            "GroupKFold input contains NaN target_7d rows. Call exclude_censored(df) first."
        )
    gkf = GroupKFold(n_splits=n_splits)
    groups = df[ID_COL].to_numpy()
    return list(gkf.split(df, groups=groups))


def verify_split_integrity(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    purge_gap: int = PURGE_GAP,
) -> dict[str, int]:
    """Return summary counts and assert strict chronological separation with purge gap."""
    train_max = int(train_df[TIME_COL].max())
    test_min = int(test_df[TIME_COL].min())
    gap = test_min - train_max - 1
    assert gap >= purge_gap, f"Expected purge gap >= {purge_gap}, got {gap}"
    return {
        "train_rows": int(len(train_df)),
        "train_min_day": int(train_df[TIME_COL].min()),
        "train_max_day": train_max,
        "test_rows": int(len(test_df)),
        "test_min_day": test_min,
        "test_max_day": int(test_df[TIME_COL].max()),
        "actual_purge_gap_days": gap,
    }


def make_default_splits(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return uncensored (train_df, train_fit_df, val_df, test_df) chronological splits."""
    train_df, test_df = chronological_split(
        df,
        train_end_day=TRAIN_END_DAY,
        purge_gap=PURGE_GAP,
        test_start_day=TEST_START_DAY,
    )
    train_fit_df, val_df = split_train_val_chronological(
        train_df,
        val_start_day=VAL_START_DAY,
        train_fit_end_day=TRAIN_FIT_END_DAY,
        purge_gap=PURGE_GAP,
    )
    return train_df, train_fit_df, val_df, test_df
