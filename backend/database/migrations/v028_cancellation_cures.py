"""Betrag, dessen rechtzeitige Zahlung eine Kündigung wegen Zahlungsverzugs unwirksam macht, und das Ergebnis der Zahlung."""
from ..temporal import ensure_temporal

TABLES = ("cancellation_cures", "cancellation_cure_results")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS cancellation_cures (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            customer_id TEXT NOT NULL REFERENCES customers(id),
            request_id TEXT NOT NULL UNIQUE REFERENCES change_reviews(request_id),
            document_id TEXT NOT NULL REFERENCES documents(id), amount TEXT NOT NULL, currency TEXT NOT NULL,
            ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS cancellation_cures_policy ON cancellation_cures(policy_id);
        CREATE TABLE IF NOT EXISTS cancellation_cure_results (
            id INTEGER PRIMARY KEY, cure_id INTEGER NOT NULL REFERENCES cancellation_cures(id),
            payment_id TEXT NOT NULL UNIQUE REFERENCES payments(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('reinstated', 'blocked')), reason TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE UNIQUE INDEX IF NOT EXISTS cancellation_cure_results_once ON cancellation_cure_results(cure_id) WHERE outcome = 'reinstated';
        CREATE TRIGGER IF NOT EXISTS cancellation_cure_is_final BEFORE UPDATE OF policy_id, customer_id, request_id, document_id,
            amount, currency, ruleset, recorded_at, effective_at ON cancellation_cures
        BEGIN SELECT RAISE(ABORT, 'Cure terms are final'); END;
        CREATE TRIGGER IF NOT EXISTS cancellation_cure_result_is_final BEFORE UPDATE OF cure_id, payment_id, outcome, reason,
            recorded_at, effective_at ON cancellation_cure_results
        BEGIN SELECT RAISE(ABORT, 'Cure result is final'); END;
    """)
    db.execute("""INSERT OR IGNORE INTO change_types (code, label, category, recorded_at, effective_at)
        VALUES ('payment_default_cure', 'Unwirksame Kündigung nach Zahlung', 'reversal',
                strftime('%Y-%m-%dT%H:%M:%f', 'now') || '000+00:00', '2026-01-01')""")
    ensure_temporal(db, TABLES)
