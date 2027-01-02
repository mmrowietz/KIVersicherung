"""Rückgriff bei Dritten und Messung der Auffälligkeiten.

Die Datenbank sichert selbst, dass niemand aus dem Haushalt des Kunden oder dem Kreis der Mitversicherten in Anspruch genommen wird, dass eine Regel
nur Unternehmen und Versicherer auffordert und dass ein zutreffender Hinweis eine Anhörung nennt. Forderungssachen können jetzt auch einen Rückgriff nennen.
"""
from .v035_disputes import _columns, _finalize
from ..temporal import ensure_temporal

REBUILDS_REFERENCED_TABLES = True  # Auf ``recovery_items`` verweisen Verfahren und Aufstellungen.
ACTOR = "Rückgriffsregel"
_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_CASE = "case_id INTEGER NOT NULL REFERENCES recourse_cases(id)"
_KINDS = "'same_file', 'same_invoice', 'same_day'"
# Spalten mit Angaben zu Personen darf nur ein Löschlauf ersetzen.
_TABLES = {
    "claim_third_parties": (f"""
        id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id), root_id INTEGER REFERENCES claim_third_parties(id),
        kind TEXT NOT NULL CHECK (kind IN ('person', 'company', 'insurer')), name TEXT NOT NULL CHECK (length(name) > 0), street TEXT, postal_code TEXT, city TEXT,
        relation TEXT NOT NULL CHECK (relation IN ('none', 'household', 'insured', 'unknown')), liable TEXT NOT NULL CHECK (liable IN ('yes', 'no', 'unknown')),
        facts TEXT NOT NULL, channel TEXT NOT NULL CHECK (channel IN ('internal', 'customer')), {_TIME},
        CHECK ((street IS NULL) = (postal_code IS NULL) AND (street IS NULL) = (city IS NULL) AND (channel = 'internal' OR liable = 'unknown' AND root_id IS NULL))""",
                            {"name", "street", "postal_code", "city", "facts"}),
    "recourse_checks": (f"""
        id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id), paid TEXT NOT NULL, outcome TEXT NOT NULL CHECK (outcome IN ('missing', 'none', 'person', 'demand')),
        reasons TEXT NOT NULL CHECK (json_valid(reasons)), ruleset TEXT NOT NULL, {_TIME}""", {"reasons"}),
    "recourse_cases": (f"""
        id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, claim_id TEXT NOT NULL REFERENCES claims(id), party_id INTEGER NOT NULL REFERENCES claim_third_parties(id),
        ruleset TEXT NOT NULL, {_TIME}""", set()),
    "recourse_decisions": (f"""
        id INTEGER PRIMARY KEY, {_CASE}, kind TEXT NOT NULL CHECK (kind IN ('demand', 'drop')), share INTEGER CHECK (share BETWEEN 1 AND 100), paid TEXT NOT NULL,
        amount TEXT CHECK (CAST(amount AS REAL) > 0), currency TEXT NOT NULL, due_on TEXT, customer_first INTEGER NOT NULL DEFAULT 0 CHECK (customer_first IN (0, 1)),
        reason TEXT NOT NULL CHECK (length(reason) > 0), letter TEXT, ruleset TEXT NOT NULL, {_TIME},
        CHECK ((kind = 'demand') = (share IS NOT NULL) AND (kind = 'demand') = (amount IS NOT NULL) AND (kind = 'demand') = (letter IS NOT NULL)
               AND (kind = 'demand') = (due_on IS NOT NULL) AND (due_on IS NULL OR due_on > effective_at))""", {"reason", "letter"}),
    "recourse_answers": (f"""
        id INTEGER PRIMARY KEY, {_CASE}, outcome TEXT NOT NULL CHECK (outcome IN ('accepted', 'disputed')), content TEXT NOT NULL CHECK (length(content) > 0),
        received_on TEXT NOT NULL, {_TIME}, CHECK (received_on <= effective_at)""", {"content"}),
    "recourse_receipts": (f"""
        id INTEGER PRIMARY KEY, {_CASE}, kind TEXT NOT NULL CHECK (kind IN ('payment', 'waiver')), amount TEXT NOT NULL CHECK (CAST(amount AS REAL) > 0), currency TEXT NOT NULL,
        reason TEXT NOT NULL CHECK (length(reason) > 0), {_TIME}""", {"reason"}),
    "claim_hint_tallies": (f"""
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ({_KINDS})), outcome TEXT NOT NULL CHECK (outcome IN ('confirmed', 'dismissed')), ruleset TEXT NOT NULL,
        recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL""", set()),
    "claim_hint_switches": (f"""
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ({_KINDS})), active INTEGER NOT NULL CHECK (active IN (0, 1)), reason TEXT NOT NULL CHECK (length(reason) > 0),
        reviewed INTEGER NOT NULL, harmless INTEGER NOT NULL, ruleset TEXT NOT NULL, {_TIME}""", set()),
}
TABLES = tuple(_TABLES)
_CURRENT = """(SELECT p.{column} FROM claim_third_parties p JOIN recourse_cases c ON c.party_id IN (p.id, p.root_id) WHERE c.id = NEW.case_id ORDER BY p.id DESC LIMIT 1)"""
_CENTS = "CAST(ROUND(CAST({} AS REAL) * 100) AS INTEGER)"
_CHECKS = (
    ("recourse_cases", "party", "NOT EXISTS (SELECT 1 FROM claim_third_parties WHERE id = NEW.party_id AND claim_id = NEW.claim_id AND root_id IS NULL)", "Party belongs to another claim"),
    ("recourse_decisions", "allowed", f"NEW.kind = 'demand' AND ({_CURRENT.format(column='relation')} <> 'none' OR {_CURRENT.format(column='liable')} = 'no')", "Recourse against this party is excluded"),
    ("recourse_decisions", "by_rule", f"NEW.kind = 'demand' AND NEW.recorded_by = '{ACTOR}' AND ({_CURRENT.format(column='kind')} = 'person' OR {_CURRENT.format(column='liable')} <> 'yes')",
     "The rule only addresses liable companies"),
    ("recourse_receipts", "within", f"""(SELECT COALESCE(SUM({_CENTS.format('amount')}), 0) FROM recourse_receipts WHERE case_id = NEW.case_id) + {_CENTS.format('NEW.amount')} >
        COALESCE((SELECT {_CENTS.format('amount')} FROM recourse_decisions WHERE case_id = NEW.case_id AND kind = 'demand' ORDER BY id DESC LIMIT 1), 0)""", "Receipt exceeds the demand"),
    ("claim_hint_reviews", "hearing", "NEW.outcome = 'confirmed' AND (NEW.hearing IS NULL OR length(NEW.hearing) = 0)", "A confirmed hint needs a hearing"),
)
_INDEXES = (("claim_third_parties", "claim_id"), ("claim_third_parties", "root_id"), ("recourse_checks", "claim_id"), ("recourse_cases", "claim_id"), ("recourse_cases", "party_id"),
            ("recourse_decisions", "case_id"), ("recourse_answers", "case_id"), ("recourse_receipts", "case_id"), ("recoveries", "recourse_id"), ("recovery_items", "recourse_id"))


