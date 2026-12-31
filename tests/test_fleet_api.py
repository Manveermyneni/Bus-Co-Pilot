"""Comprehensive API, WAL pragmas, append-only DB, and endpoint tests."""

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import db as feedback_db
from backend.main import app
from backend.schemas import BANNER_TEXT


def test_health_with_metadata():
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["banner"] == BANNER_TEXT
        assert body["rows_loaded"] > 0
        assert body["model_version"] == "1.1.0"
        assert body["trained_at_utc"] != "unknown"


def test_governance_endpoint():
    with TestClient(app) as client:
        res = client.get("/api/governance")
        assert res.status_code == 200
        body = res.json()
        assert "MeitY" in body["framework"]
        assert "synthetic" in body["synthetic_data_disclosure"].lower()
        assert "zero driver or passenger personal data" in body["personal_data_statement"].lower()
        assert len(body["principles_mapping"]) >= 4
        assert len(body["known_limitations"]) >= 3


def test_get_days_and_fleet_export_csv():
    with TestClient(app) as client:
        days = client.get("/api/days").json()
        day = days["max_day"]

        export_res = client.get(f"/api/fleet/export?day={day}&band=High")
        assert export_res.status_code == 200
        assert "text/csv" in export_res.headers["content-type"]
        assert f"fleet_risk_day_{day}_high.csv" in export_res.headers["content-disposition"]
        lines = export_res.text.strip().splitlines()
        assert lines[0].startswith("rank,bus_id,day,risk_score,risk_band,delta,verification_status")


def test_fleet_summary_and_risk_endpoints():
    with TestClient(app) as client:
        day = client.get("/api/days").json()["max_day"]
        summary = client.get(f"/api/fleet/summary?day={day}")
        assert summary.status_code == 200
        counts = summary.json()["band_counts"]
        assert counts["High"] + counts["Medium"] + counts["Low"] == summary.json()["total_buses"]

        risk = client.get(f"/api/fleet/risk?day={day}&sort=risk_score&order=desc")
        assert risk.status_code == 200
        items = risk.json()["items"]
        assert len(items) > 0
        assert items[0]["verification_status"] in ("verified", "pending_horizon")
        assert client.get("/api/fleet/summary?day=9999").status_code == 404


def test_bus_detail_sensors_and_job_card():
    with TestClient(app) as client:
        day = client.get("/api/days").json()["max_day"]

        detail = client.get("/api/buses/BUS-001")
        assert detail.status_code == 200
        assert len(detail.json()["risk_history"]) > 0
        assert client.get("/api/buses/BUS-999").status_code == 404

        sensors = client.get("/api/buses/BUS-001/sensors?days=60")
        assert sensors.status_code == 200
        assert len(sensors.json()["series"]) == 6

        jc = client.get(f"/api/buses/BUS-001/job-card?day={day}")
        assert jc.status_code == 200
        body = jc.json()
        assert body["bus_id"] == "BUS-001"
        assert body["day"] == day
        assert len(body["top_reasons"]) == 3
        assert body["checklist_disclaimer"] == "illustrative, validate with depot staff"
        subsystems = {c["subsystem"] for c in body["checklist"]}
        assert subsystems == {
            "Coolant",
            "Oil Pressure",
            "Battery / Alternator",
            "Fuel System",
            "Air Intake",
        }


def test_model_performance_importance_and_static_figures():
    with TestClient(app) as client:
        perf = client.get("/api/model/performance")
        assert perf.status_code == 200
        assert perf.json()["pr_auc"] > 0

        imp = client.get("/api/model/importance")
        assert imp.status_code == 200
        assert len(imp.json()["items"]) > 0

        fig = client.get("/static/figures/pr_curve.png")
        assert fig.status_code == 200
        assert fig.headers["content-type"] == "image/png"


def test_sqlite_wal_pragmas_and_append_only_triggers(tmp_path: Path):
    test_db = tmp_path / "feedback_wal.db"
    feedback_db.init_db(test_db)

    with feedback_db.get_connection(test_db) as conn:
        journal = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        timeout = conn.execute("PRAGMA busy_timeout;").fetchone()[0]
        assert str(journal).lower() == "wal"
        assert int(timeout) == 5000

    rec = feedback_db.insert_feedback(
        bus_id="BUS-001",
        day=350,
        decision="schedule_docking",
        inspection_outcome="pending",
        schedule_tier="Weekly",
        officer_role="Mechanical Foreman",
        officer_code="MF-04",
        note="Scheduled inspection",
        model_version="1.1.0",
        risk_score_at_decision=72.5,
        db_path=test_db,
    )
    assert rec["id"] > 0

    with feedback_db.get_connection(test_db) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("UPDATE mechanic_feedback SET note = 'tampered' WHERE id = ?", (rec["id"],))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM mechanic_feedback WHERE id = ?", (rec["id"],))

    correction = feedback_db.insert_feedback(
        bus_id="BUS-001",
        day=350,
        decision="dismiss_false_alert",
        inspection_outcome="no_fault_found",
        officer_role="Depot Manager",
        officer_code="DM-01",
        note="Corrected after check",
        supersedes_id=rec["id"],
        model_version="1.1.0",
        risk_score_at_decision=72.5,
        db_path=test_db,
    )
    assert correction["supersedes_id"] == rec["id"]


