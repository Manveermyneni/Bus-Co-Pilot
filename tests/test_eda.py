"""Unit tests for src/eda.py."""

from pathlib import Path

import pandas as pd
import pytest

from fleet_engine.eda import (
    analyze_adblue_behaviour,
    analyze_breakdown_events,
    compute_data_quality,
    compute_event_study,
    compute_variance_decomposition,
    run_eda,
)


def _make_sample_df() -> pd.DataFrame:
    """Create a small synthetic DataFrame for testing EDA helpers."""
    rows = []
    for bus_idx, bus_id in enumerate(["BUS-001", "BUS-002"]):
        for day in range(40):
            adblue = 80.0 - (day % 10) * 6.0
            breakdown = 1 if (bus_idx == 0 and day in (15, 35)) else 0
            rows.append(
                {
                    "bus_id": bus_id,
                    "day": day,
                    "engine_hours": 1000.0 + day * 10.0 + bus_idx * 500.0,
                    "engine_rpm": 1400.0 + bus_idx * 50.0,
                    "coolant_temp_c": 88.0 + (5.0 if breakdown else 0.0),
                    "oil_pressure_kpa": 400.0 - (40.0 if breakdown else 0.0),
                    "fuel_rate_lph": 18.0,
                    "engine_load_pct": 50.0,
                    "battery_voltage": 27.5,
                    "intake_air_temp_c": 35.0,
                    "adblue_level_pct": adblue,
                    "fault_codes": 2 if breakdown else 0,
                    "breakdown": breakdown,
                }
            )
    return pd.DataFrame(rows)


def test_compute_data_quality_monotonic():
    """Verify data quality checks detect shape, nulls, duplicates, and monotonicity."""
    df = _make_sample_df()
    q = compute_data_quality(df)
    assert q["shape"] == (80, 13)
    assert q["n_buses"] == 2
    assert q["total_nulls"] == 0
    assert q["duplicate_rows"] == 0
    assert q["engine_hours_monotonic"] is True


def test_analyze_breakdown_events_spacing():
    """Verify breakdown counts and spacing calculation."""
    df = _make_sample_df()
    res = analyze_breakdown_events(df)
    assert res["total_events"] == 2
    assert res["buses_with_zero_events"] == 1
    assert res["n_intervals"] == 1
    assert res["spacing_min_days"] == 20


def test_compute_event_study_window():
    """Verify event study produces relative days -30..0."""
    df = _make_sample_df()
    curve, fleet_avg = compute_event_study(df, window_days=30)
    assert 0 in curve.index
    assert -15 in curve.index
    assert curve.loc[0, "coolant_temp_c"] > fleet_avg["coolant_temp_c"]


def test_compute_variance_decomposition():
    """Verify between-bus and within-bus variance shares sum to ~100%."""
    df = _make_sample_df()
    var_df = compute_variance_decomposition(df, sensors=["engine_rpm", "adblue_level_pct"])
    for row in var_df.itertuples(index=False):
        assert pytest.approx(row.between_pct + row.within_pct, rel=1e-5) == 100.0


def test_analyze_adblue_behaviour():
    """Verify AdBlue refill jump detection."""
    df = _make_sample_df()
    res = analyze_adblue_behaviour(df, refill_threshold=15.0)
    assert res["n_refill_jumps"] > 0
    assert res["buses_with_refills"] == 2


def test_run_eda_writes_outputs(tmp_path: Path):
    """Verify run_eda creates figures and eda_summary.md."""
    df = _make_sample_df()
    csv_path = tmp_path / "bus_daily_readings.csv"
    df.to_csv(csv_path, index=False)

    reports_dir = tmp_path / "reports"
    figures_dir = reports_dir / "figures"
    result = run_eda(data_path=csv_path, reports_dir=reports_dir, figures_dir=figures_dir)

    assert (reports_dir / "eda_summary.md").exists()
    assert (figures_dir / "breakdown_events_distribution.png").exists()
    assert (figures_dir / "event_study.png").exists()
    assert (figures_dir / "sensor_variance_decomposition.png").exists()
    assert (figures_dir / "adblue_behaviour.png").exists()
    assert "synthetic" in result["summary_path"].read_text(encoding="utf-8").lower()
