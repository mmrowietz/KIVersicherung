"""Verfahren außerhalb des Hauses mit Einträgen, Fristen, Kosten und Reserve.

Die Datenbank prüft selbst, dass eine zweite Person Fristen bestätigt, dass kein Verfahren mit offenen Fristen endet und dass nichts vor
seiner Wirksamkeit umgesetzt wird.
"""
from . import v035_disputes as former
from ..temporal import ensure_temporal

_PERSONAL = {
    "proceedings": {"body", "reference", "subject", "recorded_by"}, "proceeding_entries": {"content", "remedy_details", "recorded_by"},
    "proceeding_deadlines": {"label", "source", "recorded_by"}, "proceeding_deadline_entries": {"content", "recorded_by"},
    "proceeding_costs": {"description", "recorded_by"}, "proceeding_reserves": set()}
TABLES = tuple(_PERSONAL)
_KNOWN = "(SELECT 1 FROM proceeding_deadline_entries e WHERE e.deadline_id = d.id AND e.kind IN ('completion', 'cancellation'))"
_LAST = "(SELECT {column} FROM proceeding_entries WHERE proceeding_id = NEW.proceeding_id AND kind = '{kind}' ORDER BY id DESC LIMIT 1)"
_OUTCOME, _BASIS, _ASSIGNEE = (_LAST.format(column=column, kind=kind) for column, kind in (("outcome", "result"), ("basis", "effect"), ("assignee", "assignment")))
_ENDED = "EXISTS (SELECT 1 FROM proceeding_entries WHERE proceeding_id = NEW.proceeding_id AND ends = 1)"


def _has(kinds):
    return f"EXISTS (SELECT 1 FROM proceeding_deadline_entries WHERE deadline_id = NEW.deadline_id AND kind IN ({kinds}))"


