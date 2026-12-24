"""Datenschutzersuchen, Einschränkungen, Löschsperren und Löschläufe."""
from ..temporal import ensure_temporal

TABLES = ("customer_privacy_requests", "customer_privacy_measures", "customer_privacy_measure_endings", "erasure_runs",
          "erasure_run_decisions", "erasure_items", "erasure_results")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS customer_privacy_requests (
            id INTEGER PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
            kind TEXT NOT NULL CHECK (kind IN ('disclosure', 'erasure')), outcome TEXT NOT NULL, ruleset TEXT NOT NULL,
            reason TEXT NOT NULL, details TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL,
            effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS customer_privacy_requests_customer ON customer_privacy_requests(customer_id);
        CREATE TABLE IF NOT EXISTS customer_privacy_measures (
            id INTEGER PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
            kind TEXT NOT NULL CHECK (kind IN ('restriction', 'hold')), reason TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS customer_privacy_measures_customer ON customer_privacy_measures(customer_id, kind);
        CREATE TABLE IF NOT EXISTS customer_privacy_measure_endings (
            id INTEGER PRIMARY KEY, measure_id INTEGER NOT NULL UNIQUE REFERENCES customer_privacy_measures(id),
            reason TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS erasure_runs (
            id INTEGER PRIMARY KEY, ruleset TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL,
            effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS erasure_run_decisions (
            id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL UNIQUE REFERENCES erasure_runs(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('approved', 'rejected')), reason TEXT,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS erasure_items (
            id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES erasure_runs(id),
            kind TEXT NOT NULL CHECK (kind IN ('calculations', 'security', 'backup', 'contract', 'billing', 'application', 'customer')),
            customer_id TEXT REFERENCES customers(id), policy_id TEXT REFERENCES issued_policies(id),
            application_id TEXT REFERENCES applications(id), file_name TEXT, expected INTEGER,
            trigger_at TEXT, erasable_from TEXT, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS erasure_items_run ON erasure_items(run_id);
        CREATE INDEX IF NOT EXISTS erasure_items_customer ON erasure_items(customer_id, kind);
        CREATE INDEX IF NOT EXISTS erasure_items_application ON erasure_items(application_id);
        CREATE TABLE IF NOT EXISTS erasure_results (
            id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL UNIQUE REFERENCES erasure_items(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('erased', 'skipped')), reason TEXT, affected INTEGER NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
    """)
    ensure_temporal(db, TABLES)