def _open_recoveries(db):
    """Forderungssachen nennen auch einen Rückgriff. SQLite ändert eine Prüfregel nur durch Neuaufbau, alle Trigger darauf entstehen danach unverändert neu."""
    if "recourse_id" in _columns(db, "recoveries"):
        return
    kept = [(name, sql) for name, sql in db.execute("SELECT name, sql FROM sqlite_master WHERE type IN ('trigger', 'index') AND sql LIKE '%recovery_items%'").fetchall()
            if name != "recovery_items_are_final"]
    for (name, kind) in db.execute("SELECT name, type FROM sqlite_master WHERE type IN ('trigger', 'index') AND sql LIKE '%recovery_items%'").fetchall():
        db.execute(f"DROP {kind} {name}")
    db.execute("ALTER TABLE recoveries ADD COLUMN recourse_id INTEGER REFERENCES recourse_cases(id)")
    sql = db.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'recovery_items'").fetchone()[0]
    for old, new in (("claim_item_id INTEGER REFERENCES claim_items(id),", "claim_item_id INTEGER REFERENCES claim_items(id), recourse_id INTEGER REFERENCES recourse_cases(id),"),
                     ("(invoice_id IS NULL) = (claim_item_id IS NOT NULL)", "(invoice_id IS NOT NULL) + (claim_item_id IS NOT NULL) + (recourse_id IS NOT NULL) = 1")):
        if sql.count(old) != 1:
            raise ValueError("Unerwarteter Aufbau der Forderungen.")
        sql = sql.replace(old, new)
    columns = ", ".join(_columns(db, "recovery_items"))
    db.execute(f"CREATE TABLE recovery_items_new ({sql.split('(', 1)[1]}")
    db.execute(f"INSERT INTO recovery_items_new ({columns}) SELECT {columns} FROM recovery_items ORDER BY rowid")
    db.execute("DROP TABLE recovery_items")
    db.execute("ALTER TABLE recovery_items_new RENAME TO recovery_items")
    _finalize(db, "recovery_items", set(), "Recovery record is final")
    for _, statement in kept:
        db.execute(statement)
    db.execute("CREATE TRIGGER recoveries_recourse_is_final BEFORE UPDATE OF recourse_id ON recoveries BEGIN SELECT RAISE(ABORT, 'Recovery record is final'); END")


def _hearing(db):
    if "hearing" not in _columns(db, "claim_hint_reviews"):
        db.execute("ALTER TABLE claim_hint_reviews ADD COLUMN hearing TEXT")


def _count_former_reviews(db):
    """Bisherige Prüfungen zählen mit, ohne Bezug zu Schaden und Person."""
    if not db.execute("SELECT 1 FROM claim_hint_tallies").fetchone():
        db.execute("""INSERT INTO claim_hint_tallies (kind, outcome, ruleset, recorded_at, effective_at)
            SELECT h.kind, r.outcome, h.ruleset, r.effective_at || 'T00:00:00.000000+00:00', r.effective_at FROM claim_hint_reviews r JOIN claim_hints h ON h.id = r.hint_id ORDER BY h.kind, r.outcome, r.effective_at""")


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, (columns, _) in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    _open_recoveries(db)
    _hearing(db)
    ensure_temporal(db, TABLES)
    _count_former_reviews(db)
    for table, (_, personal) in _TABLES.items():
        _finalize(db, table, personal, "Recourse record is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Recourse record is final'); END")
    for table, name, condition, message in _CHECKS:
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{name} BEFORE INSERT ON {table} WHEN {condition} BEGIN SELECT RAISE(ABORT, '{message}'); END")
    for table, column in _INDEXES:
        db.execute(f"CREATE INDEX IF NOT EXISTS {table}_{column} ON {table}({column})")
