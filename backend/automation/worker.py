"""Verarbeitet die Outbox zu nachvollziehbaren Entscheidungen."""

from ..modules.oversight import journal as oversight
from ..modules.oversight.register import EVENTS
from .rules import LABELS, RULESET, decide
from .store import connect, now

_OPEN = """
    SELECT e.id, e.policy_id, e.kind, e.origin, e.recorded_at,
           CASE WHEN json_extract(s.snapshot, '$.withdrawn') AND e.kind = 'PolicyChangeRevised' THEN (
               SELECT c.kind FROM policy_versions v JOIN policy_changes c ON c.id = v.change_key
               WHERE v.id = json_extract(s.snapshot, '$.version_id')) END AS lapsed
    FROM event_outbox o JOIN domain_events e ON e.id = o.event_id JOIN policy_snapshots s ON s.id = e.snapshot_id
    WHERE o.processed_at IS NULL
"""


def _process(db, event, timestamp):
    """Alle Folgen eines Vorgangs tragen den Zeitpunkt des Ereignisses."""
    documents = [row[0] for row in db.execute("SELECT DISTINCT kind FROM documents WHERE policy_id = ? AND recorded_at = ?",
                                              (event["policy_id"], event["recorded_at"]))]
    action, outcome, reason = decide(event["kind"], event["origin"], documents, event["lapsed"])
    db.execute("""
        INSERT INTO action_decisions (event_id, action, outcome, reason, ruleset, decided_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (event["id"], action, outcome, reason, RULESET, timestamp))
    db.execute("""
        INSERT INTO event_outbox_history
        (event_id, processed_at, technical_valid_from, technical_valid_to, business_valid_from, business_valid_to)
        SELECT event_id, processed_at, technical_valid_from, ?, business_valid_from, business_valid_to
        FROM event_outbox WHERE event_id = ?
    """, (timestamp, event["id"]))
    db.execute("""
        UPDATE event_outbox SET processed_at = ?, technical_valid_from = ?, technical_valid_to = NULL
        WHERE event_id = ?
    """, (timestamp, timestamp, event["id"]))
    return outcome, reason


def policies_open(db, today):
    return [row[0] for row in db.execute("""
        SELECT e.policy_id FROM event_outbox o JOIN domain_events e ON e.id = o.event_id
        WHERE o.processed_at IS NULL GROUP BY e.policy_id ORDER BY MIN(e.recorded_at), e.policy_id
    """)]


def process_policy(db, policy_id, recorded):
    """Wertet in der laufenden Transaktion alle offenen Ereignisse eines Vertrags aus. Liefert Einträge für die Prüfliste."""
    reviews = []
    for event in db.execute(_OPEN + " AND e.policy_id = ? ORDER BY e.recorded_at, e.id", (policy_id,)).fetchall():
        outcome, reason = _process(db, event, recorded)
        if outcome == "review":
            reviews.append(f"{LABELS.get(event['kind'], event['kind'])}, Ereignis {event['id']}: {reason}")
    return reviews


def process_next(path=None):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        event = db.execute(_OPEN + " ORDER BY e.recorded_at, e.id LIMIT 1").fetchone()
        if event is None or not oversight.may_run(db, EVENTS, RULESET):
            return False
        _process(db, event, now())
        return True
