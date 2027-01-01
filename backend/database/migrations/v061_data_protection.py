"""Datenschutz-Nachweise: gespeicherte Fassungen, Rat und Merker für neu eingerichtete Bestände."""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal

_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_TABLES = {
    "privacy_setup": f"id INTEGER PRIMARY KEY CHECK (id = 1), {_TIME}",
    "privacy_documents": f"""
        id INTEGER PRIMARY KEY, subject TEXT NOT NULL CHECK (subject IN ('register', 'assessment')), content TEXT NOT NULL,
        sha256 TEXT NOT NULL CHECK (length(sha256) = 64), processes TEXT NOT NULL CHECK (json_valid(processes)), ruleset TEXT NOT NULL, {_TIME}""",
    "privacy_advice": f"id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL UNIQUE REFERENCES privacy_documents(id), text TEXT NOT NULL, {_TIME}",
}


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, columns in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, tuple(_TABLES))
    for table in _TABLES:
        _finalize(db, table, set(), "Privacy record is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Privacy record is final'); END")
