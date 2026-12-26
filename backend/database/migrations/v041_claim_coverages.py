"""Schadendialog mit unverändertem Transkript und alle Leistungen je Deckungsprüfung.

``claim_item_assessments.coverage_id`` nennt weiter die führende Leistung. Jede neue Deckungsprüfung verweist auf einen Befund, der am Ende der
Transaktion vorhanden sein muss. Ein Befund ohne Leistung ist nur mit Begründung „nicht gedeckt“ möglich.
"""
from .v035_disputes import _columns, _finalize
from ..temporal import ensure_temporal

_PERSONAL = {"claim_item_findings": {"reason", "recorded_by"}, "claim_item_coverages": set(),
             "claim_dialogues": {"recorded_by"}, "claim_dialogue_entries": {"content", "recorded_by"}}
TABLES = tuple(_PERSONAL)
_LEADING = "(SELECT COUNT(*) FROM claim_item_coverages WHERE assessment_id = NEW.assessment_id AND leading = 1)"
_ALL = "(SELECT COUNT(*) FROM claim_item_coverages WHERE assessment_id = NEW.assessment_id)"
_CHECKS = (
    ("claim_item_assessments", "finding", "NEW.finding_id IS NULL", "Assessment needs a finding"),
    ("claim_item_findings", "coverages", f"(NEW.outcome = 'not_covered' AND {_ALL} > 0) OR (NEW.outcome <> 'not_covered' AND {_LEADING} <> 1)",
     "Finding does not match coverages"),
    ("claim_item_findings", "assessment", "NEW.id IS NOT (SELECT finding_id FROM claim_item_assessments WHERE id = NEW.assessment_id)",
     "Finding belongs to another assessment"),
    ("claim_item_coverages", "leading", """EXISTS (SELECT 1 FROM claim_item_findings WHERE assessment_id = NEW.assessment_id)
        OR (NEW.leading = 1) <> (NEW.coverage_id IS (SELECT coverage_id FROM claim_item_assessments WHERE id = NEW.assessment_id))""",
     "Coverages are final or lead differs"),
)


def _tables(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS claim_item_findings (
            id TEXT PRIMARY KEY, assessment_id INTEGER NOT NULL UNIQUE REFERENCES claim_item_assessments(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('assigned', 'review', 'not_covered')),
            basis TEXT NOT NULL CHECK (basis IN ('contract', 'kind', 'dialogue', 'person')), reasons TEXT NOT NULL CHECK (json_valid(reasons)),
            reason TEXT, dialogue_entry_id INTEGER REFERENCES claim_dialogue_entries(id), ruleset TEXT NOT NULL, features TEXT,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((basis = 'person') = (reason IS NOT NULL)), CHECK (basis = 'person' OR json_array_length(reasons) > 0),
            CHECK (basis <> 'dialogue' OR dialogue_entry_id IS NOT NULL))
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS claim_item_coverages (
            id INTEGER PRIMARY KEY, assessment_id INTEGER NOT NULL REFERENCES claim_item_assessments(id), coverage_id TEXT NOT NULL,
            title TEXT NOT NULL, coverage_limit TEXT, leading INTEGER NOT NULL CHECK (leading IN (0, 1)),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, UNIQUE (assessment_id, coverage_id))
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS claim_dialogues (
            id TEXT PRIMARY KEY, item_id INTEGER NOT NULL UNIQUE REFERENCES claim_items(id),
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL)
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS claim_dialogue_entries (
            id INTEGER PRIMARY KEY, dialogue_id TEXT NOT NULL REFERENCES claim_dialogues(id),
            kind TEXT NOT NULL CHECK (kind IN ('answer', 'completion')), channel TEXT NOT NULL CHECK (channel IN ('customer', 'internal')),
            question TEXT, question_text TEXT, answer TEXT, answer_text TEXT, content TEXT,
            tree TEXT NOT NULL, features TEXT NOT NULL, product_version TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((kind = 'answer') = (question IS NOT NULL AND question_text IS NOT NULL AND answer IS NOT NULL AND answer_text IS NOT NULL)))
    """)
    db.execute("CREATE INDEX IF NOT EXISTS claim_dialogue_entries_dialogue ON claim_dialogue_entries(dialogue_id, id)")


def _backfill(db):
    """Bisherige Deckungsprüfungen haben genau eine Leistung nach Schadenart oder einen Grund, warum keine gilt."""
    title = "COALESCE(s.coverage_id, '')"
    db.execute("UPDATE claim_item_assessments SET finding_id = lower(hex(randomblob(16))) WHERE finding_id IS NULL")
    missing = "FROM claim_item_assessments s WHERE NOT EXISTS (SELECT 1 FROM claim_item_findings WHERE assessment_id = s.id)"
    db.execute(f"""INSERT INTO claim_item_coverages (assessment_id, coverage_id, title, coverage_limit, leading, recorded_at, effective_at)
        SELECT s.id, s.coverage_id, {title}, s.coverage_limit, 1, s.recorded_at, s.effective_at {missing} AND s.outcome = 'insured'""")
    db.execute(f"""INSERT INTO claim_item_findings (id, assessment_id, outcome, basis, reasons, ruleset, recorded_by, recorded_at, effective_at)
        SELECT s.finding_id, s.id, CASE s.outcome WHEN 'insured' THEN 'assigned' ELSE 'not_covered' END,
               CASE s.outcome WHEN 'insured' THEN 'kind' ELSE 'contract' END, json_array(s.decision_reason), s.ruleset, s.recorded_by, s.recorded_at, s.effective_at {missing}""")


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    _tables(db)
    if "finding_id" not in _columns(db, "claim_item_assessments"):
        db.execute("ALTER TABLE claim_item_assessments ADD COLUMN finding_id TEXT REFERENCES claim_item_findings(id) DEFERRABLE INITIALLY DEFERRED")
    ensure_temporal(db, TABLES)
    _backfill(db)
    for table, name, condition, message in _CHECKS:
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{name} BEFORE INSERT ON {table} WHEN {condition} BEGIN SELECT RAISE(ABORT, '{message}'); END")
    db.execute("""CREATE TRIGGER IF NOT EXISTS claim_assessment_finding_is_final BEFORE UPDATE OF finding_id ON claim_item_assessments
        BEGIN SELECT RAISE(ABORT, 'Claim assessment is final'); END""")
    for table, personal in _PERSONAL.items():
        _finalize(db, table, personal, "Claim record is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Claim record is final'); END")
