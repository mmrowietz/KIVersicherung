"""Kündigungsvorschläge, Entscheidungen und erfassendes Konto bei Fristprüfungen."""
from ..temporal import ensure_temporal


def apply(db):
    columns = {row[1] for row in db.execute("PRAGMA table_info(termination_requests)")}
    if columns and "recorded_by" not in columns:  # v027 entfernt die Tabelle.
        db.execute("ALTER TABLE termination_requests ADD COLUMN recorded_by TEXT")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS termination_proposals (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            case_id INTEGER NOT NULL UNIQUE REFERENCES dunning_cases(id),
            event_code TEXT NOT NULL, ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS termination_proposals_policy ON termination_proposals(policy_id);
        CREATE TABLE IF NOT EXISTS termination_proposal_decisions (
            id INTEGER PRIMARY KEY, proposal_id INTEGER NOT NULL UNIQUE REFERENCES termination_proposals(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('approved', 'rejected')), reason TEXT,
            request_id TEXT REFERENCES termination_requests(id), recorded_by TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((outcome = 'approved') = (request_id IS NOT NULL)), CHECK (outcome = 'approved' OR reason IS NOT NULL)
        );
    """)
    ensure_temporal(db, ("termination_proposals", "termination_proposal_decisions"))
