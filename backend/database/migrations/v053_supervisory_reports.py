"""Interner Quartalsbericht: Fassungen mit Kenntnisstand und Prüfsumme, dazu Freigabe oder Rückgabe."""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal

_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_TABLES = {
    "supervisory_reports": f"""
        id INTEGER PRIMARY KEY, quarter TEXT NOT NULL CHECK (quarter GLOB '20[0-9][0-9]-Q[1-4]'), version INTEGER NOT NULL CHECK (version > 0),
        known_at TEXT NOT NULL, ruleset TEXT NOT NULL, content TEXT NOT NULL, content_sha256 TEXT NOT NULL CHECK (length(content_sha256) = 64), {_TIME},
        UNIQUE (quarter, version)""",
    "supervisory_report_decisions": f"""
        id INTEGER PRIMARY KEY, report_id INTEGER NOT NULL UNIQUE REFERENCES supervisory_reports(id),
        outcome TEXT NOT NULL CHECK (outcome IN ('approved', 'returned')), reason TEXT, {_TIME}, CHECK (outcome = 'approved' OR reason IS NOT NULL)""",
}


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, columns in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, tuple(_TABLES))
    for table in _TABLES:
        _finalize(db, table, set(), "Report is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Report is final'); END")
    # Nur die neueste Fassung eines Quartals lässt sich entscheiden, auch an der Anwendung vorbei.
    db.execute("""CREATE TRIGGER IF NOT EXISTS supervisory_report_decisions_latest BEFORE INSERT ON supervisory_report_decisions
        WHEN EXISTS (SELECT 1 FROM supervisory_reports n JOIN supervisory_reports r ON r.quarter = n.quarter AND n.version > r.version WHERE r.id = NEW.report_id)
        BEGIN SELECT RAISE(ABORT, 'Report has a newer version'); END""")
