"""Beschlüsse der Geschäftsleitung mit Stimmen und Anzeigen an Behörden."""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal

_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_TABLES = {
    "governance_resolutions": f"""
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, content TEXT NOT NULL, details TEXT NOT NULL CHECK (json_valid(details)),
        content_sha256 TEXT NOT NULL CHECK (length(content_sha256) = 64), ruleset TEXT NOT NULL, {_TIME}""",
    "governance_votes": f"""
        id INTEGER PRIMARY KEY, resolution_id INTEGER NOT NULL REFERENCES governance_resolutions(id),
        outcome TEXT NOT NULL CHECK (outcome IN ('approved', 'rejected')), reason TEXT, {_TIME},
        UNIQUE (resolution_id, recorded_by), CHECK (outcome = 'approved' OR reason IS NOT NULL)""",
    "governance_notices": f"""
        resolution_id INTEGER PRIMARY KEY REFERENCES governance_resolutions(id), submitted_on TEXT NOT NULL, reference TEXT, {_TIME}""",
}


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, columns in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, tuple(_TABLES))
    for table in _TABLES:
        _finalize(db, table, set(), "Resolution is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Resolution is final'); END")
