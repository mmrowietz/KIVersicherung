"""Aufsicht über automatische Abläufe und Beschluss einer Beitragsanpassung durch zwei Personen der Geschäftsleitung."""
from ..temporal import ensure_temporal, utc_now
from ...modules.oversight import journal

_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_TABLES = {
    "automation_owners": f"id INTEGER PRIMARY KEY, process TEXT NOT NULL, owner TEXT NOT NULL, deputy TEXT NOT NULL, {_TIME}, CHECK (owner <> deputy)",
    "automation_switches": f"""
        id INTEGER PRIMARY KEY, process TEXT NOT NULL, state TEXT NOT NULL CHECK (state IN ('paused', 'running')),
        reason TEXT NOT NULL CHECK (length(reason) > 0), {_TIME}""",
    "automation_releases": f"""
        id INTEGER PRIMARY KEY, process TEXT NOT NULL, ruleset TEXT NOT NULL, origin TEXT NOT NULL CHECK (origin IN ('initial', 'person')),
        test TEXT NOT NULL CHECK (length(test) > 0), impact TEXT, {_TIME}, UNIQUE (process, ruleset)""",
    "automation_samples": """
        id INTEGER PRIMARY KEY, process TEXT NOT NULL, source TEXT NOT NULL, source_id INTEGER NOT NULL,
        policy_id TEXT REFERENCES issued_policies(id), application_id TEXT REFERENCES applications(id), ruleset TEXT NOT NULL,
        recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, UNIQUE (process, source_id)""",
    "automation_sample_results": f"""
        id INTEGER PRIMARY KEY, sample_id INTEGER NOT NULL UNIQUE REFERENCES automation_samples(id),
        outcome TEXT NOT NULL CHECK (outcome IN ('correct', 'deviation')), note TEXT, {_TIME}, CHECK (outcome = 'correct' OR note IS NOT NULL)""",
    "automation_reports": """
        id INTEGER PRIMARY KEY, period TEXT NOT NULL UNIQUE, ruleset TEXT NOT NULL, content TEXT NOT NULL,
        recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL""",
    "premium_adjustment_approvals": f"""
        id INTEGER PRIMARY KEY, adjustment_id INTEGER NOT NULL REFERENCES premium_adjustments(id), {_TIME}, UNIQUE (adjustment_id, recorded_by)""",
}
_PERSONAL = {"automation_sample_results": {"note"}}  # Ein Löschlauf darf nur diesen Freitext ersetzen


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, columns in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, tuple(_TABLES))
    for table in _TABLES:
        final = [row[1] for row in db.execute(f"PRAGMA table_info({table})") if "_valid_" not in row[1] and row[1] not in {"recorded_by"} | _PERSONAL.get(table, set())]
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_are_final BEFORE UPDATE OF {', '.join(final)} ON {table}
                       BEGIN SELECT RAISE(ABORT, 'Oversight record is final'); END""")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Oversight record is final'); END")
    for table in ("automation_owners", "automation_switches", "automation_samples"):
        db.execute(f"CREATE INDEX IF NOT EXISTS {table}_process ON {table}(process)")
    # Bisher genügte eine beliebige zweite Person. Frühere Freigaben bleiben gültig.
    db.execute("DROP TRIGGER IF EXISTS adjustment_needs_second_person")
    db.execute("""CREATE TRIGGER IF NOT EXISTS adjustment_needs_two_leaders BEFORE INSERT ON premium_adjustment_decisions
                  WHEN NEW.outcome = 'approved' AND (SELECT COUNT(DISTINCT recorded_by) FROM premium_adjustment_approvals
                                                     WHERE adjustment_id = NEW.adjustment_id) < 2
                  BEGIN SELECT RAISE(ABORT, 'Approval requires two persons'); END""")
    # Ergänzt die Sperre aus v036: Auch wer der Anpassung zugestimmt hat, entscheidet nicht über den Einspruch dagegen.
    db.execute("""CREATE TRIGGER IF NOT EXISTS dispute_decisions_no_approver BEFORE INSERT ON dispute_decisions
                  WHEN EXISTS (SELECT 1 FROM disputes d JOIN change_reviews r ON r.id = d.decision_id
                               JOIN premium_adjustment_approvals a ON a.adjustment_id = r.adjustment_id
                               WHERE d.id = NEW.dispute_id AND d.decision_kind = 'premium_adjustment' AND a.recorded_by = NEW.recorded_by)
                  BEGIN SELECT RAISE(ABORT, 'Decided by an involved person'); END""")
    from ...jobs import rulesets  # Lädt Fachmodule, die selbst auf den Bestand zugreifen

    journal.adopt(db, rulesets.current(), utc_now())
