"""Abwehr für Kunden: Ein Verfahren gehört entweder zu einem Einspruch oder zu einem Schaden.

SQLite ändert Prüfregeln nur über neue Tabellen. Der Migrationslauf schaltet dafür die Fremdschlüssel aus und prüft sie danach.
"""
from . import v035_disputes as former
from . import v038_proceedings as proceedings
from ..temporal import ensure_temporal

REBUILDS_REFERENCED_TABLES = True
_CHANGES = {
    "proceedings": (
        ("dispute_id TEXT NOT NULL REFERENCES disputes(id)",
         "dispute_id TEXT REFERENCES disputes(id), claim_id TEXT REFERENCES claims(id), claimant TEXT, claimed_amount TEXT CHECK (CAST(claimed_amount AS REAL) > 0)"),
        ("'supervision', 'lawsuit')", "'supervision', 'lawsuit', 'defence')"),
        ("('customer', 'insurer')", "('customer', 'insurer', 'claimant')"),
        ("(kind = 'lawsuit' OR instance = 1)", """(kind IN ('lawsuit', 'defence') OR instance = 1) AND (kind = 'defence') = (claim_id IS NOT NULL)
                   AND (claim_id IS NULL) = (dispute_id IS NOT NULL) AND (claim_id IS NULL) = (claimant IS NULL) AND (claim_id IS NOT NULL OR claimed_amount IS NULL)""")),
    "proceeding_entries": (
        ("'withdrawn', 'dismissed')", "'withdrawn', 'dismissed', 'upheld', 'partly_upheld', 'acknowledged', 'repelled')"),
        ("remedy TEXT,", "amount TEXT CHECK (CAST(amount AS REAL) > 0), remedy TEXT,"),
        ("(kind = 'appeal') <=", """(kind = 'result' OR amount IS NULL) AND (outcome IS NULL OR outcome NOT IN ('upheld', 'partly_upheld', 'acknowledged') OR amount IS NOT NULL)
                   AND (kind = 'appeal') <=""")),
}
_INVOLVED = """NOT EXISTS (SELECT 1 FROM claim_items i JOIN proceedings p ON p.claim_id = i.claim_id WHERE i.id = NEW.item_id AND p.id = NEW.proceeding_id)"""


def _rebuild(db, table, changes):
    if "claimant" in former._columns(db, table) or "amount" in former._columns(db, table):
        return
    sql = db.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()[0]
    for old, new in changes:
        if sql.count(old) != 1:
            raise ValueError(f"Unerwarteter Aufbau der Tabelle {table}.")
        sql = sql.replace(old, new)
    head, body = sql.split("(", 1)
    columns = ", ".join(former._columns(db, table))
    db.execute(f"CREATE TABLE {table}_new ({body}")
    db.execute(f"INSERT INTO {table}_new ({columns}) SELECT {columns} FROM {table} ORDER BY rowid")
    db.execute(f"DROP TABLE {table}")
    db.execute(f"ALTER TABLE {table}_new RENAME TO {table}")


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name LIKE 'proceeding%'").fetchall():
        db.execute(f"DROP TRIGGER {name}")
    for table, changes in _CHANGES.items():
        _rebuild(db, table, changes)
    proceedings.apply(db)  # Verweise, Zeitangaben und Trigger der neuen Tabellen
    db.execute("DROP TRIGGER proceedings_are_final")  # Der Name der geschädigten Person muss sich löschen lassen.
    former._finalize(db, "proceedings", proceedings._PERSONAL["proceedings"] | {"claimant"}, "Proceeding record is final")
    db.execute("""
        CREATE TABLE IF NOT EXISTS proceeding_claim_items (
            id INTEGER PRIMARY KEY, proceeding_id TEXT NOT NULL REFERENCES proceedings(id), item_id INTEGER NOT NULL REFERENCES claim_items(id),
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, UNIQUE (proceeding_id, item_id))
    """)
    db.execute("CREATE INDEX IF NOT EXISTS proceedings_claim ON proceedings(claim_id)")
    db.execute("CREATE INDEX IF NOT EXISTS proceeding_claim_items_item ON proceeding_claim_items(item_id)")
    ensure_temporal(db, ("proceeding_claim_items",))
    former._finalize(db, "proceeding_claim_items", {"recorded_by"}, "Proceeding record is final")
    db.execute("""CREATE TRIGGER IF NOT EXISTS proceeding_claim_items_stay BEFORE DELETE ON proceeding_claim_items
        BEGIN SELECT RAISE(ABORT, 'Proceeding record is final'); END""")
    db.execute(f"""CREATE TRIGGER IF NOT EXISTS proceeding_claim_items_claim BEFORE INSERT ON proceeding_claim_items WHEN {_INVOLVED}
        BEGIN SELECT RAISE(ABORT, 'Item belongs to another claim'); END""")
