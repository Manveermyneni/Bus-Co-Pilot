"""Append-only SQLite persistence layer for mechanic feedback (WAL mode)."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from fleet_engine.config import FEEDBACK_DB_PATH

VALID_DECISIONS = (
    "schedule_docking",
    "monitor_next_schedule",
    "hold_off_road",
    "dismiss_false_alert",
)
LEGACY_DECISION_ALIASES: dict[str, str] = {
    "confirmed": "schedule_docking",
    "dismissed": "dismiss_false_alert",
}
VALID_OUTCOMES = ("pending", "fault_confirmed", "no_fault_found")
VALID_ROLES = (
    "Mechanical Foreman",
    "Asst. Mechanical Foreman",
    "Asst. Works Superintendent",
    "Depot Manager",
)

EXPECTED_COLUMNS = {
    "id",
    "bus_id",
    "day",
    "decision",
    "inspection_outcome",
    "schedule_tier",
    "officer_role",
    "officer_code",
    "note",
    "supersedes_id",
    "model_version",
    "risk_score_at_decision",
    "created_at_utc",
}


def normalize_decision(decision: str) -> str:
    """Map legacy decision aliases to canonical values and validate."""
    mapped = LEGACY_DECISION_ALIASES.get(decision, decision)
    if mapped not in VALID_DECISIONS:
        raise ValueError(
            f"Invalid decision '{decision}'. Must be one of {VALID_DECISIONS} "
            f"or legacy aliases {tuple(LEGACY_DECISION_ALIASES.keys())}."
        )
    return mapped


@contextmanager
def get_connection(db_path: Path = FEEDBACK_DB_PATH) -> Iterator[sqlite3.Connection]:
    """Open a short-lived SQLite connection with WAL mode and busy_timeout=5000."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        yield conn
    finally:
        conn.close()


def _create_schema(conn: sqlite3.Connection) -> None:
    """Create append-only mechanic_feedback, incidents, and incident_status_log tables."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS mechanic_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bus_id TEXT NOT NULL,
            day INTEGER NOT NULL,
            decision TEXT NOT NULL CHECK(decision IN (
                'schedule_docking',
                'monitor_next_schedule',
                'hold_off_road',
                'dismiss_false_alert'
            )),
            inspection_outcome TEXT NOT NULL DEFAULT 'pending' CHECK(inspection_outcome IN (
                'pending', 'fault_confirmed', 'no_fault_found'
            )),
            schedule_tier TEXT NOT NULL DEFAULT '',
            officer_role TEXT NOT NULL DEFAULT 'Mechanical Foreman' CHECK(officer_role IN (
                'Mechanical Foreman',
                'Asst. Mechanical Foreman',
                'Asst. Works Superintendent',
                'Depot Manager'
            )),
            officer_code TEXT NOT NULL DEFAULT 'MF-00',
            note TEXT NOT NULL DEFAULT '',
            supersedes_id INTEGER NULL REFERENCES mechanic_feedback(id),
            model_version TEXT NOT NULL DEFAULT 'unknown',
            risk_score_at_decision REAL NULL,
            created_at_utc TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_feedback_no_update
        BEFORE UPDATE ON mechanic_feedback
        BEGIN
            SELECT RAISE(ABORT, 'mechanic_feedback is append-only; insert a new row with supersedes_id');
        END;
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_feedback_no_delete
        BEFORE DELETE ON mechanic_feedback
        BEGIN
            SELECT RAISE(ABORT, 'mechanic_feedback is append-only; records cannot be deleted');
        END;
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS incidents (
            incident_id INTEGER PRIMARY KEY AUTOINCREMENT,
            bus_id TEXT NOT NULL,
            incident_type TEXT NOT NULL CHECK(incident_type IN (
                'puncture', 'engine_failure', 'accident', 'other'
            )),
            tyre_position TEXT NULL,
            cause_hint TEXT NOT NULL DEFAULT 'unknown' CHECK(cause_hint IN (
                'external', 'internal', 'unknown'
            )),
            reported_by_code TEXT NOT NULL DEFAULT 'DRV-00',
            lat REAL NOT NULL,
            lon REAL NOT NULL,
            location_source TEXT NOT NULL CHECK(location_source IN (
                'driver_gps', 'last_known_ping'
            )),
            note TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'reported' CHECK(status IN (
                'reported', 'acknowledged', 'backup_dispatched', 'resolved'
            )),
            backup_bus_id TEXT NULL,
            inspection_status TEXT NULL,
            created_at_utc TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL,
            model_version TEXT NOT NULL DEFAULT 'unknown',
            risk_score_at_report REAL NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS incident_status_log (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            incident_id INTEGER NOT NULL REFERENCES incidents(incident_id),
            status TEXT NOT NULL CHECK(status IN (
                'reported', 'acknowledged', 'backup_dispatched', 'resolved'
            )),
            backup_bus_id TEXT NULL,
            inspection_status TEXT NULL,
            officer_code TEXT NOT NULL DEFAULT 'CTRL-00',
            note TEXT NOT NULL DEFAULT '',
            created_at_utc TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_incident_log_no_update
        BEFORE UPDATE ON incident_status_log
        BEGIN
            SELECT RAISE(ABORT, 'incident_status_log is append-only');
        END;
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_incident_log_no_delete
        BEFORE DELETE ON incident_status_log
        BEGIN
            SELECT RAISE(ABORT, 'incident_status_log is append-only');
        END;
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS oil_change_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bus_id TEXT NOT NULL,
            day INTEGER NOT NULL,
            service_type TEXT NOT NULL DEFAULT 'engine_oil',
            officer_code TEXT NOT NULL DEFAULT 'MF-00',
            note TEXT NOT NULL DEFAULT '',
            created_at_utc TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_oil_change_no_update
        BEFORE UPDATE ON oil_change_log
        BEGIN
            SELECT RAISE(ABORT, 'oil_change_log is append-only');
        END;
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_oil_change_no_delete
        BEFORE DELETE ON oil_change_log
        BEGIN
            SELECT RAISE(ABORT, 'oil_change_log is append-only');
        END;
        """
    )
    conn.commit()


