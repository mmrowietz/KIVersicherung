"""Einwilligungen in die Sofortbearbeitung von Schäden durch KI, je Kunde und je Schaden."""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal

TABLE = "instant_decision_consents"


def apply(db):
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {TABLE} (
            id INTEGER PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id), claim_id TEXT REFERENCES claims(id),
            granted INTEGER NOT NULL CHECK (granted IN (0, 1)), origin TEXT NOT NULL CHECK (origin IN ('setting', 'claim')),
            channel TEXT NOT NULL CHECK (channel IN ('portal', 'internal')), reason TEXT, notice_version TEXT NOT NULL, ruleset TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK (granted = 0 OR channel = 'portal'), CHECK ((channel = 'internal') = (reason IS NOT NULL)), CHECK (origin = 'setting' OR claim_id IS NOT NULL))
    """)
    db.execute(f"CREATE INDEX IF NOT EXISTS {TABLE}_customer ON {TABLE}(customer_id, id)")
    db.execute(f"CREATE INDEX IF NOT EXISTS {TABLE}_claim ON {TABLE}(claim_id, id) WHERE claim_id IS NOT NULL")
    ensure_temporal(db, (TABLE,))
    _finalize(db, TABLE, {"reason"}, "Consent record is final")
    db.execute(f"""CREATE TRIGGER IF NOT EXISTS {TABLE}_stay BEFORE DELETE ON {TABLE}
        BEGIN SELECT RAISE(ABORT, 'Consent record is final'); END""")
