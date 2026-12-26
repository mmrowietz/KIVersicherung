"""Eigene Klagen und Mahnbescheide: Vorschlag, Freigabe und das Verfahren dazu. Rückforderungen lassen sich erlassen.

Ein Verfahren gehört jetzt zu einem Einspruch, einem Schaden oder einer Forderungssache. Die Datenbank prüft selbst, dass eine zweite
Person freigibt und dass ohne Freigabe kein Verfahren beginnt.
"""
from . import v035_disputes as former
from . import v038_proceedings as proceedings
from . import v039_defences as defences
from ..temporal import ensure_temporal

REBUILDS_REFERENCED_TABLES = True
_PERSONAL = {"recoveries": {"reason", "recorded_by"}, "recovery_items": set(), "recovery_decisions": {"reason", "recorded_by"},
             "proceeding_recovery_items": {"recorded_by"}}
TABLES = tuple(_PERSONAL)
_OWN = "('payment_order', 'recovery')"
_CHANGES = {
    "proceedings": ("recovery_id", (
        ("claim_id TEXT REFERENCES claims(id),", "claim_id TEXT REFERENCES claims(id), recovery_id TEXT REFERENCES recoveries(id), venue TEXT, residence TEXT,"),
        ("'lawsuit', 'defence'))", "'lawsuit', 'defence', 'payment_order', 'recovery'))"),
        # Nach einem Mahnbescheid beginnt die Klage in der ersten Instanz.
        ("(instance = 1) = (previous_id IS NULL)", "(previous_id IS NOT NULL OR instance = 1) AND (previous_id IS NULL OR instance > 1 OR kind = 'recovery')"),
        ("(kind IN ('lawsuit', 'defence') OR instance = 1)", "(kind IN ('lawsuit', 'defence', 'recovery') OR instance = 1)"),
        ("(claim_id IS NULL) = (dispute_id IS NOT NULL)",
         f"""(kind IN {_OWN}) = (recovery_id IS NOT NULL) AND (claim_id IS NOT NULL) + (dispute_id IS NOT NULL) + (recovery_id IS NOT NULL) = 1
                   AND (recovery_id IS NULL) = (venue IS NULL) AND (recovery_id IS NULL) = (residence IS NULL) AND (recovery_id IS NULL OR claimed_amount IS NOT NULL)"""),
        ("(claim_id IS NOT NULL OR claimed_amount IS NULL)", "(dispute_id IS NULL OR claimed_amount IS NULL)"))),
    "proceeding_entries": ("'satisfied'", (
        ("'acknowledged', 'repelled')", "'acknowledged', 'repelled', 'objected', 'satisfied')"),)),
}
_PROPOSER = "SELECT recorded_by FROM recoveries WHERE id = NEW.recovery_id"
_DECIDERS = """SELECT d.recorded_by FROM recovery_items i JOIN claim_decisions d ON d.id = (
        SELECT MAX(x.id) FROM claim_decisions x WHERE x.assessment_id = (SELECT MAX(id) FROM claim_item_assessments WHERE item_id = i.claim_item_id))
    WHERE i.recovery_id = NEW.recovery_id"""
_CLOSED = "EXISTS (SELECT 1 FROM recovery_decisions WHERE recovery_id = NEW.recovery_id AND outcome <> 'approved')"
_CHECKS = (
    ("recovery_decisions", "second_person", f"NEW.outcome = 'approved' AND (NEW.recorded_by IN ({_PROPOSER}) OR NEW.recorded_by IN ({_DECIDERS}))", "Recovery needs a second person"),
    ("recovery_decisions", "closed", f"{_CLOSED} OR EXISTS (SELECT 1 FROM proceedings WHERE recovery_id = NEW.recovery_id)", "Recovery is closed"),
    ("proceedings", "approved", f"""NEW.recovery_id IS NOT NULL AND ({_CLOSED}
        OR NOT EXISTS (SELECT 1 FROM recovery_decisions WHERE recovery_id = NEW.recovery_id AND outcome = 'approved'))""", "Recovery needs approval"),
    ("proceeding_recovery_items", "recovery", """NOT EXISTS (SELECT 1 FROM recovery_items i JOIN proceedings p ON p.recovery_id = i.recovery_id
        WHERE i.id = NEW.item_id AND p.id = NEW.proceeding_id AND CAST(NEW.amount AS REAL) <= CAST(i.amount AS REAL))""", "Amount was not approved"),
)