def init_db(db_path: Path = FEEDBACK_DB_PATH) -> None:
    """Initialize SQLite WAL database and append-only feedback table."""
    with get_connection(db_path) as conn:
        existing_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(mechanic_feedback)").fetchall()
        }
        if existing_cols and not EXPECTED_COLUMNS.issubset(existing_cols):
            # Preserve legacy table under a timestamped backup name before creating v2 table
            backup_name = f"mechanic_feedback_legacy_{int(datetime.now(timezone.utc).timestamp())}"
            conn.execute(f"ALTER TABLE mechanic_feedback RENAME TO {backup_name}")
            conn.commit()
        _create_schema(conn)


def _format_row(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    data = dict(row)
    data["created_at"] = data["created_at_utc"]
    return data


def insert_feedback(
    bus_id: str,
    day: int,
    decision: str,
    note: str = "",
    inspection_outcome: str = "pending",
    schedule_tier: str = "",
    officer_role: str = "Mechanical Foreman",
    officer_code: str = "MF-00",
    supersedes_id: int | None = None,
    model_version: str = "unknown",
    risk_score_at_decision: float | None = None,
    db_path: Path = FEEDBACK_DB_PATH,
) -> dict[str, Any]:
    """Append a new immutable feedback row and return the persisted record."""
    canonical_decision = normalize_decision(decision)
    if inspection_outcome not in VALID_OUTCOMES:
        raise ValueError(f"Invalid inspection_outcome '{inspection_outcome}'.")
    if officer_role not in VALID_ROLES:
        raise ValueError(f"Invalid officer_role '{officer_role}'.")

    init_db(db_path)
    created_at_utc = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        if supersedes_id is not None:
            exists = conn.execute(
                "SELECT 1 FROM mechanic_feedback WHERE id = ?", (int(supersedes_id),)
            ).fetchone()
            if not exists:
                raise ValueError(f"supersedes_id={supersedes_id} does not exist.")
        cursor = conn.execute(
            """
            INSERT INTO mechanic_feedback (
                bus_id, day, decision, inspection_outcome, schedule_tier,
                officer_role, officer_code, note, supersedes_id,
                model_version, risk_score_at_decision, created_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bus_id,
                int(day),
                canonical_decision,
                inspection_outcome,
                schedule_tier.strip(),
                officer_role,
                officer_code.strip() or "MF-00",
                note.strip(),
                int(supersedes_id) if supersedes_id is not None else None,
                model_version,
                float(risk_score_at_decision) if risk_score_at_decision is not None else None,
                created_at_utc,
            ),
        )
        conn.commit()
        row_id = int(cursor.lastrowid)

    return _format_row(
        {
            "id": row_id,
            "bus_id": bus_id,
            "day": int(day),
            "decision": canonical_decision,
            "inspection_outcome": inspection_outcome,
            "schedule_tier": schedule_tier.strip(),
            "officer_role": officer_role,
            "officer_code": officer_code.strip() or "MF-00",
            "note": note.strip(),
            "supersedes_id": int(supersedes_id) if supersedes_id is not None else None,
            "model_version": model_version,
            "risk_score_at_decision": (
                float(risk_score_at_decision) if risk_score_at_decision is not None else None
            ),
            "created_at_utc": created_at_utc,
        }
    )


def list_feedback(
    bus_id: str | None = None,
    limit: int = 200,
    db_path: Path = FEEDBACK_DB_PATH,
) -> list[dict[str, Any]]:
    """Query immutable feedback records newest-first, optionally filtered by bus_id."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        if bus_id:
            rows = conn.execute(
                """
                SELECT id, bus_id, day, decision, inspection_outcome, schedule_tier,
                       officer_role, officer_code, note, supersedes_id,
                       model_version, risk_score_at_decision, created_at_utc
                FROM mechanic_feedback
                WHERE bus_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (bus_id, int(limit)),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, bus_id, day, decision, inspection_outcome, schedule_tier,
                       officer_role, officer_code, note, supersedes_id,
                       model_version, risk_score_at_decision, created_at_utc
                FROM mechanic_feedback
                ORDER BY id DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
    return [_format_row(r) for r in rows]


def insert_incident(
    bus_id: str,
    incident_type: str,
    cause_hint: str,
    reported_by_code: str,
    lat: float,
    lon: float,
    location_source: str,
    note: str = "",
    tyre_position: str | None = None,
    model_version: str = "unknown",
    risk_score_at_report: float | None = None,
    db_path: Path = FEEDBACK_DB_PATH,
) -> dict[str, Any]:
    """Create a new incident and append the initial 'reported' status log entry."""
    init_db(db_path)
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO incidents (
                bus_id, incident_type, tyre_position, cause_hint, reported_by_code,
                lat, lon, location_source, note, status, backup_bus_id,
                inspection_status, created_at_utc, updated_at_utc,
                model_version, risk_score_at_report
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'reported', NULL, NULL, ?, ?, ?, ?)
            """,
            (
                bus_id,
                incident_type,
                tyre_position,
                cause_hint,
                reported_by_code.strip() or "DRV-00",
                float(lat),
                float(lon),
                location_source,
                note.strip(),
                now,
                now,
                model_version,
                float(risk_score_at_report) if risk_score_at_report is not None else None,
            ),
        )
        inc_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO incident_status_log (
                incident_id, status, backup_bus_id, inspection_status,
                officer_code, note, created_at_utc
            )
            VALUES (?, 'reported', NULL, NULL, ?, ?, ?)
            """,
            (inc_id, reported_by_code.strip() or "DRV-00", note.strip(), now),
        )
        conn.commit()
    return get_incident(inc_id, db_path=db_path)  # type: ignore[return-value]


def get_incident(
    incident_id: int,
    db_path: Path = FEEDBACK_DB_PATH,
) -> dict[str, Any] | None:
    """Fetch a single incident and its append-only status log."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM incidents WHERE incident_id = ?", (int(incident_id),)
        ).fetchone()
        if not row:
            return None
        logs = conn.execute(
            """
            SELECT * FROM incident_status_log
            WHERE incident_id = ?
            ORDER BY log_id ASC
            """,
            (int(incident_id),),
        ).fetchall()
    result = dict(row)
    result["status_log"] = [dict(l) for l in logs]
    return result


def list_incidents(
    status: str | None = None,
    limit: int = 200,
    db_path: Path = FEEDBACK_DB_PATH,
) -> list[dict[str, Any]]:
    """List incidents newest-first, optionally filtered by status."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        if status and status.strip().lower() != "all":
            rows = conn.execute(
                """
                SELECT * FROM incidents
                WHERE status = ?
                ORDER BY incident_id DESC
                LIMIT ?
                """,
                (status.strip().lower(), int(limit)),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM incidents ORDER BY incident_id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
    return [dict(r) for r in rows]


def update_incident_status(
    incident_id: int,
    status: str,
    officer_code: str = "CTRL-00",
    backup_bus_id: str | None = None,
    inspection_status: str | None = None,
    note: str = "",
    db_path: Path = FEEDBACK_DB_PATH,
) -> dict[str, Any] | None:
    """Transition incident status and append an immutable row to incident_status_log."""
    init_db(db_path)
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM incidents WHERE incident_id = ?", (int(incident_id),)
        ).fetchone()
        if not existing:
            return None
        new_backup = backup_bus_id if backup_bus_id is not None else existing["backup_bus_id"]
        new_insp = (
            inspection_status
            if inspection_status is not None
            else existing["inspection_status"]
        )
        conn.execute(
            """
            UPDATE incidents
            SET status = ?, backup_bus_id = ?, inspection_status = ?, updated_at_utc = ?
            WHERE incident_id = ?
            """,
            (status, new_backup, new_insp, now, int(incident_id)),
        )
        conn.execute(
            """
            INSERT INTO incident_status_log (
                incident_id, status, backup_bus_id, inspection_status,
                officer_code, note, created_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(incident_id),
                status,
                new_backup,
                new_insp,
                officer_code.strip() or "CTRL-00",
                note.strip(),
                now,
            ),
        )
        conn.commit()
    return get_incident(incident_id, db_path=db_path)


