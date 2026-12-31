"""Unit tests for src/explain.py and src/score.py."""

import numpy as np
import pandas as pd
import shap

from fleet_engine.config import RISK_TABLE_PATH
from fleet_engine.explain import (
    compute_top_reasons_from_shap,
    extract_positive_shap_values,
    format_plain_english_reason,
)
from fleet_engine.score import assign_risk_band


def test_extract_positive_shap_values_old_and_new_shapes():
    """Handle legacy list, 3D ndarray (n, f, 2), and shap.Explanation objects."""
    neg = np.array([[-1.0, -0.2], [-0.5, -0.3]])
    pos = np.array([[1.0, 0.2], [0.5, 0.3]])
    stacked = np.stack([neg, pos], axis=2)

    old_out = extract_positive_shap_values([neg, pos])
    new_out = extract_positive_shap_values(stacked)
    two_d_out = extract_positive_shap_values(pos)
    exp_3d_out = extract_positive_shap_values(shap.Explanation(values=stacked))
    exp_2d_out = extract_positive_shap_values(shap.Explanation(values=pos))

    np.testing.assert_array_equal(old_out, pos)
    np.testing.assert_array_equal(new_out, pos)
    np.testing.assert_array_equal(two_d_out, pos)
    np.testing.assert_array_equal(exp_3d_out, pos)
    np.testing.assert_array_equal(exp_2d_out, pos)


def test_format_plain_english_reason_template():
    """Verify baseline-deviation features format into clear plain English."""
    msg = format_plain_english_reason("coolant_temp_c_base_diff", 4.1)
    assert msg == "Coolant temperature is 4.1 C above this bus's normal"

    msg_neg = format_plain_english_reason("oil_pressure_kpa_base_diff", -25.4)
    assert msg_neg == "Oil pressure is 25.4 kPa below this bus's normal"


def test_compute_top_reasons_returns_three_per_row():
    """Verify every row gets 3 non-empty plain-English reasons."""
    X = pd.DataFrame(
        {
            "coolant_temp_c_base_diff": [4.1, -0.5],
            "oil_pressure_kpa_base_diff": [-20.0, 1.0],
            "fault_codes_sum_7d": [5.0, 0.0],
            "engine_hours": [35000.0, 20000.0],
        }
    )
    pos_shap = np.array(
        [
            [0.4, 0.3, 0.2, 0.01],
            [0.01, -0.1, 0.05, 0.02],
        ]
    )
    reasons = compute_top_reasons_from_shap(X, pos_shap, top_n=3)
    assert list(reasons.columns) == ["top_reason_1", "top_reason_2", "top_reason_3"]
    assert len(reasons) == 2
    for col in reasons.columns:
        assert reasons[col].str.len().min() > 0


def test_assign_risk_band():
    """Verify Low/Medium/High mapping."""
    probs = np.array([0.05, 0.35, 0.75])
    assert assign_risk_band(probs, high_thresh=0.6, medium_thresh=0.3) == [
        "Low",
        "Medium",
        "High",
    ]


def test_bus_risk_table_every_row_has_three_reasons():
    """Verify outputs/bus_risk_table.parquet has 3 non-empty reasons for every row."""
    if not RISK_TABLE_PATH.exists():
        return
    risk_df = pd.read_parquet(RISK_TABLE_PATH)
    expected_cols = {
        "bus_id",
        "day",
        "risk_score",
        "risk_band",
        "top_reason_1",
        "top_reason_2",
        "top_reason_3",
    }
    assert expected_cols.issubset(set(risk_df.columns))
    assert len(risk_df) > 0
    assert (risk_df["risk_score"] >= 0.0).all() and (risk_df["risk_score"] <= 100.0).all()
    assert set(risk_df["risk_band"].unique()).issubset({"Low", "Medium", "High"})
    for col in ("top_reason_1", "top_reason_2", "top_reason_3"):
        assert risk_df[col].notna().all()
        assert (risk_df[col].astype(str).str.strip().str.len() > 0).all()
