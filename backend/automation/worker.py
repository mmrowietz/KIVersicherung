"""Verarbeitet die Outbox zu nachvollziehbaren Entscheidungen."""

from .rules import RULESET, decide
from .store import DEFAULT_PATH, connect, now


def process_next(path=DEFAULT_PATH):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        event = db.execute("""
            SELECT e.id, e.kind, e.origin FROM event_outbox o
            JOIN domain_events e ON e.id = o.event_id
            WHERE o.processed_at IS NULL ORDER BY e.recorded_at, e.id LIMIT 1
        """).fetchone()
        if event is None:
            return False
        action, outcome, reason = decide(event["kind"], event["origin"])
        timestamp = now()
        db.execute("""
            INSERT INTO action_decisions (event_id, action, outcome, reason, ruleset, decided_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (event["id"], action, outcome, reason, RULESET, timestamp))
        db.execute("UPDATE event_outbox SET processed_at = ? WHERE event_id = ?", (timestamp, event["id"]))
        return True
