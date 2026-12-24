"""Vertragsverlängerungen als Vertragsänderung und jede Entscheidung darüber."""
from ..temporal import ensure_temporal


def apply(db):
    if "renewed_until" not in {row[1] for row in db.execute("PRAGMA table_info(policy_changes)")}:
        db.execute("ALTER TABLE policy_changes ADD COLUMN renewed_until TEXT")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS policy_renewals (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            customer_id TEXT NOT NULL REFERENCES customers(id), change_id TEXT UNIQUE REFERENCES policy_changes(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('renewed', 'rejected')), decision_reason TEXT NOT NULL,
            ruleset TEXT NOT NULL, acceptance_ruleset TEXT NOT NULL, details TEXT NOT NULL, renewed_until TEXT,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((outcome = 'renewed') = (change_id IS NOT NULL) AND (outcome = 'renewed') = (renewed_until IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS policy_renewals_policy ON policy_renewals(policy_id, effective_at);
        CREATE UNIQUE INDEX IF NOT EXISTS policy_changes_one_renewal ON policy_changes(policy_id, effective_at)
            WHERE kind = 'renewal';
        CREATE TRIGGER IF NOT EXISTS renewal_needs_term BEFORE INSERT ON policy_changes
        WHEN (NEW.kind = 'renewal') <> (NEW.renewed_until IS NOT NULL)
          OR (NEW.kind = 'renewal' AND NEW.renewed_until <= NEW.effective_at)
        BEGIN SELECT RAISE(ABORT, 'Renewal requires a later end'); END;
        CREATE TRIGGER IF NOT EXISTS renewal_keeps_term BEFORE UPDATE OF renewed_until ON policy_changes
        WHEN NEW.renewed_until IS NOT OLD.renewed_until
        BEGIN SELECT RAISE(ABORT, 'Renewal is final'); END;
    """)
    ensure_temporal(db, ("policy_renewals",))
