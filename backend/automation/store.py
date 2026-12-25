"""Lokale Historie und transaktionale Outbox für Vertragsereignisse."""

import json
from datetime import datetime

from ..database.clock import business_day, utc_now
from ..database.store import connect


def now():
    return utc_now()


def _event_day(occurred_at, recorded):
    """Genannter Tag, bei einem Zeitpunkt mit Zeitzone dessen fachlicher Tag, sonst der Tag der Erfassung."""
    try:
        moment = datetime.fromisoformat(occurred_at)
    except ValueError:
        return business_day(recorded)
    return business_day(occurred_at) if moment.tzinfo else moment.date().isoformat()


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
            "INSERT INTO policy_snapshots (policy_id, recorded_at, snapshot, business_valid_from) VALUES (?, ?, ?, ?)",
            (policy_id, timestamp, encoded, None if snapshot.get("effective_at") else business_day(timestamp)),
        ).lastrowid
        db.execute("INSERT INTO domain_events (id, snapshot_id, policy_id, kind, origin, occurred_at, recorded_at, business_valid_from) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (event_id, snapshot_id, policy_id, kind, origin, occurred_at, timestamp,
                    _event_day(occurred_at, timestamp)))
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
