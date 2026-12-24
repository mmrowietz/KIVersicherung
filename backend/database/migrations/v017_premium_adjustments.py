"""Beitragsanpassungen im Bestand mit Vorschau, Freigabe und Ergebnis je Vertrag."""
from ..temporal import ensure_temporal

TABLES = ("premium_adjustments", "premium_adjustment_items", "premium_adjustment_decisions", "policy_premium_adjustments")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS premium_adjustments (
            id INTEGER PRIMARY KEY, product_id TEXT NOT NULL, product_version TEXT NOT NULL, percent TEXT NOT NULL,
            ruleset TEXT NOT NULL, reason TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL,
            effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS premium_adjustment_items (
            id INTEGER PRIMARY KEY, adjustment_id INTEGER NOT NULL REFERENCES premium_adjustments(id),
            policy_id TEXT NOT NULL REFERENCES issued_policies(id), previous_premium TEXT NOT NULL, premium TEXT NOT NULL,
            currency TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            UNIQUE (adjustment_id, policy_id)
        );
        CREATE INDEX IF NOT EXISTS premium_adjustment_items_policy ON premium_adjustment_items(policy_id);
        CREATE INDEX IF NOT EXISTS premium_adjustment_items_day ON premium_adjustment_items(effective_at);
        CREATE TABLE IF NOT EXISTS premium_adjustment_decisions (
            id INTEGER PRIMARY KEY, adjustment_id INTEGER NOT NULL UNIQUE REFERENCES premium_adjustments(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('approved', 'rejected')), reason TEXT,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
    """)
    if "adjustment_id" not in {row[1] for row in db.execute("PRAGMA table_info(policy_changes)")}:
        db.execute("ALTER TABLE policy_changes ADD COLUMN adjustment_id INTEGER REFERENCES premium_adjustments(id)")
    if "adjustment_factor" not in {row[1] for row in db.execute("PRAGMA table_info(policy_premium_calculations)")}:
        db.execute("ALTER TABLE policy_premium_calculations ADD COLUMN adjustment_factor TEXT")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS policy_premium_adjustments (
            id INTEGER PRIMARY KEY, adjustment_id INTEGER NOT NULL REFERENCES premium_adjustments(id),
            policy_id TEXT NOT NULL REFERENCES issued_policies(id), customer_id TEXT NOT NULL REFERENCES customers(id),
            change_id TEXT UNIQUE REFERENCES policy_changes(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('adjusted', 'skipped')), decision_reason TEXT NOT NULL,
            previous_premium TEXT, premium TEXT, currency TEXT, terminable_until TEXT, ruleset TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            UNIQUE (adjustment_id, policy_id),
            CHECK ((outcome = 'adjusted') = (change_id IS NOT NULL) AND (outcome = 'adjusted') = (premium IS NOT NULL)
                   AND (outcome = 'adjusted') = (previous_premium IS NOT NULL)
                   AND (outcome = 'adjusted' OR terminable_until IS NULL))
        );
        CREATE INDEX IF NOT EXISTS policy_premium_adjustments_policy ON policy_premium_adjustments(policy_id);
        CREATE UNIQUE INDEX IF NOT EXISTS policy_changes_one_adjustment ON policy_changes(policy_id, effective_at)
            WHERE kind = 'adjustment';
        CREATE TRIGGER IF NOT EXISTS adjustment_is_final BEFORE UPDATE OF product_id, product_version, percent, effective_at
        ON premium_adjustments
        BEGIN SELECT RAISE(ABORT, 'Premium adjustment is final'); END;
        CREATE TRIGGER IF NOT EXISTS adjustment_needs_second_person BEFORE INSERT ON premium_adjustment_decisions
        WHEN NEW.outcome = 'approved' AND NEW.recorded_by = (
            SELECT recorded_by FROM premium_adjustments WHERE id = NEW.adjustment_id)
        BEGIN SELECT RAISE(ABORT, 'Approval requires a second person'); END;
        CREATE TRIGGER IF NOT EXISTS adjustment_change_needs_approval BEFORE INSERT ON policy_changes
        WHEN (NEW.kind = 'adjustment') <> (NEW.adjustment_id IS NOT NULL) OR (NEW.kind = 'adjustment' AND NOT EXISTS (
            SELECT 1 FROM premium_adjustment_decisions WHERE adjustment_id = NEW.adjustment_id AND outcome = 'approved'))
        BEGIN SELECT RAISE(ABORT, 'Premium adjustment requires approval'); END;
        CREATE TRIGGER IF NOT EXISTS adjustment_change_is_final BEFORE UPDATE OF adjustment_id ON policy_changes
        WHEN NEW.adjustment_id IS NOT OLD.adjustment_id
        BEGIN SELECT RAISE(ABORT, 'Premium adjustment is final'); END;
    """)
    ensure_temporal(db, TABLES)
