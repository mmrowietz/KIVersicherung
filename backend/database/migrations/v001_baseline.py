"""Ausgangsschema. Alle Schritte sind wiederholbar und übernehmen Altbestände."""
from ...modules.customers import identity
from ...modules.customers import repository as customers
from ...modules.policies import endorsements
from .. import application_calculations as calculations
from ..intervals import project_intervals
from ..temporal import ensure_temporal


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS policy_snapshots (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL, recorded_at TEXT NOT NULL,
            snapshot TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS domain_events (
            id TEXT PRIMARY KEY, snapshot_id INTEGER NOT NULL REFERENCES policy_snapshots(id),
            policy_id TEXT NOT NULL, kind TEXT NOT NULL, origin TEXT NOT NULL,
            occurred_at TEXT NOT NULL, recorded_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS event_outbox (
            event_id TEXT PRIMARY KEY REFERENCES domain_events(id), processed_at TEXT
        );
        CREATE TABLE IF NOT EXISTS action_decisions (
            id INTEGER PRIMARY KEY, event_id TEXT NOT NULL UNIQUE REFERENCES domain_events(id),
            action TEXT NOT NULL, outcome TEXT NOT NULL, reason TEXT NOT NULL,
            ruleset TEXT NOT NULL, decided_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS event_outbox_history (
            id INTEGER PRIMARY KEY, event_id TEXT NOT NULL REFERENCES event_outbox(event_id),
            processed_at TEXT, technical_valid_from TEXT, technical_valid_to TEXT,
            business_valid_from TEXT, business_valid_to TEXT
        );
    """)
    ensure_temporal(db, ("policy_snapshots", "domain_events", "event_outbox_history",
                         "event_outbox", "action_decisions"))
    db.commit()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS customers (
            id TEXT PRIMARY KEY, identity_key TEXT NOT NULL UNIQUE,
            first_name TEXT NOT NULL, last_name TEXT NOT NULL, street TEXT NOT NULL,
            house_number TEXT NOT NULL, postal_code TEXT NOT NULL, city TEXT NOT NULL,
            email TEXT NOT NULL, recorded_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS applications (
            id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS issued_policies (
            id TEXT PRIMARY KEY, application_id TEXT NOT NULL UNIQUE REFERENCES applications(id)
        );
        CREATE TABLE IF NOT EXISTS policy_versions (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            change_key TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            snapshot TEXT NOT NULL, operation TEXT NOT NULL DEFAULT 'upsert'
        );
        CREATE INDEX IF NOT EXISTS policy_versions_history
        ON policy_versions(policy_id, change_key, recorded_at, id);
        CREATE TABLE IF NOT EXISTS policy_time_intervals (
            id INTEGER PRIMARY KEY,
            policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            version_id INTEGER NOT NULL REFERENCES policy_versions(id),
            technical_valid_from TEXT NOT NULL, technical_valid_to TEXT,
            business_valid_from TEXT NOT NULL, business_valid_to TEXT
        );
        CREATE INDEX IF NOT EXISTS policy_time_intervals_lookup
        ON policy_time_intervals(policy_id, technical_valid_from, business_valid_from);
        CREATE TABLE IF NOT EXISTS application_decisions (
            id INTEGER PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, outcome TEXT NOT NULL,
            reason TEXT NOT NULL, ruleset TEXT NOT NULL, maximum INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS customer_assignments (
            id INTEGER PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
            customer_id TEXT NOT NULL REFERENCES customers(id), recorded_at TEXT NOT NULL,
            effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS termination_requests (
            id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
            policy_id TEXT REFERENCES issued_policies(id), kind TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, deadline TEXT NOT NULL,
            ruleset TEXT NOT NULL, outcome TEXT NOT NULL, reason TEXT NOT NULL, request_reason TEXT NOT NULL
        );
    """)
    additions = {
        "applications": {"customer_id": "TEXT REFERENCES customers(id)", "line_id": "TEXT", "effective_until": "TEXT"},
        "issued_policies": {"customer_id": "TEXT REFERENCES customers(id)"},
        "application_decisions": {"details": "TEXT"},
        "termination_requests": {"reason_code": "TEXT", "reason_catalog_version": "TEXT",
                                 "line_reason_catalog_version": "TEXT"},
    }
    decision_migration = False
    for table, fields in additions.items():
        existing = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
        for field, definition in fields.items():
            if field not in existing:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {field} {definition}")
                decision_migration |= table == "application_decisions" and field == "details"
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS issued_policy_requires_customer
        BEFORE INSERT ON issued_policies WHEN NEW.customer_id IS NULL
        BEGIN SELECT RAISE(ABORT, 'Customer required for new policy'); END
    """)
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS issued_policy_keeps_customer
        BEFORE UPDATE OF customer_id ON issued_policies WHEN NEW.customer_id IS NULL
        BEGIN SELECT RAISE(ABORT, 'Customer required for policy'); END
    """)
    # Bestehende lokale Datenbanken enthalten ausschließlich Änderungen ohne Rücknahme.
    if "operation" not in {row["name"] for row in db.execute("PRAGMA table_info(policy_versions)")}:
        with db:
            db.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(policy_versions)")}
            if "operation" not in columns:
                db.execute("ALTER TABLE policy_versions ADD COLUMN operation TEXT NOT NULL DEFAULT 'upsert'")
    customers.migrate_identity(db)
    calculations.create_table(db)
    ensure_temporal(db, ("customers", "applications", "application_calculations", "issued_policies", "policy_versions",
                         "application_decisions", "customer_assignments"))
    calculations.migrate_legacy(db)
    if decision_migration:
        db.execute("""
            UPDATE application_decisions AS d SET technical_valid_to = (
                SELECT n.technical_valid_from FROM application_decisions n
                WHERE n.application_id = d.application_id AND n.id > d.id ORDER BY n.id LIMIT 1
            ) WHERE technical_valid_to IS NULL
        """)
    db.commit()
    identity.initialize(db)
    ensure_temporal(db, ("termination_requests",))
    db.commit()
    endorsements.initialize(db)
    # Projektionen für vor der Erweiterung gespeicherte Verträge nachziehen.
    missing = db.execute("""
        SELECT DISTINCT v.policy_id FROM policy_versions v
        WHERE NOT EXISTS (SELECT 1 FROM policy_time_intervals i WHERE i.policy_id = v.policy_id)
    """).fetchall()
    if missing:
        with db:
            db.execute("BEGIN IMMEDIATE")
            for row in missing:
                versions = db.execute("SELECT * FROM policy_versions WHERE policy_id = ? ORDER BY recorded_at, id",
                                      (row["policy_id"],)).fetchall()
                db.executemany("""
                    INSERT INTO policy_time_intervals
                    (policy_id, version_id, technical_valid_from, technical_valid_to, business_valid_from, business_valid_to)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, [(row["policy_id"], i["version_id"], i["technical_valid_from"], i["technical_valid_to"],
                       i["business_valid_from"], i["business_valid_to"]) for i in project_intervals(versions)])
