"""Schäden mit Angaben des Kunden, Vertragszuordnung und internen Notizen."""
from ..temporal import ensure_temporal

TABLES = ("claims", "claim_statements", "claim_assignments", "claim_notes")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS claims (
            id TEXT PRIMARY KEY, number TEXT NOT NULL UNIQUE, customer_id TEXT NOT NULL REFERENCES customers(id),
            channel TEXT NOT NULL CHECK (channel IN ('customer', 'internal')),
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS claims_customer ON claims(customer_id);
        CREATE INDEX IF NOT EXISTS claims_recorded ON claims(recorded_at);
        CREATE TABLE IF NOT EXISTS claim_statements (
            id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id),
            kind TEXT NOT NULL CHECK (kind IN ('report', 'supplement')),
            channel TEXT NOT NULL CHECK (channel IN ('customer', 'internal')),
            occurred_on TEXT, damage_kind TEXT, description TEXT NOT NULL, location TEXT, claimant TEXT, estimated_amount TEXT,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((kind = 'report') = (occurred_on IS NOT NULL) AND (kind = 'report') = (damage_kind IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS claim_statements_claim ON claim_statements(claim_id);
        CREATE UNIQUE INDEX IF NOT EXISTS claim_statements_one_report ON claim_statements(claim_id) WHERE kind = 'report';
        CREATE TABLE IF NOT EXISTS claim_assignments (
            id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id),
            policy_id TEXT NOT NULL REFERENCES issued_policies(id), policy_version_id INTEGER REFERENCES policy_versions(id),
            damage_kind TEXT NOT NULL, outcome TEXT NOT NULL CHECK (outcome IN ('insured', 'not_insured')),
            decision_reason TEXT NOT NULL, product_id TEXT NOT NULL, product_version TEXT NOT NULL,
            coverage_id TEXT, coverage_limit TEXT, currency TEXT NOT NULL, ruleset TEXT NOT NULL, reason TEXT,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK (outcome = 'not_insured' OR (policy_version_id IS NOT NULL AND coverage_id IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS claim_assignments_claim ON claim_assignments(claim_id);
        CREATE INDEX IF NOT EXISTS claim_assignments_policy ON claim_assignments(policy_id);
        CREATE TABLE IF NOT EXISTS claim_notes (
            id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id), content TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS claim_notes_claim ON claim_notes(claim_id);
        CREATE TRIGGER IF NOT EXISTS claim_is_final BEFORE UPDATE OF id, number, customer_id, channel, effective_at ON claims
        BEGIN SELECT RAISE(ABORT, 'Claim identity is final'); END;
        CREATE TRIGGER IF NOT EXISTS claim_statement_is_final BEFORE UPDATE OF claim_id, kind, occurred_on, damage_kind ON claim_statements
        BEGIN SELECT RAISE(ABORT, 'Claim statement is final'); END;
        CREATE TRIGGER IF NOT EXISTS claim_assignment_is_final BEFORE UPDATE OF claim_id, policy_id, policy_version_id, damage_kind,
            outcome, decision_reason, product_version, coverage_id, coverage_limit, effective_at ON claim_assignments
        BEGIN SELECT RAISE(ABORT, 'Claim assignment is final'); END;
    """)
    if "claim_id" not in {row[1] for row in db.execute("PRAGMA table_info(documents)")}:
        db.execute("ALTER TABLE documents ADD COLUMN claim_id TEXT REFERENCES claims(id)")
    ensure_temporal(db, TABLES)
