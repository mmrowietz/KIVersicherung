"""Schäden mit Teilschäden, Vertragszuordnung, Deckungsprüfung je Teilschaden und internen Notizen."""
from ..temporal import ensure_temporal

TABLES = ("claims", "claim_statements", "claim_items", "claim_assignments", "claim_item_assessments", "claim_notes")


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
            occurred_on TEXT, description TEXT NOT NULL, location TEXT,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((kind = 'report') = (occurred_on IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS claim_statements_claim ON claim_statements(claim_id);
        CREATE UNIQUE INDEX IF NOT EXISTS claim_statements_one_report ON claim_statements(claim_id) WHERE kind = 'report';
        CREATE TABLE IF NOT EXISTS claim_items (
            id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id), position INTEGER NOT NULL CHECK (position > 0),
            channel TEXT NOT NULL CHECK (channel IN ('customer', 'internal')),
            damage_kind TEXT NOT NULL, description TEXT NOT NULL, claimant TEXT, estimated_amount TEXT,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            UNIQUE (claim_id, position)
        );
        CREATE TABLE IF NOT EXISTS claim_assignments (
            id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id),
            policy_id TEXT NOT NULL REFERENCES issued_policies(id), reason TEXT,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS claim_assignments_claim ON claim_assignments(claim_id);
        CREATE INDEX IF NOT EXISTS claim_assignments_policy ON claim_assignments(policy_id);
        CREATE TABLE IF NOT EXISTS claim_item_assessments (
            id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES claim_items(id),
            assignment_id INTEGER NOT NULL REFERENCES claim_assignments(id), policy_version_id INTEGER REFERENCES policy_versions(id),
            damage_kind TEXT NOT NULL, outcome TEXT NOT NULL CHECK (outcome IN ('insured', 'not_insured')),
            decision_reason TEXT NOT NULL, product_id TEXT NOT NULL, product_version TEXT NOT NULL,
            coverage_id TEXT, coverage_limit TEXT, currency TEXT NOT NULL, ruleset TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK (outcome = 'not_insured' OR (policy_version_id IS NOT NULL AND coverage_id IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS claim_item_assessments_item ON claim_item_assessments(item_id);
        CREATE INDEX IF NOT EXISTS claim_item_assessments_assignment ON claim_item_assessments(assignment_id);
        CREATE TRIGGER IF NOT EXISTS claim_assessment_same_claim BEFORE INSERT ON claim_item_assessments
        WHEN (SELECT claim_id FROM claim_items WHERE id = NEW.item_id)
            IS NOT (SELECT claim_id FROM claim_assignments WHERE id = NEW.assignment_id)
        BEGIN SELECT RAISE(ABORT, 'Assessment belongs to another claim'); END;
        CREATE TABLE IF NOT EXISTS claim_notes (
            id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id), content TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS claim_notes_claim ON claim_notes(claim_id);
        CREATE TRIGGER IF NOT EXISTS claim_is_final BEFORE UPDATE OF id, number, customer_id, channel, effective_at ON claims
        BEGIN SELECT RAISE(ABORT, 'Claim identity is final'); END;
        CREATE TRIGGER IF NOT EXISTS claim_statement_is_final BEFORE UPDATE OF claim_id, kind, occurred_on ON claim_statements
        BEGIN SELECT RAISE(ABORT, 'Claim statement is final'); END;
        CREATE TRIGGER IF NOT EXISTS claim_item_is_final BEFORE UPDATE OF claim_id, position, damage_kind, estimated_amount ON claim_items
        BEGIN SELECT RAISE(ABORT, 'Claim item is final'); END;
        CREATE TRIGGER IF NOT EXISTS claim_assignment_is_final BEFORE UPDATE OF claim_id, policy_id, effective_at ON claim_assignments
        BEGIN SELECT RAISE(ABORT, 'Claim assignment is final'); END;
        CREATE TRIGGER IF NOT EXISTS claim_assessment_is_final BEFORE UPDATE OF item_id, assignment_id, policy_version_id, damage_kind,
            outcome, decision_reason, product_id, product_version, coverage_id, coverage_limit, ruleset, effective_at
        ON claim_item_assessments
        BEGIN SELECT RAISE(ABORT, 'Claim assessment is final'); END;
    """)
    if "claim_id" not in {row[1] for row in db.execute("PRAGMA table_info(documents)")}:
        db.execute("ALTER TABLE documents ADD COLUMN claim_id TEXT REFERENCES claims(id)")
    ensure_temporal(db, TABLES)
