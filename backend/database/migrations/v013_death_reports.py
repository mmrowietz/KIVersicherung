"""Todesfallmeldungen mit Folgen je Vertrag und Rücknahme einzelner Vertragsänderungen."""
from ..temporal import ensure_temporal

TABLES = ("customer_death_reports", "customer_death_retractions", "customer_death_contracts",
          "customer_death_measures", "policy_change_withdrawals")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS customer_death_reports (
            id INTEGER PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id), date_of_death TEXT NOT NULL,
            evidence TEXT NOT NULL, contact_first_name TEXT NOT NULL, contact_last_name TEXT NOT NULL,
            contact_street TEXT NOT NULL, contact_house_number TEXT NOT NULL, contact_postal_code TEXT NOT NULL,
            contact_city TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS customer_death_reports_customer ON customer_death_reports(customer_id);
        CREATE TABLE IF NOT EXISTS customer_death_retractions (
            id INTEGER PRIMARY KEY, report_id INTEGER NOT NULL UNIQUE REFERENCES customer_death_reports(id),
            reason TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS customer_death_contracts (
            id INTEGER PRIMARY KEY, report_id INTEGER NOT NULL REFERENCES customer_death_reports(id),
            policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('ended', 'transferred', 'closed')), ruleset TEXT NOT NULL,
            previous_version_id INTEGER REFERENCES policy_versions(id), change_id TEXT REFERENCES policy_changes(id),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            UNIQUE (report_id, policy_id), CHECK ((outcome = 'transferred') = (change_id IS NOT NULL))
        );
        CREATE TABLE IF NOT EXISTS customer_death_measures (
            id INTEGER PRIMARY KEY, report_id INTEGER NOT NULL REFERENCES customer_death_reports(id),
            measure TEXT NOT NULL CHECK (measure IN ('dunning', 'mandate', 'portal')),
            policy_id TEXT REFERENCES issued_policies(id), recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((measure = 'portal') = (policy_id IS NULL))
        );
        CREATE INDEX IF NOT EXISTS customer_death_measures_report ON customer_death_measures(report_id, measure);
        CREATE TABLE IF NOT EXISTS policy_change_withdrawals (
            change_id TEXT PRIMARY KEY REFERENCES policy_changes(id), reason TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
    """)
    ensure_temporal(db, TABLES)
