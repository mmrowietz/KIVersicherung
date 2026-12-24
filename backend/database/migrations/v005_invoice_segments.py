"""Berechnungsgrundlage von Nachbelastungen und Gutschriften."""
from ..temporal import ensure_temporal


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS invoice_segments (
            id INTEGER PRIMARY KEY, invoice_id TEXT NOT NULL REFERENCES invoices(id),
            version_id INTEGER NOT NULL REFERENCES policy_versions(id), recorded_at TEXT NOT NULL,
            period_from TEXT NOT NULL, period_to TEXT NOT NULL,
            annual_premium TEXT NOT NULL, amount TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS invoice_segments_invoice ON invoice_segments(invoice_id);
    """)
    ensure_temporal(db, ("invoice_segments",))
