"""Zahlungsjournal je Vertrag. Korrekturen sind Gegenbuchungen."""
from ..temporal import ensure_temporal


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS payments (
            id TEXT PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            kind TEXT NOT NULL CHECK (kind IN ('receipt', 'payout', 'chargeback', 'correction')),
            amount TEXT NOT NULL, currency TEXT NOT NULL,
            invoice_id TEXT REFERENCES invoices(id),
            related_payment_id TEXT UNIQUE REFERENCES payments(id),
            reference TEXT, reason TEXT, recorded_by TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((kind IN ('chargeback', 'correction')) = (related_payment_id IS NOT NULL)),
            CHECK (kind <> 'receipt' OR CAST(amount AS REAL) > 0),
            CHECK (kind NOT IN ('payout', 'chargeback') OR CAST(amount AS REAL) < 0)
        );
        CREATE INDEX IF NOT EXISTS payments_policy ON payments(policy_id);
        CREATE TRIGGER IF NOT EXISTS payments_are_final
        BEFORE UPDATE OF policy_id, kind, amount, currency, invoice_id, related_payment_id,
                         recorded_by, recorded_at, effective_at ON payments
        BEGIN
            SELECT RAISE(ABORT, 'Buchungen werden nur durch Gegenbuchungen korrigiert.');
        END;
    """)
    ensure_temporal(db, ("payments",))
