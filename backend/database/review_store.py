"""Prüfliste: Vertragsereignisse, die eine Regel an einen Menschen gibt."""
from contextlib import closing

from . import clock, reissue_store
from .store import open_store
from ..automation.rules import EXPECTED, LABELS, MISSING_DOCUMENT, ORIGINS
from ..modules.billing.payments import text_input
from ..modules.followups import journal
from ..modules.followups.rules import REVIEWS
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import REVIEW_CLOSURE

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


def _completed(db, entry):
    """Liegen die erwarteten Dokumente inzwischen vor? Es zählen nur Dokumente vor dem nächsten Ereignis des Vertrags."""
    later = db.execute("SELECT MIN(recorded_at) FROM domain_events WHERE policy_id = ? AND recorded_at > ?",
                       (entry["policy_id"], entry["recorded_at"])).fetchone()[0]
    documents = {row[0] for row in db.execute(
        "SELECT kind FROM documents WHERE policy_id = ? AND recorded_at >= ? AND (? IS NULL OR recorded_at < ?)",
        (entry["policy_id"], entry["recorded_at"], later, later))}
    return all(set(group) & documents for group in EXPECTED.get(entry["kind"], ((),)))


def close_completed(today=None, path=None):
    """Tageslauf: Erzeugt fehlende Dokumente, soweit möglich, und schließt Einträge, deren Dokumente vorliegen.

    Liefert die Zahl der geprüften, geschlossenen und Fehler.
    """
    changed = failed = 0
    with closing(open_store(path)) as db:
        found = db.execute(f"""SELECT d.id, e.id AS event_id, e.policy_id, e.kind, e.recorded_at {_OPEN} AND d.reason = ?
            ORDER BY d.id""", (MISSING_DOCUMENT,)).fetchall()
        for entry in found:
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    if not oversight.may_run(db, REVIEW_CLOSURE, REVIEWS) or not db.execute(f"SELECT 1 {_OPEN} AND d.id = ?", (entry["id"],)).fetchone():
                        continue
                    recorded = clock.utc_now()
                    created = [] if _completed(db, entry) else reissue_store.reissue(db, entry, recorded)
                    if not _completed(db, entry):
                        continue
                    reason = "Die fehlenden Dokumente wurden nachträglich erstellt." if created else "Die erwarteten Dokumente liegen inzwischen vor."
                    _close(db, entry["id"], reason, journal.ACTOR, recorded)
                    journal.record(db, REVIEW_CLOSURE, REVIEWS, "event_review", entry["id"], "closed", reason,
                                   {"kind": entry["kind"], "created": created},
                                   "§ 23 VAG", recorded, policy_id=db.execute("SELECT id FROM issued_policies WHERE id = ?",
                                                                              (entry["policy_id"],)).fetchone() and entry["policy_id"])
                    changed += 1
            except Exception as error:  # Ein fehlerhafter Eintrag hält die übrigen nicht auf.
                failed += 1
                print(f"Prüfliste, Eintrag {entry['id']}: {type(error).__name__}, wird wiederholt.")
    return len(found), changed, failed


def _close(db, decision_id, reason, actor, recorded):
    db.execute("""
        INSERT INTO action_decision_closures (decision_id, reason, recorded_by, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?)
    """, (decision_id, reason, actor, recorded, clock.business_day(recorded)))


def close_review(decision_id, reason, actor, path=None):
    """Schließt einen Eintrag ab. Am Vertrag ändert sich dadurch nichts."""
    reason = text_input(reason, "Eine Begründung", required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute(f"SELECT 1 {_OPEN} AND d.id = ?", (decision_id,)).fetchone():
            raise UnknownReview("Offener Eintrag der Prüfliste nicht gefunden.")
        _close(db, decision_id, reason, actor, clock.utc_now())
    return list_reviews(path)
