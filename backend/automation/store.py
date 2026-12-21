"""Lokale Historie und transaktionale Outbox für Vertragsereignisse."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from ..database.temporal import ensure_temporal

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "automation.db"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def connect(path=DEFAULT_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS policy_snapshots (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL, recorded_at TEXT NOT NULL,
            snapshot TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS domain_events (
            id TEXT PRIMARY KEY, snapshot_id INTEGER NOT NULL REFERENCES policy_snapshots(id),
            policy_id TEXT NOT NULL, kind TEXT NOT NULL, origin TEXT NOT NULL,
            occurred_at TEXT NOT NULL, recorded_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS event_outbox (
            event_id TEXT PRIMARY KEY REFERENCES domain_events(id), processed_at TEXT
        );
        CREATE TABLE IF NOT EXISTS action_decisions (
            id INTEGER PRIMARY KEY, event_id TEXT NOT NULL UNIQUE REFERENCES domain_events(id),
            action TEXT NOT NULL, outcome TEXT NOT NULL, reason TEXT NOT NULL,
            ruleset TEXT NOT NULL, decided_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS event_outbox_history (
            id INTEGER PRIMARY KEY, event_id TEXT NOT NULL REFERENCES event_outbox(event_id),
            processed_at TEXT, technical_valid_from TEXT, technical_valid_to TEXT,
            business_valid_from TEXT, business_valid_to TEXT
        );
    """)
    ensure_temporal(db, ("policy_snapshots", "domain_events", "event_outbox_history",
                         "event_outbox", "action_decisions"))
    db.commit()
    return db


def record_policy_event(event_id, policy_id, snapshot, kind, origin, occurred_at, path=DEFAULT_PATH):
    """Speichert Vertragsstand und Ereignis gemeinsam. Die Ereignis-ID stammt vom Aufrufer."""
    if not all(isinstance(value, str) and value for value in (event_id, policy_id, kind, origin, occurred_at)):
        raise ValueError("Ereignisangaben fehlen.")
    if not isinstance(snapshot, dict):
        raise ValueError("Ein Vertragsstand wird benötigt.")
    encoded = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, allow_nan=False)
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("""
            SELECT e.*, s.snapshot FROM domain_events e
            JOIN policy_snapshots s ON s.id = e.snapshot_id WHERE e.id = ?
        """, (event_id,)).fetchone()
        if existing:
            if (existing["policy_id"], existing["kind"], existing["origin"], existing["occurred_at"], existing["snapshot"]) != (
                policy_id, kind, origin, occurred_at, encoded
            ):
                raise ValueError("Ereignis-ID wurde mit anderen Angaben verwendet.")
            return existing["snapshot_id"]
        timestamp = now()
        snapshot_id = db.execute(
            "INSERT INTO policy_snapshots (policy_id, recorded_at, snapshot) VALUES (?, ?, ?)",
            (policy_id, timestamp, encoded),
        ).lastrowid
        db.execute("INSERT INTO domain_events (id, snapshot_id, policy_id, kind, origin, occurred_at, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (event_id, snapshot_id, policy_id, kind, origin, occurred_at, timestamp))
        db.execute("INSERT INTO event_outbox (event_id) VALUES (?)", (event_id,))
        return snapshot_id


def history(path=DEFAULT_PATH):
    with connect(path) as db:
        return [dict(row) for row in db.execute("""
            SELECT e.id, e.policy_id, e.kind, e.origin, e.occurred_at,
                   d.action, d.outcome, d.reason, d.ruleset, d.decided_at
            FROM domain_events e LEFT JOIN action_decisions d ON d.event_id = e.id
            ORDER BY e.recorded_at DESC, e.id DESC LIMIT 100
        """)]
