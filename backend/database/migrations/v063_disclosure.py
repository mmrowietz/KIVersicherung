"""Falsche Angaben, Gefahrerhöhung und Wegfall des Risikos: Fälle mit Anhörung und Entscheidung sowie Meldungen des Kunden."""
from . import v030_customer_termination as former
from .v035_disputes import _finalize
from ..temporal import ensure_temporal

TERMINATIONS = {"disclosure_rescission": "Rücktritt wegen falscher Angaben", "disclosure_contest": "Anfechtung wegen arglistiger Täuschung",
                "disclosure_termination": "Kündigung wegen falscher Angaben", "risk_increase_termination": "Kündigung wegen Gefahrerhöhung",
                "customer_after_disclosure": "Kündigung durch den Kunden nach einer Vertragsanpassung",
                "risk_lapsed": "Wegfall des versicherten Risikos", "double_insurance": "Aufhebung wegen Mehrfachversicherung"}
CHANGES = {"disclosure_adjustment": "Vertragsanpassung nach falscher Angabe oder Gefahrerhöhung"}
_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_CASE = "case_id INTEGER NOT NULL{} REFERENCES disclosure_cases(id)"
_TABLES = {
    "disclosure_cases": f"""
        id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id), customer_id TEXT NOT NULL REFERENCES customers(id),
        kind TEXT NOT NULL CHECK (kind IN ('false_statement', 'risk_increase')), cause TEXT CHECK (cause IN ('own', 'external')),
        stated TEXT NOT NULL CHECK (json_valid(stated)), actual TEXT NOT NULL CHECK (json_valid(actual)), occurred_on TEXT NOT NULL, known_on TEXT NOT NULL,
        evidence TEXT NOT NULL CHECK (length(evidence) > 0), deception TEXT, finding TEXT NOT NULL CHECK (json_valid(finding)),
        due_on TEXT NOT NULL CHECK (due_on > known_on), ruleset TEXT NOT NULL, {_TIME}, CHECK ((kind = 'risk_increase') = (cause IS NOT NULL))""",
    "disclosure_hearings": f"id INTEGER PRIMARY KEY, {_CASE.format(' UNIQUE')}, document_id TEXT NOT NULL REFERENCES documents(id), answer_until TEXT NOT NULL, {_TIME}",
    "disclosure_answers": f"""
        id INTEGER PRIMARY KEY, {_CASE.format('')}, channel TEXT NOT NULL CHECK (channel IN ('customer', 'internal')),
        position TEXT NOT NULL CHECK (position IN ('confirmed', 'disputed')), content TEXT NOT NULL, {_TIME}""",
    "disclosure_decisions": f"""
        id INTEGER PRIMARY KEY, {_CASE.format('')}, fault TEXT NOT NULL CHECK (fault IN ('none', 'slight', 'gross', 'intent', 'fraud')),
        measure TEXT NOT NULL CHECK (measure IN ('waive', 'adjust', 'terminate_notice', 'terminate_now', 'rescind', 'contest')),
        basis TEXT NOT NULL, written INTEGER NOT NULL CHECK (written IN (0, 1)), retroactive INTEGER NOT NULL CHECK (retroactive IN (0, 1)),
        act_until TEXT, reason TEXT NOT NULL CHECK (length(reason) > 0), ruleset TEXT NOT NULL, {_TIME}""",
    "disclosure_results": f"""
        id INTEGER PRIMARY KEY, {_CASE.format(' UNIQUE')}, decision_id INTEGER REFERENCES disclosure_decisions(id),
        outcome TEXT NOT NULL CHECK (outcome IN ('no_right', 'expired', 'waived', 'adjusted', 'terminated', 'rescinded', 'contested')),
        reason TEXT NOT NULL, contract_day TEXT, document_id TEXT REFERENCES documents(id), request_id TEXT, change_id TEXT REFERENCES policy_changes(id),
        terminable_until TEXT, {_TIME}, CHECK ((outcome IN ('no_right', 'expired')) = (decision_id IS NULL))""",
    "risk_end_reports": f"""
        id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id), customer_id TEXT NOT NULL REFERENCES customers(id),
        kind TEXT NOT NULL CHECK (kind IN ('risk_lapsed', 'double_insurance')), channel TEXT NOT NULL CHECK (channel IN ('customer', 'internal')),
        facts TEXT NOT NULL CHECK (json_valid(facts)), outcome TEXT NOT NULL CHECK (outcome IN ('accepted', 'rejected')), reason TEXT NOT NULL,
        contract_day TEXT, request_id TEXT, ruleset TEXT NOT NULL, {_TIME}""",
}
# Angaben, die eine Löschung ersetzen darf. Alles andere bleibt unveränderlich.
_PERSONAL = {"disclosure_cases": {"stated", "actual", "evidence", "deception"}, "disclosure_answers": {"content"}, "disclosure_decisions": {"reason"},
             "risk_end_reports": {"facts"}}


