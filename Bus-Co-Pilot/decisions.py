"""Append-only log of human decisions, shared by both modules (SQLite)."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

DB = Path(__file__).resolve().parent / "data" / "decisions.db"


def _connect():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS decisions (
        id INTEGER PRIMARY KEY, made_at TEXT, module TEXT, item_id TEXT,
        decision TEXT, note TEXT, snapshot TEXT)""")
    return con


def save(module: str, item_id: str, decision: str, note: str, snapshot: dict):
    """snapshot = what the person was looking at, so later data changes can't rewrite it."""
    with closing(_connect()) as con, con:
        con.execute("INSERT INTO decisions (made_at, module, item_id, decision, note, snapshot) "
                    "VALUES (?,?,?,?,?,?)", (datetime.now().isoformat(timespec="seconds"),
                                             module, item_id, decision, note, json.dumps(snapshot)))


def latest(module: str) -> dict:
    with closing(_connect()) as con:
        rows = con.execute("SELECT * FROM decisions WHERE module=? ORDER BY id", (module,)).fetchall()
    return {r["item_id"]: {**dict(r), "snapshot": json.loads(r["snapshot"])} for r in rows}