def count_incidents_by_cause(db_path: Path = FEEDBACK_DB_PATH) -> dict[str, int]:
    """Return incident counts grouped by cause_hint (external/internal/unknown)."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT cause_hint, COUNT(*) AS cnt FROM incidents GROUP BY cause_hint"
        ).fetchall()
    counts = {"external": 0, "internal": 0, "unknown": 0}
    for r in rows:
        key = str(r["cause_hint"])
        counts[key] = int(r["cnt"])
    counts["total"] = sum(counts.values())
    return counts


def insert_oil_change(
    bus_id: str,
    day: int,
    officer_code: str = "MF-00",
    note: str = "",
    db_path: Path = FEEDBACK_DB_PATH,
) -> dict[str, Any]:
    """Append an immutable oil-change event to oil_change_log."""
    init_db(db_path)
    created_at_utc = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO oil_change_log (bus_id, day, service_type, officer_code, note, created_at_utc)
            VALUES (?, ?, 'engine_oil', ?, ?, ?)
            """,
            (bus_id, int(day), officer_code.strip() or "MF-00", note.strip(), created_at_utc),
        )
        conn.commit()
        row_id = int(cur.lastrowid)
    return {
        "id": row_id,
        "bus_id": bus_id,
        "day": int(day),
        "service_type": "engine_oil",
        "officer_code": officer_code.strip() or "MF-00",
        "note": note.strip(),
        "created_at_utc": created_at_utc,
    }


def list_oil_changes(
    bus_id: str,
    db_path: Path = FEEDBACK_DB_PATH,
) -> list[dict[str, Any]]:
    """Return logged oil changes for a bus, newest-first."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, bus_id, day, service_type, officer_code, note, created_at_utc
            FROM oil_change_log
            WHERE bus_id = ?
            ORDER BY id DESC
            """,
            (bus_id,),
        ).fetchall()
    return [dict(r) for r in rows]
