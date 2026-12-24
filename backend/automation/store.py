"""Lokale Historie und transaktionale Outbox für Vertragsereignisse."""

import json
from datetime import datetime, timezone
from ..database.store import connect

def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def record_policy_event(event_id, policy_id, snapshot, kind, origin, occurred_at, path=None):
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


def history(path=None):
    with connect(path) as db:
        return [dict(row) for row in db.execute("""
            SELECT e.id, e.policy_id, e.kind, e.origin, e.occurred_at,
                   d.action, d.outcome, d.reason, d.ruleset, d.decided_at, c.recorded_at AS closed_at
            FROM domain_events e LEFT JOIN action_decisions d ON d.event_id = e.id
            LEFT JOIN action_decision_closures c ON c.decision_id = d.id
            ORDER BY e.recorded_at DESC, e.id DESC LIMIT 100
        """)]
