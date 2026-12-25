"""Prüfliste: Vertragsereignisse, die eine Regel an einen Menschen gibt."""
from contextlib import closing

from . import clock
from .store import open_store
from ..automation.rules import LABELS, ORIGINS
from ..modules.billing.payments import text_input

LIMIT = 100
_OPEN = """
    FROM action_decisions d JOIN domain_events e ON e.id = d.event_id
    WHERE d.outcome = 'review' AND NOT EXISTS (SELECT 1 FROM action_decision_closures c WHERE c.decision_id = d.id)
"""


class UnknownReview(ValueError):
    pass


def list_reviews(path=None):
    with closing(open_store(path)) as db:
        rows = db.execute(f"""
            SELECT d.id, e.policy_id, e.kind, e.origin, e.occurred_at, e.recorded_at, d.reason, d.ruleset {_OPEN} ORDER BY d.id LIMIT ?
        """, (LIMIT,)).fetchall()
        return {"reviews": [dict(row, label=LABELS.get(row["kind"], row["kind"]),
                                 origin_label=ORIGINS.get(row["origin"], row["origin"])) for row in rows],
                "total": db.execute(f"SELECT COUNT(*) {_OPEN}").fetchone()[0],
                "pending": db.execute("SELECT COUNT(*) FROM event_outbox WHERE processed_at IS NULL").fetchone()[0]}


def close_review(decision_id, reason, actor, path=None):
    """Schließt einen Eintrag ab. Am Vertrag ändert sich dadurch nichts."""
    reason = text_input(reason, "Eine Begründung", required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute(f"SELECT 1 {_OPEN} AND d.id = ?", (decision_id,)).fetchone():
            raise UnknownReview("Offener Eintrag der Prüfliste nicht gefunden.")
        recorded = clock.utc_now()
        db.execute("""
            INSERT INTO action_decision_closures (decision_id, reason, recorded_by, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?)
        """, (decision_id, reason, actor, recorded, clock.business_day(recorded)))
    return list_reviews(path)