def _rebuild(db, table, mark, changes):
    sql = db.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()[0]
    if mark in sql:
        return
    for old, new in changes:
        if sql.count(old) != 1:
            raise ValueError(f"Unerwarteter Aufbau der Tabelle {table}.")
        sql = sql.replace(old, new)
    columns = ", ".join(former._columns(db, table))
    db.execute(f"CREATE TABLE {table}_new ({sql.split('(', 1)[1]}")
    db.execute(f"INSERT INTO {table}_new ({columns}) SELECT {columns} FROM {table} ORDER BY rowid")
    db.execute(f"DROP TABLE {table}")
    db.execute(f"ALTER TABLE {table}_new RENAME TO {table}")


def _tables(db):
    times = "recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
    person = f"recorded_by TEXT NOT NULL, {times}"
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS recoveries (
            id TEXT PRIMARY KEY, number TEXT NOT NULL UNIQUE, customer_id TEXT NOT NULL REFERENCES customers(id),
            policy_id TEXT NOT NULL REFERENCES issued_policies(id), claim_id TEXT REFERENCES claims(id),
            route TEXT NOT NULL CHECK (route IN {_OWN}), reason TEXT NOT NULL, previous_id TEXT REFERENCES proceedings(id), ruleset TEXT NOT NULL, {person},
            CHECK (previous_id IS NULL OR route = 'recovery'))
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS recovery_items (
            id INTEGER PRIMARY KEY, recovery_id TEXT NOT NULL REFERENCES recoveries(id), position INTEGER NOT NULL,
            invoice_id TEXT REFERENCES invoices(id), installment_id TEXT REFERENCES invoice_installments(id), claim_item_id INTEGER REFERENCES claim_items(id), label TEXT NOT NULL,
            due_date TEXT NOT NULL, amount TEXT NOT NULL CHECK (CAST(amount AS REAL) > 0), currency TEXT NOT NULL, {times}, UNIQUE (recovery_id, position),
            CHECK ((invoice_id IS NULL) = (claim_item_id IS NOT NULL) AND (installment_id IS NULL OR invoice_id IS NOT NULL)))
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS recovery_decisions (
            id INTEGER PRIMARY KEY, recovery_id TEXT NOT NULL REFERENCES recoveries(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('approved', 'rejected', 'withdrawn', 'lapsed')), reason TEXT, {person}, UNIQUE (recovery_id, outcome),
            CHECK (outcome = 'approved' OR reason IS NOT NULL))
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS proceeding_recovery_items (
            id INTEGER PRIMARY KEY, proceeding_id TEXT NOT NULL REFERENCES proceedings(id), item_id INTEGER NOT NULL REFERENCES recovery_items(id),
            amount TEXT NOT NULL CHECK (CAST(amount AS REAL) > 0), {person}, UNIQUE (proceeding_id, item_id))
    """)
    db.execute("CREATE INDEX IF NOT EXISTS recoveries_policy ON recoveries(policy_id)")


def _waivable_reclaims(db):
    if "kind" not in former._columns(db, "claim_repayments"):
        db.execute("ALTER TABLE claim_repayments ADD COLUMN kind TEXT NOT NULL DEFAULT 'payment' CHECK (kind IN ('payment', 'waiver'))")
    db.execute("""CREATE TRIGGER IF NOT EXISTS claim_repayment_kind_is_final BEFORE UPDATE OF kind ON claim_repayments
        BEGIN SELECT RAISE(ABORT, 'Claim repayment is final'); END""")


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    _tables(db)
    _waivable_reclaims(db)
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND (tbl_name LIKE 'proceeding%' OR tbl_name LIKE 'recover%')").fetchall():
        db.execute(f"DROP TRIGGER {name}")
    for table, (mark, changes) in _CHANGES.items():
        _rebuild(db, table, mark, changes)
    defences.apply(db)  # Verweise, Zeitangaben und Trigger der neuen Tabellen
    db.execute("DROP TRIGGER proceedings_are_final")  # Gericht am Wohnsitz und Wohnsitz müssen sich löschen lassen.
    former._finalize(db, "proceedings", proceedings._PERSONAL["proceedings"] | {"claimant", "venue", "residence"}, "Proceeding record is final")
    db.execute("CREATE INDEX IF NOT EXISTS proceedings_recovery ON proceedings(recovery_id)")
    ensure_temporal(db, TABLES)
    for table, personal in _PERSONAL.items():
        former._finalize(db, table, personal, "Recovery record is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Recovery record is final'); END")
    for table, name, condition, message in _CHECKS:
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{name} BEFORE INSERT ON {table} WHEN {condition} BEGIN SELECT RAISE(ABORT, '{message}'); END")
