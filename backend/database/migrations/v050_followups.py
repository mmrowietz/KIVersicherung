"""Folgearbeiten nach Regeln: Protokoll der Regelentscheidungen. Eigene Klagen brauchen nur noch eine sachkundige Person (E40)."""
from ..temporal import ensure_temporal

_TABLE = """id INTEGER PRIMARY KEY, process TEXT NOT NULL, ruleset TEXT NOT NULL, subject_kind TEXT NOT NULL, subject_id TEXT NOT NULL,
    policy_id TEXT REFERENCES issued_policies(id), application_id TEXT REFERENCES applications(id), outcome TEXT NOT NULL,
    summary TEXT NOT NULL, inputs TEXT NOT NULL, provisions TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL,
    effective_at TEXT NOT NULL"""
_DECIDERS = """SELECT d.recorded_by FROM recovery_items i JOIN claim_decisions d ON d.id = (
    SELECT MAX(x.id) FROM claim_decisions x WHERE x.assessment_id = (SELECT MAX(id) FROM claim_item_assessments WHERE item_id = i.claim_item_id))
    WHERE i.recovery_id = NEW.recovery_id"""


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    db.execute(f"CREATE TABLE IF NOT EXISTS rule_decisions ({_TABLE})")
    ensure_temporal(db, ("rule_decisions",))
    final = [row[1] for row in db.execute("PRAGMA table_info(rule_decisions)") if "_valid_" not in row[1]
             and row[1] not in ("recorded_by", "summary", "inputs")]  # Diese Angaben ersetzt eine Löschung.
    db.execute(f"""CREATE TRIGGER IF NOT EXISTS rule_decisions_are_final BEFORE UPDATE OF {', '.join(final)} ON rule_decisions
                   BEGIN SELECT RAISE(ABORT, 'Rule decision is final'); END""")
    db.execute("CREATE TRIGGER IF NOT EXISTS rule_decisions_stay BEFORE DELETE ON rule_decisions BEGIN SELECT RAISE(ABORT, 'Rule decision is final'); END")
    db.execute("CREATE INDEX IF NOT EXISTS rule_decisions_subject ON rule_decisions(process, subject_kind, subject_id)")
    # Bisher gab eine zweite Person frei. Wer über den Schaden entschieden hat, gibt die Rückforderung weiter nicht frei.
    trigger = db.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger' AND name LIKE '%second_person' AND tbl_name = 'recovery_decisions'").fetchone()
    if trigger:
        db.execute(f"DROP TRIGGER {trigger[0]}")
    db.execute(f"""CREATE TRIGGER IF NOT EXISTS recovery_approver_did_not_decide_the_claim BEFORE INSERT ON recovery_decisions
                   WHEN NEW.outcome = 'approved' AND NEW.recorded_by IN ({_DECIDERS})
                   BEGIN SELECT RAISE(ABORT, 'Approval requires a person who did not decide the claim'); END""")
