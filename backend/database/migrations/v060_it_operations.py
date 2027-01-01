"""Sicherungen mit Proben und Löschung, Stände des Systemverzeichnisses und Dienstleister."""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal

_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_TABLES = {
    "backups": f"""
        id INTEGER PRIMARY KEY, folder TEXT NOT NULL UNIQUE, entries TEXT NOT NULL CHECK (json_valid(entries)), bytes INTEGER NOT NULL,
        place TEXT NOT NULL CHECK (place IN ('inside', 'same_disk', 'separate')), ruleset TEXT NOT NULL, {_TIME}""",
    "backup_tests": f"""
        id INTEGER PRIMARY KEY, backup_id INTEGER NOT NULL REFERENCES backups(id), outcome TEXT NOT NULL CHECK (outcome IN ('passed', 'failed')),
        problems TEXT NOT NULL CHECK (json_valid(problems)), ruleset TEXT NOT NULL, {_TIME}, CHECK ((outcome = 'passed') = (problems = '[]'))""",
    "backup_removals": f"backup_id INTEGER PRIMARY KEY REFERENCES backups(id), {_TIME}",
    "system_registers": f"id INTEGER PRIMARY KEY, sha256 TEXT NOT NULL CHECK (length(sha256) = 64), content TEXT NOT NULL CHECK (json_valid(content)), {_TIME}",
    "service_providers": f"""
        id INTEGER PRIMARY KEY, code TEXT NOT NULL, title TEXT NOT NULL, service TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('outsourcing', 'ict', 'none')),
        important INTEGER NOT NULL CHECK (important IN (0, 1)), person TEXT, contract TEXT, exit_plan TEXT, reason TEXT,
        resolution_id INTEGER REFERENCES governance_resolutions(id), notified_on TEXT, ends_on TEXT, ruleset TEXT NOT NULL, {_TIME},
        CHECK (CASE kind WHEN 'none' THEN reason IS NOT NULL AND important = 0 ELSE person IS NOT NULL END),
        CHECK (important = 0 OR exit_plan IS NOT NULL)""",
}


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, columns in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, tuple(_TABLES))
    for table in _TABLES:
        _finalize(db, table, set(), "IT record is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'IT record is final'); END")
    db.execute("CREATE INDEX IF NOT EXISTS backup_tests_backup ON backup_tests(backup_id)")
    db.execute("CREATE INDEX IF NOT EXISTS service_providers_code ON service_providers(code, id)")