def test_feedback_api_aliases_server_stamping_and_delete_blocked(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "feedback_api.db"
    orig_insert = feedback_db.insert_feedback
    orig_list = feedback_db.list_feedback

    monkeypatch.setattr(
        "backend.main.insert_feedback",
        lambda **kwargs: orig_insert(db_path=test_db, **kwargs),
    )
    monkeypatch.setattr(
        "backend.main.list_feedback",
        lambda bus_id=None: orig_list(bus_id=bus_id, db_path=test_db),
    )

    with TestClient(app) as client:
        # Legacy alias "confirmed" maps to "schedule_docking"
        res = client.post(
            "/api/feedback",
            json={
                "bus_id": "BUS-001",
                "day": 350,
                "decision": "confirmed",
                "officer_role": "Mechanical Foreman",
                "officer_code": "MF-07",
                "note": "Legacy alias test",
            },
        )
        assert res.status_code == 201
        created = res.json()
        assert created["decision"] == "schedule_docking"
        assert created["model_version"] == "1.1.0"
        assert created["risk_score_at_decision"] is not None

        # DELETE must be rejected (405 Method Not Allowed)
        del_res = client.delete(f"/api/feedback/{created['id']}")
        assert del_res.status_code == 405
        assert "append-only" in del_res.json()["detail"].lower()

        # GET returns stored record
        listed = client.get("/api/feedback?bus_id=BUS-001")
        assert listed.status_code == 200
        assert len(listed.json()["items"]) == 1


def test_bus_tyres_and_tyre_history_endpoints():
    with TestClient(app) as client:
        res = client.get("/api/buses/BUS-001/tyres?days=60")
        assert res.status_code == 200
        body = res.json()
        assert body["bus_id"] == "BUS-001"
        assert len(body["series"]) == 6
        assert len(body["series"][0]["points"]) == 60
        pt = body["series"][0]["points"][-1]
        assert "status" in pt and "baseline_kpa" in pt and "message" in pt

        hist = client.get("/api/buses/BUS-001/tyre-history")
        assert hist.status_code == 200
        hbody = hist.json()
        assert hbody["bus_id"] == "BUS-001"
        assert len(hbody["history"]) == 6

        assert client.get("/api/buses/BUS-999/tyres").status_code == 404
        assert client.get("/api/buses/BUS-999/tyre-history").status_code == 404


def test_fleet_risk_includes_tyre_alerts_and_inspect_before_reuse_priority():
    import pandas as pd

    from fleet_engine.config import TYRE_HISTORY_PATH

    hist_df = pd.read_parquet(TYRE_HISTORY_PATH)
    flagged_buses = set(
        hist_df.loc[hist_df["flag"] == "Inspect before reuse", "bus_id"].tolist()
    )
    assert len(flagged_buses) > 0

    with TestClient(app) as client:
        day = client.get("/api/days").json()["max_day"]
        res = client.get(f"/api/fleet/risk?day={day}&sort=risk_score&order=desc")
        assert res.status_code == 200
        items = res.json()["items"]
        assert all("tyre_alert_level" in i and "tyre_message" in i for i in items)

        # Every "Inspect before reuse" bus must be marked critical and appear in the priority block
        priority_items = [
            i for i in items if i["risk_band"] == "High" or i["tyre_alert_level"] == "critical"
        ]
        by_bus = {i["bus_id"]: i for i in items}
        for fb in flagged_buses:
            assert by_bus[fb]["tyre_alert_level"] == "critical"
            assert "inspect before reuse" in by_bus[fb]["tyre_message"].lower()
            assert fb in {p["bus_id"] for p in priority_items}


def test_whatif_endpoint_validation_and_before_after():
    import hashlib

    from fleet_engine.config import DATA_PATH, TYRE_DATA_PATH

    eng_hash_before = hashlib.sha256(DATA_PATH.read_bytes()).hexdigest()
    tyre_hash_before = hashlib.sha256(TYRE_DATA_PATH.read_bytes()).hexdigest()

    with TestClient(app) as client:
        # Invalid sensor name -> 400
        bad_name = client.post(
            "/api/whatif",
            json={"bus_id": "BUS-014", "day": 349, "overrides": {"nonexistent_sensor": 10.0}},
        )
        assert bad_name.status_code == 400

        # Out-of-range sensor value -> 400
        bad_range = client.post(
            "/api/whatif",
            json={"bus_id": "BUS-014", "day": 349, "overrides": {"coolant_temp_c": 999.0}},
        )
        assert bad_range.status_code == 400

        # Valid engine + tyre override
        ok = client.post(
            "/api/whatif",
            json={
                "bus_id": "BUS-014",
                "day": 349,
                "apply_to_last_n_days": 5,
                "overrides": {
                    "coolant_temp_c": 96.0,
                    "oil_pressure_kpa": 320.0,
                    "tyre_fl_kpa": 400.0,
                },
            },
        )
        assert ok.status_code == 200
        body = ok.json()
        assert len(body["before"]["top_reasons"]) == 3
        assert len(body["after"]["top_reasons"]) == 3
        assert len(body["after"]["tyre_statuses"]) == 6
        fl = next(t for t in body["after"]["tyre_statuses"] if t["tyre_position"] == "tyre_fl_kpa")
        assert fl["status"] != "OK"

    # Original files must remain byte-for-byte unchanged
    assert hashlib.sha256(DATA_PATH.read_bytes()).hexdigest() == eng_hash_before
    assert hashlib.sha256(TYRE_DATA_PATH.read_bytes()).hexdigest() == tyre_hash_before
