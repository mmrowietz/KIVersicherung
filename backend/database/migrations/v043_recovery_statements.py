"""Forderungsaufstellung zum Tag der Einreichung: Zinsen, Gerichtsgebühr und Verjährung je Forderung. Frühere Einreichungen erhalten keine."""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal

TABLES = ("recovery_statements", "recovery_statement_items")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS recovery_statements (
            id INTEGER PRIMARY KEY, proceeding_id TEXT NOT NULL UNIQUE REFERENCES proceedings(id), interest_until TEXT NOT NULL,
            interest TEXT NOT NULL, court_fee TEXT NOT NULL, court_fee_credit TEXT NOT NULL, currency TEXT NOT NULL, ruleset TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS recovery_statement_items (
            id INTEGER PRIMARY KEY, statement_id INTEGER NOT NULL REFERENCES recovery_statements(id), item_id INTEGER NOT NULL REFERENCES recovery_items(id),
            principal TEXT NOT NULL, interest_from TEXT, interest TEXT NOT NULL, limitation_state TEXT NOT NULL CHECK (limitation_state IN ('running', 'suspended', 'expired', 'titled')),
            limitation_on TEXT, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, UNIQUE (statement_id, item_id)
        );
    """)
    ensure_temporal(db, TABLES)
    for table in TABLES:
        _finalize(db, table, set(), "Recovery record is final")
