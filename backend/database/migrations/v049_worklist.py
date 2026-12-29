"""Arbeitskorb: Vertretung je Art von Fall und festgehaltene Erinnerungen."""
from ..temporal import ensure_temporal

_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_TABLES = {
    "worklist_deputies": f"id INTEGER PRIMARY KEY, kind TEXT NOT NULL, deputy TEXT NOT NULL, {_TIME}",
    "worklist_reminders": f"""
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL, case_key TEXT NOT NULL, due_on TEXT NOT NULL, deputy TEXT, ruleset TEXT NOT NULL, {_TIME},
        UNIQUE (kind, case_key, due_on)""",
}


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, columns in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, tuple(_TABLES))
    for table in _TABLES:
        final = [row[1] for row in db.execute(f"PRAGMA table_info({table})") if "_valid_" not in row[1] and row[1] not in ("recorded_by", "deputy")]
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_are_final BEFORE UPDATE OF {', '.join(final)} ON {table}
                       BEGIN SELECT RAISE(ABORT, 'Worklist record is final'); END""")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Worklist record is final'); END")
