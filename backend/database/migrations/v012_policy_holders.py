"""Versicherungsnehmerwechsel. Abrechnung und Unterlagen gehören ausdrücklich einem Kunden."""
from ..temporal import ensure_temporal

OWNED = ("invoices", "payments", "documents", "dunning_cases")


def _column(db, table):
    if "customer_id" in {row[1] for row in db.execute(f"PRAGMA table_info({table})")}:
        return False
    db.execute(f"ALTER TABLE {table} ADD COLUMN customer_id TEXT REFERENCES customers(id)")
    return True


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS policy_holder_requests (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            previous_customer_id TEXT NOT NULL REFERENCES customers(id),
            customer_id TEXT NOT NULL REFERENCES customers(id), change_id TEXT UNIQUE REFERENCES policy_changes(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('accepted', 'rejected')), decision_reason TEXT NOT NULL,
            ruleset TEXT NOT NULL, details TEXT NOT NULL, reason TEXT NOT NULL, recorded_by TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((outcome = 'accepted') = (change_id IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS policy_holder_requests_policy ON policy_holder_requests(policy_id);
    """)
    _column(db, "policy_changes")
    for table in OWNED:
        _column(db, table)
        # Vor dieser Migration gab es keinen Wechsel, der Kunde der Police ist daher eindeutig.
        db.execute(f"""UPDATE {table} SET customer_id = (SELECT customer_id FROM issued_policies p WHERE p.id = {table}.policy_id)
                       WHERE customer_id IS NULL""")
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS {table}_need_customer BEFORE INSERT ON {table}
            WHEN NOT EXISTS (SELECT 1 FROM customers WHERE id = NEW.customer_id)
            BEGIN SELECT RAISE(ABORT, 'Record requires an existing customer'); END
        """)
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS {table}_keep_customer BEFORE UPDATE OF customer_id ON {table}
            WHEN NEW.customer_id IS NOT OLD.customer_id AND OLD.customer_id IS NOT NULL
            BEGIN SELECT RAISE(ABORT, 'Record keeps its customer'); END
        """)
    db.executescript("""
        CREATE TRIGGER IF NOT EXISTS holder_change_needs_customer BEFORE INSERT ON policy_changes
        WHEN (NEW.kind = 'holder') <> (NEW.customer_id IS NOT NULL)
          OR (NEW.kind = 'holder' AND NOT EXISTS (SELECT 1 FROM customers WHERE id = NEW.customer_id))
        BEGIN SELECT RAISE(ABORT, 'Holder change requires an existing customer'); END;
        CREATE TRIGGER IF NOT EXISTS holder_change_keeps_customer BEFORE UPDATE OF customer_id ON policy_changes
        WHEN NEW.customer_id IS NOT OLD.customer_id
        BEGIN SELECT RAISE(ABORT, 'Holder change is final'); END;
        CREATE TRIGGER IF NOT EXISTS holder_customer_cannot_be_deleted BEFORE DELETE ON customers
        WHEN EXISTS (SELECT 1 FROM policy_changes WHERE customer_id = OLD.id)
        BEGIN SELECT RAISE(ABORT, 'Customer has contracts'); END;
        CREATE INDEX IF NOT EXISTS policy_changes_customer ON policy_changes(customer_id) WHERE customer_id IS NOT NULL;
        CREATE INDEX IF NOT EXISTS policy_changes_policy ON policy_changes(policy_id);
    """)
    # Im selben Versicherungsjahr kann jetzt je Kunde eine Beitragsrechnung bestehen.
    db.execute("DROP INDEX IF EXISTS invoices_one_premium_per_period")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS invoices_one_premium_per_holder
                  ON invoices(policy_id, customer_id, period_from) WHERE kind = 'premium'""")
    ensure_temporal(db, ("policy_holder_requests",))
