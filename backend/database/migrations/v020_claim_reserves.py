"""Schadenreserven je Teilschaden. Für ältere Schäden entsteht die erste Reserve mit dem nächsten Vorgang."""
from ..temporal import ensure_temporal


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS claim_reserves (
            id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES claim_items(id),
            assessment_id INTEGER NOT NULL REFERENCES claim_item_assessments(id),
            amount TEXT NOT NULL CHECK (CAST(amount AS REAL) >= 0), currency TEXT NOT NULL,
            basis TEXT NOT NULL CHECK (basis IN ('estimate', 'decision', 'no_benefit', 'not_insured')),
            method TEXT NOT NULL, ruleset TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS claim_reserves_item ON claim_reserves(item_id);
        CREATE TRIGGER IF NOT EXISTS claim_reserve_same_item BEFORE INSERT ON claim_reserves
        WHEN (SELECT item_id FROM claim_item_assessments WHERE id = NEW.assessment_id) IS NOT NEW.item_id
        BEGIN SELECT RAISE(ABORT, 'Assessment belongs to another item'); END;
        CREATE TRIGGER IF NOT EXISTS claim_reserve_is_final
        BEFORE UPDATE OF item_id, assessment_id, amount, currency, basis, method, ruleset, effective_at ON claim_reserves
        BEGIN SELECT RAISE(ABORT, 'Claim reserve is final'); END;
    """)
    ensure_temporal(db, ("claim_reserves",))
