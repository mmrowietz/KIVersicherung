"""Zahlungen auf entschiedene Schäden mit Freigabe durch eine zweite Person, dazu Rückzahlungen."""
from ..temporal import ensure_temporal

TABLES = ("claim_payments", "claim_payment_decisions", "claim_repayments")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS claim_payments (
            id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES claim_items(id),
            decision_id INTEGER NOT NULL REFERENCES claim_decisions(id),
            recipient TEXT NOT NULL CHECK (recipient IN ('customer', 'claimant')), recipient_name TEXT,
            amount TEXT NOT NULL CHECK (CAST(amount AS REAL) > 0), currency TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((recipient = 'claimant') = (recipient_name IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS claim_payments_item ON claim_payments(item_id);
        CREATE INDEX IF NOT EXISTS claim_payments_decision ON claim_payments(decision_id);
        CREATE TABLE IF NOT EXISTS claim_payment_decisions (
            id INTEGER PRIMARY KEY, payment_id INTEGER NOT NULL UNIQUE REFERENCES claim_payments(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('approved', 'rejected')), reason TEXT,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((outcome = 'rejected') = (reason IS NOT NULL))
        );
        CREATE TABLE IF NOT EXISTS claim_repayments (
            id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES claim_items(id),
            amount TEXT NOT NULL CHECK (CAST(amount AS REAL) > 0), currency TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS claim_repayments_item ON claim_repayments(item_id);
        CREATE TRIGGER IF NOT EXISTS claim_payment_needs_benefit BEFORE INSERT ON claim_payments
        WHEN NOT EXISTS (SELECT 1 FROM claim_decisions d JOIN claim_item_assessments s ON s.id = d.assessment_id
                         WHERE d.id = NEW.decision_id AND s.item_id = NEW.item_id AND d.amount IS NOT NULL)
        BEGIN SELECT RAISE(ABORT, 'Payment needs a benefit decision'); END;
        CREATE TRIGGER IF NOT EXISTS claim_payment_once_per_decision BEFORE INSERT ON claim_payments
        WHEN EXISTS (SELECT 1 FROM claim_payments p LEFT JOIN claim_payment_decisions r ON r.payment_id = p.id
                     WHERE p.decision_id = NEW.decision_id AND r.outcome IS NOT 'rejected')
        BEGIN SELECT RAISE(ABORT, 'Decision already has a payment'); END;
        CREATE TRIGGER IF NOT EXISTS claim_payment_second_person BEFORE INSERT ON claim_payment_decisions
        WHEN NEW.outcome = 'approved' AND EXISTS (
            SELECT 1 FROM claim_payments p JOIN claim_decisions d ON d.id = p.decision_id
            WHERE p.id = NEW.payment_id AND NEW.recorded_by IN (p.recorded_by, d.recorded_by))
        BEGIN SELECT RAISE(ABORT, 'Payment needs a second person'); END;
        CREATE TRIGGER IF NOT EXISTS claim_payment_uses_current_decision BEFORE INSERT ON claim_payment_decisions
        WHEN NEW.outcome = 'approved' AND (SELECT decision_id FROM claim_payments WHERE id = NEW.payment_id) IS NOT (
            SELECT MAX(d.id) FROM claim_decisions d WHERE d.assessment_id = (
                SELECT MAX(s.id) FROM claim_item_assessments s
                WHERE s.item_id = (SELECT item_id FROM claim_payments WHERE id = NEW.payment_id)))
        BEGIN SELECT RAISE(ABORT, 'Decision is outdated'); END;
        CREATE TRIGGER IF NOT EXISTS claim_payment_is_final
        BEFORE UPDATE OF item_id, decision_id, recipient, amount, currency, effective_at ON claim_payments
        BEGIN SELECT RAISE(ABORT, 'Claim payment is final'); END;
        CREATE TRIGGER IF NOT EXISTS claim_payment_decision_is_final
        BEFORE UPDATE OF payment_id, outcome, effective_at ON claim_payment_decisions
        BEGIN SELECT RAISE(ABORT, 'Payment decision is final'); END;
        CREATE TRIGGER IF NOT EXISTS claim_repayment_is_final
        BEFORE UPDATE OF item_id, amount, currency, effective_at ON claim_repayments
        BEGIN SELECT RAISE(ABORT, 'Claim repayment is final'); END;
    """)
    ensure_temporal(db, TABLES)
