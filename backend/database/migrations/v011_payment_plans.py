"""Zahlweise, Raten und Lastschriftmandate. Bestehende Verträge zahlen weiter jährlich."""
from ..temporal import ensure_temporal

ADDITIONS = {
    "applications": {"payment_frequency": "TEXT NOT NULL DEFAULT 'yearly'"},
    "invoices": {"payment_frequency": "TEXT", "surcharge_percent": "TEXT", "payment_ruleset": "TEXT"},
    "dunning_case_items": {"installment_id": "TEXT REFERENCES invoice_installments(id)"},
}


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS payment_frequencies (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            frequency TEXT NOT NULL CHECK (frequency IN ('yearly', 'quarterly', 'monthly')),
            surcharge_percent TEXT NOT NULL, ruleset TEXT NOT NULL, reason TEXT, recorded_by TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS payment_frequencies_policy ON payment_frequencies(policy_id, effective_at);
        CREATE TABLE IF NOT EXISTS invoice_installments (
            id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL REFERENCES invoices(id), position INTEGER NOT NULL,
            due_date TEXT NOT NULL, amount TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            UNIQUE (invoice_id, position)
        );
        CREATE TABLE IF NOT EXISTS sepa_mandates (
            id TEXT PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            customer_id TEXT NOT NULL REFERENCES customers(id), reference TEXT NOT NULL UNIQUE,
            account_holder TEXT NOT NULL, iban TEXT NOT NULL, recorded_by TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS sepa_mandates_policy ON sepa_mandates(policy_id);
        CREATE TABLE IF NOT EXISTS sepa_mandate_endings (
            id INTEGER PRIMARY KEY, mandate_id TEXT NOT NULL UNIQUE REFERENCES sepa_mandates(id),
            kind TEXT NOT NULL CHECK (kind IN ('replaced', 'revoked')), reason TEXT, recorded_by TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
    """)
    for table, columns in ADDITIONS.items():
        existing = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
        for name, definition in columns.items():
            if name not in existing:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
    ensure_temporal(db, ("payment_frequencies", "invoice_installments", "sepa_mandates", "sepa_mandate_endings"))
