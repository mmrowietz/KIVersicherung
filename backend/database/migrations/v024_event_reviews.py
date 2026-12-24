"""Abschluss von Einträgen der Prüfliste. Entscheidungen zu Ereignissen sind endgültig."""
from ..temporal import ensure_temporal


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS action_decision_closures (
            id INTEGER PRIMARY KEY, decision_id INTEGER NOT NULL UNIQUE REFERENCES action_decisions(id),
            reason TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS action_decisions_review ON action_decisions(id) WHERE outcome = 'review';
        CREATE INDEX IF NOT EXISTS event_outbox_open ON event_outbox(event_id) WHERE processed_at IS NULL;
        CREATE TRIGGER IF NOT EXISTS only_reviews_are_closed BEFORE INSERT ON action_decision_closures
        WHEN (SELECT outcome FROM action_decisions WHERE id = NEW.decision_id) IS NOT 'review'
        BEGIN SELECT RAISE(ABORT, 'Decision needs no review'); END;
        CREATE TRIGGER IF NOT EXISTS review_closure_is_final
        BEFORE UPDATE OF decision_id, recorded_by, recorded_at, effective_at ON action_decision_closures
        BEGIN SELECT RAISE(ABORT, 'Closure is final'); END;
        CREATE TRIGGER IF NOT EXISTS action_decision_is_final
        BEFORE UPDATE OF event_id, action, outcome, reason, ruleset, decided_at ON action_decisions
        BEGIN SELECT RAISE(ABORT, 'Decision is final'); END;
    """)
    ensure_temporal(db, ("action_decision_closures",))
