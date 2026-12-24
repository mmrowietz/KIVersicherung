"""Mahnverfahren, Mahnstufen und Mahnsperren. Beginn und Ende sind getrennte, unveränderliche Zeilen."""
from ..temporal import ensure_temporal

TABLES = ("dunning_cases", "dunning_case_items", "dunning_notices", "dunning_closures",
          "dunning_holds", "dunning_hold_releases")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS dunning_cases (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS dunning_cases_policy ON dunning_cases(policy_id);
        CREATE TABLE IF NOT EXISTS dunning_case_items (
            id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES dunning_cases(id),
            invoice_id TEXT REFERENCES invoices(id), payment_id TEXT REFERENCES payments(id),
            amount TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((invoice_id IS NULL) <> (payment_id IS NULL))
        );
        CREATE INDEX IF NOT EXISTS dunning_case_items_case ON dunning_case_items(case_id);
        CREATE TABLE IF NOT EXISTS dunning_notices (
            id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES dunning_cases(id),
            stage INTEGER NOT NULL, amount TEXT NOT NULL, currency TEXT NOT NULL, deadline TEXT NOT NULL,
            document_id TEXT NOT NULL REFERENCES documents(id),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, UNIQUE (case_id, stage)
        );
        CREATE TABLE IF NOT EXISTS dunning_closures (
            id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL UNIQUE REFERENCES dunning_cases(id),
            reason TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS dunning_holds (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            reason TEXT NOT NULL, last_day TEXT, recorded_by TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS dunning_holds_policy ON dunning_holds(policy_id);
        CREATE TABLE IF NOT EXISTS dunning_hold_releases (
            id INTEGER PRIMARY KEY, hold_id INTEGER NOT NULL UNIQUE REFERENCES dunning_holds(id),
            reason TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
    """)
    ensure_temporal(db, TABLES)