def _change_types(db):
    for category, items in (("termination", TERMINATIONS), ("change", CHANGES)):
        db.executemany("""INSERT OR IGNORE INTO change_types (code, label, category, recorded_at, effective_at)
            VALUES (?, ?, ?, strftime('%Y-%m-%dT%H:%M:%f', 'now') || '000+00:00', '2026-01-01')""", [(code, label, category) for code, label in items.items()])
    termination, _ = former._rules()
    for trigger in ("change_reviews_known_type", f"change_reviews_{termination.name}_rules"):
        sql = db.execute("SELECT sql FROM sqlite_master WHERE type = 'trigger' AND name = ?", (trigger,)).fetchone()[0]
        if "risk_lapsed" in sql:
            continue
        if sql.count("'payment_default'") != 1:
            raise ValueError(f"Unerwarteter Aufbau der Datenbankregel {trigger}.")
        db.execute(f"DROP TRIGGER {trigger}")
        db.execute(sql.replace("'payment_default'", ", ".join(["'payment_default'", *(f"'{code}'" for code in TERMINATIONS)])))


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    _change_types(db)
    for table, columns in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    for table in ("disclosure_cases", "risk_end_reports"):
        db.execute(f"CREATE INDEX IF NOT EXISTS {table}_policy ON {table}(policy_id)")
    for table in ("disclosure_answers", "disclosure_decisions"):
        db.execute(f"CREATE INDEX IF NOT EXISTS {table}_case ON {table}(case_id)")
    # Unabhängige Kontrolle: Ohne Anhörung keine Entscheidung (Anhörung beantwortet oder abgelaufen), nach der Frist keine Folge.
    db.execute("""CREATE TRIGGER IF NOT EXISTS disclosure_decision_after_hearing BEFORE INSERT ON disclosure_decisions WHEN NOT EXISTS (
            SELECT 1 FROM disclosure_hearings h WHERE h.case_id = NEW.case_id AND (h.answer_until < NEW.effective_at
                OR EXISTS (SELECT 1 FROM disclosure_answers a WHERE a.case_id = h.case_id)))
        BEGIN SELECT RAISE(ABORT, 'Customer must be heard first'); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS disclosure_result_in_time BEFORE INSERT ON disclosure_results WHEN EXISTS (
            SELECT 1 FROM disclosure_decisions d WHERE d.id = NEW.decision_id AND (d.case_id <> NEW.case_id OR d.act_until < NEW.effective_at))
        BEGIN SELECT RAISE(ABORT, 'Right has expired'); END""")
    for table in ("disclosure_answers", "disclosure_decisions"):
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_open_case BEFORE INSERT ON {table}
            WHEN EXISTS (SELECT 1 FROM disclosure_results r WHERE r.case_id = NEW.case_id)
            BEGIN SELECT RAISE(ABORT, 'Case is closed'); END""")
    ensure_temporal(db, tuple(_TABLES))
    for table in _TABLES:
        _finalize(db, table, _PERSONAL.get(table, set()), "Disclosure record is final")
