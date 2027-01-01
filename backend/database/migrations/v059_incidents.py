"""IT-Vorfälle und Datenpannen mit Einstufungen, Maßnahmen, Meldungen, Schreiben, Erinnerungen und Abschluss. Alle Einträge bleiben stehen."""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal

_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_INCIDENT = "incident_id INTEGER NOT NULL REFERENCES incidents(id)"
_TABLES = {
    "incidents": f"""
        id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, title TEXT NOT NULL, description TEXT NOT NULL, known_at TEXT NOT NULL, occurred_at TEXT,
        ruleset TEXT NOT NULL, {_TIME}""",
    "incident_assessments": f"""
        id INTEGER PRIMARY KEY, {_INCIDENT}, criteria TEXT NOT NULL CHECK (json_valid(criteria)), proposed INTEGER NOT NULL CHECK (proposed IN (0, 1)),
        proposal TEXT NOT NULL, major INTEGER NOT NULL CHECK (major IN (0, 1)), risk TEXT NOT NULL CHECK (risk IN ('no_data', 'none', 'risk', 'high')),
        reason TEXT NOT NULL, ruleset TEXT NOT NULL, {_TIME}""",
    "incident_measures": f"id INTEGER PRIMARY KEY, {_INCIDENT}, text TEXT NOT NULL, {_TIME}",
    "incident_submissions": f"""
        id INTEGER PRIMARY KEY, {_INCIDENT}, report TEXT NOT NULL CHECK (report IN ('initial', 'intermediate', 'final', 'reclassification', 'data_breach')),
        submitted_at TEXT NOT NULL, due_at TEXT, content TEXT NOT NULL, content_sha256 TEXT NOT NULL CHECK (length(content_sha256) = 64), reference TEXT, late_reason TEXT,
        ruleset TEXT NOT NULL, {_TIME}, CHECK (due_at IS NULL OR submitted_at <= due_at OR late_reason IS NOT NULL)""",
    "incident_notices": f"""
        id INTEGER PRIMARY KEY, {_INCIDENT}, waiver TEXT CHECK (waiver IN ('protected', 'averted', 'public')), reason TEXT, content TEXT NOT NULL CHECK (json_valid(content)),
        {_TIME}, CHECK (waiver IS NULL OR reason IS NOT NULL)""",
    "incident_recipients": f"""
        {_INCIDENT}, customer_id TEXT NOT NULL REFERENCES customers(id), notice_id INTEGER NOT NULL REFERENCES incident_notices(id), {_TIME},
        PRIMARY KEY (incident_id, customer_id)""",
    "incident_reminders": f"""
        id INTEGER PRIMARY KEY, {_INCIDENT}, duty TEXT NOT NULL, due_at TEXT NOT NULL, step INTEGER NOT NULL CHECK (step BETWEEN 1 AND 3), ruleset TEXT NOT NULL, {_TIME},
        UNIQUE (incident_id, duty, due_at, step)""",
    "incident_closures": f"incident_id INTEGER PRIMARY KEY REFERENCES incidents(id), cause TEXT NOT NULL, {_TIME}",
}
_INDEXES = (("incident_assessments", "incident_id"), ("incident_measures", "incident_id"), ("incident_submissions", "incident_id"), ("incident_notices", "incident_id"),
            ("incident_recipients", "customer_id"))


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, columns in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, tuple(_TABLES))
    for table in _TABLES:
        _finalize(db, table, set(), "Incident record is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Incident record is final'); END")
        if table != "incidents":
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_after_closure BEFORE INSERT ON {table}
                WHEN EXISTS (SELECT 1 FROM incident_closures WHERE incident_id = NEW.incident_id) BEGIN SELECT RAISE(ABORT, 'Incident is closed'); END""")
    for table, column in _INDEXES:
        db.execute(f"CREATE INDEX IF NOT EXISTS {table}_{column} ON {table}({column})")
