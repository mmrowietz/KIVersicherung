"""Rechnungen und Dokumente."""
from ..temporal import ensure_temporal


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS invoices (
            id TEXT PRIMARY KEY, number TEXT NOT NULL UNIQUE,
            policy_id TEXT NOT NULL REFERENCES issued_policies(id), kind TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, due_date TEXT NOT NULL,
            period_from TEXT NOT NULL, period_to TEXT NOT NULL, amount TEXT NOT NULL, currency TEXT NOT NULL,
            calculation_id INTEGER REFERENCES application_calculations(id),
            related_invoice_id TEXT UNIQUE REFERENCES invoices(id)
        );
        CREATE INDEX IF NOT EXISTS invoices_policy ON invoices(policy_id);
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            invoice_id TEXT REFERENCES invoices(id), kind TEXT NOT NULL, title TEXT NOT NULL,
            content TEXT NOT NULL, sha256 TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS documents_policy ON documents(policy_id);
    """)
    ensure_temporal(db, ("invoices", "documents"))
