"""Tests for Phase 2 incident reporting, PositionProvider, backup dispatch, and tyre sync."""

import hashlib
import sqlite3
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import db as app_db
from backend import main as app_main
from backend.main import app
from backend.positions import CsvPositionProvider, haversine_km
from fleet_engine.config import BUS_POSITIONS_PATH, DATA_PATH, FEATURES_PATH, ROSTER_PATH


def test_csv_position_provider_and_haversine():
    provider = CsvPositionProvider(BUS_POSITIONS_PATH)
    pos = provider.get_last_position("BUS-001")
    assert pos is not None
    assert pos.bus_id == "BUS-001"
    assert provider.get_last_position("BUS-999") is None
    assert haversine_km(17.385, 78.4867, 17.385, 78.4867) == 0.0
    assert haversine_km(17.385, 78.4867, 17.485, 78.4867) > 10.0


def test_incident_status_log_append_only(tmp_path: Path):
    test_db = tmp_path / "inc.db"
    inc = app_db.insert_incident(
        bus_id="BUS-002",
        incident_type="puncture",
        tyre_position="tyre_fl_kpa",
        cause_hint="external",
        reported_by_code="DRV-12",
        lat=17.40,
        lon=78.50,
        location_source="driver_gps",
        note="Nail puncture",
        model_version="1.1.0",
        risk_score_at_report=12.3,
        db_path=test_db,
    )
    assert len(inc["status_log"]) == 1

    with app_db.get_connection(test_db) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE incident_status_log SET note = 'bad' WHERE incident_id = ?",
                (inc["incident_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "DELETE FROM incident_status_log WHERE incident_id = ?",
                (inc["incident_id"],),
            )


def test_incidents_endpoints_backup_options_and_external_isolation(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "incidents_api.db"
    orig_insert = app_db.insert_incident
    orig_get = app_db.get_incident
    orig_list = app_db.list_incidents
    orig_update = app_db.update_incident_status
    orig_counts = app_db.count_incidents_by_cause

    monkeypatch.setattr(
        app_main, "insert_incident", lambda **kw: orig_insert(db_path=test_db, **kw)
    )
    monkeypatch.setattr(
        app_main, "get_incident", lambda inc_id: orig_get(inc_id, db_path=test_db)
    )
    monkeypatch.setattr(
        app_main, "list_incidents", lambda status=None: orig_list(status=status, db_path=test_db)
    )
    monkeypatch.setattr(
        app_main,
        "update_incident_status",
        lambda incident_id, **kw: orig_update(incident_id, db_path=test_db, **kw),
    )
    monkeypatch.setattr(
        app_main, "count_incidents_by_cause", lambda: orig_counts(db_path=test_db)
    )

    # Do NOT touch real tyre_events.csv or tyre_history.parquet during test
    synced_calls: list[tuple[str, str, str, str]] = []
    monkeypatch.setattr(
        app_main,
        "_record_puncture_resolution_to_tyre_history",
        lambda store, bus_id, tyre_position, inspection_status, cause_hint: synced_calls.append(
            (bus_id, tyre_position, inspection_status, cause_hint)
        ),
    )

    engine_csv_before = hashlib.sha256(DATA_PATH.read_bytes()).hexdigest()
    features_before = hashlib.sha256(FEATURES_PATH.read_bytes()).hexdigest()
    roster_df = pd.read_csv(ROSTER_PATH)
    spare_set = set(roster_df.loc[roster_df["status"] == "spare", "bus_id"].tolist())

    with TestClient(app) as client:
        # Omit lat/lon -> fallback to last_known_ping
        c_res = client.post(
            "/api/incidents",
            json={
                "bus_id": "BUS-005",
                "incident_type": "puncture",
                "tyre_position": "tyre_rlo_kpa",
                "cause_hint": "external",
                "reported_by_code": "DRV-09",
                "note": "Road debris nail",
            },
        )
        assert c_res.status_code == 201
        inc = c_res.json()
        assert inc["location_source"] == "last_known_ping"
        assert inc["status"] == "reported"
        inc_id = inc["incident_id"]

        # Internal incident for health count verification
        client.post(
            "/api/incidents",
            json={
                "bus_id": "BUS-006",
                "incident_type": "engine_failure",
                "cause_hint": "internal",
                "lat": 17.39,
                "lon": 78.49,
                "reported_by_code": "DRV-11",
            },
        )

        # /api/health reports external vs internal counts
        health = client.get("/api/health").json()
        assert health["incident_counts"]["external"] == 1
        assert health["incident_counts"]["internal"] == 1
        assert health["incident_counts"]["total"] == 2

        # Filter list
        rep_list = client.get("/api/incidents?status=reported").json()["items"]
        assert len(rep_list) == 2

        # Backup options: <= 3 spare buses, non-High risk, labelled approximate
        b_res = client.get(f"/api/incidents/{inc_id}/backup-options")
        assert b_res.status_code == 200
        opts = b_res.json()["options"]
        assert 1 <= len(opts) <= 3
        for opt in opts:
            assert opt["bus_id"] in spare_set
            assert opt["bus_id"] != "BUS-005"
            assert opt["risk_band"] != "High"
            assert opt["eta_label"] == "approximate"

        # Resolve puncture -> triggers tyre condition history sync
        u_res = client.post(
            f"/api/incidents/{inc_id}/status",
            json={
                "status": "resolved",
                "officer_code": "MF-02",
                "backup_bus_id": opts[0]["bus_id"],
                "inspection_status": "repaired",
                "note": "Patched and pressure checked",
            },
        )
        assert u_res.status_code == 200
        assert u_res.json()["status"] == "resolved"
        assert len(u_res.json()["status_log"]) == 2
        assert synced_calls == [("BUS-005", "tyre_rlo_kpa", "repaired", "external")]

        # 404 check
        assert client.get("/api/incidents/99999").status_code == 404

    # External-cause incidents NEVER modify engine training data or target_7d labels
    assert hashlib.sha256(DATA_PATH.read_bytes()).hexdigest() == engine_csv_before
    assert hashlib.sha256(FEATURES_PATH.read_bytes()).hexdigest() == features_before