_CHECKS = (
    ("proceeding_entries", "ended", _ENDED, "Proceeding has ended"),
    ("proceeding_entries", "deadlines", f"NEW.ends = 1 AND EXISTS (SELECT 1 FROM proceeding_deadlines d WHERE d.proceeding_id = NEW.proceeding_id AND NOT EXISTS {_KNOWN})",
     "Proceeding has pending deadlines"),
    ("proceeding_entries", "responsible", f"NEW.kind IN ('result', 'effect', 'implementation', 'appeal') AND {_ASSIGNEE} IS NOT NEW.recorded_by",
     "Only the responsible person may do this"),
    ("proceeding_entries", "order", f"""NEW.kind IN ('effect', 'appeal') AND {_OUTCOME} IS NULL
        OR NEW.kind = 'implementation' AND {_OUTCOME} IS NOT 'objection' AND COALESCE({_BASIS}, 'declined') = 'declined'""", "Result is not effective"),
    ("proceeding_deadlines", "ended", _ENDED, "Proceeding has ended"),
    ("proceeding_deadline_entries", "closed", _has("'completion', 'cancellation'"), "Deadline is closed"),
    ("proceeding_deadline_entries", "second", """NEW.kind = 'confirmation' AND NEW.recorded_by =
        (SELECT recorded_by FROM proceeding_deadlines WHERE id = NEW.deadline_id)""", "Deadline needs a second person"),
    ("proceeding_deadline_entries", "order", f"""NEW.kind = 'completion' AND NOT {_has("'confirmation', 'missed'")}
        OR NEW.kind IN ('confirmation', 'cancellation') AND {_has("'missed'")}""", "Deadline entry is not possible"),
)


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    times = "recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
    person = f"recorded_by TEXT NOT NULL, {times}"
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS proceedings (
            id TEXT PRIMARY KEY, number TEXT NOT NULL UNIQUE, dispute_id TEXT NOT NULL REFERENCES disputes(id),
            kind TEXT NOT NULL CHECK (kind IN ('arbitration', 'supervision', 'lawsuit')), instance INTEGER NOT NULL CHECK (instance BETWEEN 1 AND 3),
            previous_id TEXT UNIQUE REFERENCES proceedings(id), opened_by TEXT NOT NULL CHECK (opened_by IN ('customer', 'insurer')),
            body TEXT NOT NULL, reference TEXT, subject TEXT NOT NULL, received_on TEXT NOT NULL, ruleset TEXT NOT NULL, {person},
            CHECK ((instance = 1) = (previous_id IS NULL) AND (kind = 'lawsuit' OR instance = 1) AND received_on <= effective_at))
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS proceeding_entries (
            id INTEGER PRIMARY KEY, proceeding_id TEXT NOT NULL REFERENCES proceedings(id),
            kind TEXT NOT NULL CHECK (kind IN ('note', 'assignment', 'result', 'effect', 'implementation', 'appeal')),
            topic TEXT CHECK (topic IN ('statement', 'mandate', 'hearing', 'evidence', 'reference', 'other')), content TEXT, occurred_on TEXT, assignee TEXT,
            outcome TEXT CHECK (outcome IN ('granted', 'partly_granted', 'rejected', 'settled', 'objection', 'no_objection', 'withdrawn', 'dismissed')),
            basis TEXT CHECK (basis IN ('accepted', 'declined', 'binding', 'provisional', 'final')), remedy TEXT, remedy_details TEXT,
            ends INTEGER NOT NULL CHECK (ends IN (0, 1)), ruleset TEXT NOT NULL, {person},
            CHECK ((kind = 'note') = (topic IS NOT NULL) AND (kind = 'assignment') = (assignee IS NOT NULL) AND (kind = 'result') = (outcome IS NOT NULL)
                   AND (kind = 'effect') = (basis IS NOT NULL) AND (kind IN ('note', 'result', 'effect')) = (occurred_on IS NOT NULL)
                   AND (kind = 'assignment') = (content IS NULL) AND (kind = 'implementation' OR remedy IS NULL)
                   AND (remedy IS NULL) = (remedy_details IS NULL) AND (kind = 'appeal') <= (ends = 1) AND (kind IN ('note', 'assignment')) <= (ends = 0)))
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS proceeding_deadlines (
            id INTEGER PRIMARY KEY, proceeding_id TEXT NOT NULL REFERENCES proceedings(id), label TEXT NOT NULL, due_on TEXT NOT NULL,
            source TEXT NOT NULL, ruleset TEXT NOT NULL, {person})
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS proceeding_deadline_entries (
            id INTEGER PRIMARY KEY, deadline_id INTEGER NOT NULL REFERENCES proceeding_deadlines(id),
            kind TEXT NOT NULL CHECK (kind IN ('confirmation', 'reminder', 'missed', 'completion', 'cancellation')), content TEXT, occurred_on TEXT,
            days INTEGER, ruleset TEXT NOT NULL, {person},
            CHECK ((kind = 'reminder') = (days IS NOT NULL) AND (kind IN ('completion', 'cancellation')) = (content IS NOT NULL)
                   AND (kind = 'completion') = (occurred_on IS NOT NULL)))
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS proceeding_costs (
            id INTEGER PRIMARY KEY, proceeding_id TEXT NOT NULL REFERENCES proceedings(id),
            kind TEXT NOT NULL CHECK (kind IN ('court', 'own_lawyer', 'opponent', 'expert', 'arbitration', 'other', 'reimbursement')),
            amount TEXT NOT NULL CHECK (CAST(amount AS REAL) > 0), currency TEXT NOT NULL, incurred_on TEXT NOT NULL, description TEXT NOT NULL, {person})
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS proceeding_reserves (
            id INTEGER PRIMARY KEY, proceeding_id TEXT NOT NULL REFERENCES proceedings(id), amount TEXT NOT NULL CHECK (CAST(amount AS REAL) >= 0),
            currency TEXT NOT NULL, basis TEXT NOT NULL CHECK (basis IN ('flat', 'ended')), ruleset TEXT NOT NULL, {times})
    """)
    db.execute("CREATE INDEX IF NOT EXISTS proceedings_dispute ON proceedings(dispute_id)")
    for table in ("proceeding_entries", "proceeding_deadlines", "proceeding_costs", "proceeding_reserves"):
        db.execute(f"CREATE INDEX IF NOT EXISTS {table}_proceeding ON {table}(proceeding_id, id)")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS proceeding_entries_one_end ON proceeding_entries(proceeding_id) WHERE ends = 1")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS proceeding_deadline_entries_once
        ON proceeding_deadline_entries(deadline_id, kind, COALESCE(days, -1))""")
    ensure_temporal(db, TABLES)
    for table, personal in _PERSONAL.items():
        former._finalize(db, table, personal, "Proceeding record is final")
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table}
            BEGIN SELECT RAISE(ABORT, 'Proceeding record is final'); END
        """)
    for table, name, condition, message in _CHECKS:
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS {table}_{name} BEFORE INSERT ON {table} WHEN {condition}
            BEGIN SELECT RAISE(ABORT, '{message}'); END
        """)
