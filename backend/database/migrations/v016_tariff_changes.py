"""Tarifwechsel als Vertragsänderung und jede Anfrage dazu."""
from ..temporal import ensure_temporal


def apply(db):
    if "tariff_version" not in {row[1] for row in db.execute("PRAGMA table_info(policy_changes)")}:
        db.execute("ALTER TABLE policy_changes ADD COLUMN tariff_version TEXT")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS policy_tariff_requests (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            customer_id TEXT NOT NULL REFERENCES customers(id), change_id TEXT UNIQUE REFERENCES policy_changes(id),
            product_id TEXT NOT NULL, previous_version TEXT NOT NULL, tariff_version TEXT NOT NULL,
            previous_premium TEXT NOT NULL, premium TEXT, currency TEXT NOT NULL,
            outcome TEXT NOT NULL CHECK (outcome IN ('accepted', 'rejected')), decision_reason TEXT NOT NULL,
            ruleset TEXT NOT NULL, acceptance_ruleset TEXT NOT NULL, details TEXT NOT NULL, reason TEXT,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((outcome = 'accepted') = (change_id IS NOT NULL) AND (outcome = 'rejected' OR premium IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS policy_tariff_requests_policy ON policy_tariff_requests(policy_id);
        CREATE TRIGGER IF NOT EXISTS tariff_change_needs_version BEFORE INSERT ON policy_changes
        WHEN (NEW.kind = 'tariff') <> (NEW.tariff_version IS NOT NULL)
        BEGIN SELECT RAISE(ABORT, 'Tariff change requires a product version'); END;
        CREATE TRIGGER IF NOT EXISTS tariff_change_keeps_version BEFORE UPDATE OF tariff_version ON policy_changes
        WHEN NEW.tariff_version IS NOT OLD.tariff_version
        BEGIN SELECT RAISE(ABORT, 'Tariff change is final'); END;
    """)
    ensure_temporal(db, ("policy_tariff_requests",))
