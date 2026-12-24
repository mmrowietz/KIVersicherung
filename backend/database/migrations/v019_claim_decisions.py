"""Prüfung von Schäden und Entscheidungen je Teilschaden."""
from ..temporal import ensure_temporal

TABLES = ("claim_reviews", "claim_decisions")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS claim_reviews (
            id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id),
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS claim_reviews_claim ON claim_reviews(claim_id);
        CREATE TABLE IF NOT EXISTS claim_decisions (
            id INTEGER PRIMARY KEY, assessment_id INTEGER NOT NULL REFERENCES claim_item_assessments(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('full', 'partial', 'rejected', 'closed')),
            amount TEXT, currency TEXT NOT NULL, reason TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((outcome IN ('full', 'partial')) = (amount IS NOT NULL)),
            CHECK (amount IS NULL OR CAST(amount AS REAL) > 0)
        );
        CREATE INDEX IF NOT EXISTS claim_decisions_assessment ON claim_decisions(assessment_id);
        CREATE TRIGGER IF NOT EXISTS claim_decision_needs_cover BEFORE INSERT ON claim_decisions
        WHEN NEW.amount IS NOT NULL
            AND (SELECT outcome FROM claim_item_assessments WHERE id = NEW.assessment_id) IS NOT 'insured'
        BEGIN SELECT RAISE(ABORT, 'Benefit needs insurance cover'); END;
        CREATE TRIGGER IF NOT EXISTS claim_decision_uses_current_assessment BEFORE INSERT ON claim_decisions
        WHEN EXISTS (SELECT 1 FROM claim_item_assessments old JOIN claim_item_assessments new ON new.item_id = old.item_id
                     WHERE old.id = NEW.assessment_id AND new.id > old.id)
        BEGIN SELECT RAISE(ABORT, 'Assessment is outdated'); END;
        CREATE TRIGGER IF NOT EXISTS claim_decision_needs_review BEFORE INSERT ON claim_decisions
        WHEN NOT EXISTS (SELECT 1 FROM claim_reviews r JOIN claim_items i ON i.claim_id = r.claim_id
                         JOIN claim_item_assessments s ON s.item_id = i.id WHERE s.id = NEW.assessment_id)
        BEGIN SELECT RAISE(ABORT, 'Claim is not under review'); END;
        CREATE TRIGGER IF NOT EXISTS claim_review_is_final BEFORE UPDATE OF claim_id, effective_at ON claim_reviews
        BEGIN SELECT RAISE(ABORT, 'Claim review is final'); END;
        CREATE TRIGGER IF NOT EXISTS claim_decision_is_final
        BEFORE UPDATE OF assessment_id, outcome, amount, currency, effective_at ON claim_decisions
        BEGIN SELECT RAISE(ABORT, 'Claim decision is final'); END;
    """)
    ensure_temporal(db, TABLES)
