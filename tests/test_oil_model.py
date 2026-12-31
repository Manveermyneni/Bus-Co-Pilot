"""Tests for fleet_engine.oil_model and /api/buses/{id}/oil endpoints."""

from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import backend.db as db_mod
from backend.main import app
from fleet_engine.oil_model import OIL_FORECAST_PATH, OIL_REPORT_PATH


def test_oil_forecast_oem_cap_always_wins_and_report_exists():
    assert OIL_FORECAST_PATH.exists(), "Run `python -m fleet_engine.oil_model`"
    assert OIL_REPORT_PATH.exists(), "Run `python -m fleet_engine.oil_model`"

    fc = pd.read_parquet(OIL_FORECAST_PATH)
    assert len(fc) == 60
    assert (fc["remaining_km_p10"] <= fc["remaining_km_p50"] + 1e-6).all()
    assert (fc["remaining_km_p50"] <= fc["remaining_km_p90"] + 1e-6).all()
    assert (fc["remaining_km_p90"] <= fc["oem_remaining_km"] + 1e-6).all()
    assert (fc["recommended_change_day"] <= fc["oem_cap_day"]).all()
    assert (fc["latest_safe_day"] <= fc["oem_cap_day"]).all()
    assert fc["reason"].str.len().gt(5).all()

    report = OIL_REPORT_PATH.read_text(encoding="utf-8").lower()
    for term in ("synthetic", "mae", "coverage", "oem"):
        assert term in report, f"Missing '{term}' in oil_report.md"


def test_oil_endpoints_and_append_only_log(tmp_path, monkeypatch):
    tmp_db = tmp_path / "test_oil.db"
    monkeypatch.setattr(db_mod, "FEEDBACK_DB_PATH", tmp_db)
    monkeypatch.setattr(
        "backend.main.insert_oil_change",
        lambda bus_id, day, officer_code="MF-00", note="": db_mod.insert_oil_change(
            bus_id=bus_id, day=day, officer_code=officer_code, note=note, db_path=tmp_db
        ),
    )
    monkeypatch.setattr(
        "backend.main.list_oil_changes",
        lambda bus_id: db_mod.list_oil_changes(bus_id=bus_id, db_path=tmp_db),
    )

    client = TestClient(app)
    r_get = client.get("/api/buses/BUS-001/oil")
    assert r_get.status_code == 200
    data = r_get.json()
    assert data["recommended_change_day"] <= data["oem_cap_day"]
    assert data["latest_safe_day"] <= data["oem_cap_day"]

    r_post = client.post(
        "/api/buses/BUS-001/oil-change",
        json={"day": 364, "officer_code": "MF-12", "note": "Synthetic test oil change"},
    )
    assert r_post.status_code == 201
    assert r_post.json()["service_type"] == "engine_oil"

    r_after = client.get("/api/buses/BUS-001/oil")
    assert r_after.status_code == 200
    assert len(r_after.json()["logged_changes"]) == 1
    assert r_after.json()["last_changed_day"] == 364
    assert r_after.json()["last_changed_days_ago"] == 0

    # Verify append-only trigger blocks DELETE
    import sqlite3

    with sqlite3.connect(str(tmp_db)) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM oil_change_log")
