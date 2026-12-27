"""Begründungskatalog mit Freigaben, gespeicherte Fallaufbereitungen und die Begründung jeder Entscheidung einer Person."""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal, utc_now
from ...modules.reasons import demo_catalog, journal

_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_TABLES = {
    "decision_reasons": (f"""
        id INTEGER PRIMARY KEY, code TEXT NOT NULL, version INTEGER NOT NULL CHECK (version > 0), event_code TEXT NOT NULL, outcome TEXT NOT NULL,
        title TEXT NOT NULL, text TEXT NOT NULL, provisions TEXT NOT NULL, condition TEXT NOT NULL,
        origin TEXT NOT NULL CHECK (origin IN ('ruleset', 'proposal')), ruleset TEXT, {_TIME},
        UNIQUE (code, version), CHECK ((origin = 'ruleset') = (ruleset IS NOT NULL))""", set()),
    "decision_reason_states": (f"""
        id INTEGER PRIMARY KEY, reason_id INTEGER NOT NULL REFERENCES decision_reasons(id),
        state TEXT NOT NULL CHECK (state IN ('released', 'rejected', 'retired')), note TEXT, {_TIME},
        UNIQUE (reason_id, state), CHECK (state = 'released' OR note IS NOT NULL)""", set()),
    "case_preparations": (f"""
        id INTEGER PRIMARY KEY, claim_id TEXT REFERENCES claims(id), policy_id TEXT NOT NULL REFERENCES issued_policies(id),
        ruleset TEXT NOT NULL, origin TEXT NOT NULL CHECK (origin IN ('rules')), fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64),
        facts TEXT NOT NULL, suggestions TEXT NOT NULL, {_TIME}""", {"facts"}),
    "case_reasons": (f"""
        id INTEGER PRIMARY KEY, preparation_id INTEGER NOT NULL REFERENCES case_preparations(id), reason_id INTEGER REFERENCES decision_reasons(id),
        event_code TEXT NOT NULL, outcome TEXT NOT NULL, suggested INTEGER NOT NULL CHECK (suggested IN (0, 1)),
        fields TEXT NOT NULL, text TEXT NOT NULL, missing TEXT, claim_decision_id INTEGER UNIQUE REFERENCES claim_decisions(id),
        advance_answer_id INTEGER UNIQUE REFERENCES claim_advance_answers(id), request_id TEXT UNIQUE REFERENCES change_reviews(request_id),
        proposal_decision_id INTEGER UNIQUE REFERENCES termination_proposal_decisions(id), {_TIME},
        CHECK ((reason_id IS NULL) = (missing IS NOT NULL)), CHECK (reason_id IS NOT NULL OR suggested = 0),
        CHECK ((claim_decision_id IS NOT NULL) + (advance_answer_id IS NOT NULL) + (request_id IS NOT NULL) + (proposal_decision_id IS NOT NULL) = 1)""",
                     {"fields", "text", "missing"}),
    "case_reason_reviews": (f"""
        id INTEGER PRIMARY KEY, case_reason_id INTEGER NOT NULL UNIQUE REFERENCES case_reasons(id),
        outcome TEXT NOT NULL CHECK (outcome IN ('proposed', 'dismissed')), reason_id INTEGER REFERENCES decision_reasons(id), note TEXT, {_TIME},
        CHECK ((outcome = 'proposed') = (reason_id IS NOT NULL)), CHECK (outcome = 'proposed' OR note IS NOT NULL)""", {"note"}),
}


def apply(db):
    for table, (columns, personal) in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, tuple(_TABLES))
    for table, (columns, personal) in _TABLES.items():
        _finalize(db, table, personal, "Decision reason is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Decision reason is final'); END")
    db.execute("CREATE INDEX IF NOT EXISTS case_preparations_claim ON case_preparations(claim_id)")
    db.execute("CREATE INDEX IF NOT EXISTS case_preparations_policy ON case_preparations(policy_id)")
    db.execute("CREATE INDEX IF NOT EXISTS case_reasons_preparation ON case_reasons(preparation_id)")
    db.execute("CREATE INDEX IF NOT EXISTS case_reasons_reason ON case_reasons(reason_id)")
    if not db.execute("SELECT 1 FROM decision_reasons").fetchone():
        now = utc_now()
        for values in demo_catalog.REASONS:
            number = journal.add(db, values, "system", now, origin="ruleset", ruleset=demo_catalog.VERSION)
            journal.set_state(db, number, "released", None, "system", now)
