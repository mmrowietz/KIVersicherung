"""Vorbereitung der Post: Hinweise und Einordnung von Nachrichten, Läufe der KI, Antworten sowie Schreiben mit ihren möglichen Fristen."""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal

_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_PLACE = "start INTEGER NOT NULL CHECK (start >= 0), length INTEGER NOT NULL CHECK (length > 0)"
_CONFIDENCE = "confidence TEXT CHECK (confidence IN ('low', 'medium', 'high'))"
# Texte und die Prüfsumme der Eingabe darf nur ein Löschlauf ersetzen.
_TABLES = {
    "message_reviews": (f"""
        id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id), entry_id INTEGER NOT NULL REFERENCES conversation_entries(id),
        matters TEXT NOT NULL, urgent INTEGER NOT NULL CHECK (urgent IN (0, 1)), reason TEXT, ruleset TEXT NOT NULL, {_TIME}""", {"reason"}),
    "proceeding_letters": (f"""
        id INTEGER PRIMARY KEY, proceeding_id TEXT NOT NULL REFERENCES proceedings(id), sender TEXT NOT NULL, received_on TEXT NOT NULL, served_on TEXT NOT NULL,
        content TEXT NOT NULL, ruleset TEXT NOT NULL, {_TIME}, CHECK (served_on <= received_on AND received_on <= effective_at)""", {"sender", "content"}),
    "reading_runs": (f"""
        id INTEGER PRIMARY KEY, application TEXT NOT NULL CHECK (application IN ('message-triage', 'letter-reading')),
        conversation_id TEXT REFERENCES conversations(id), entry_id INTEGER REFERENCES conversation_entries(id), letter_id INTEGER REFERENCES proceeding_letters(id),
        ruleset TEXT NOT NULL, input TEXT NOT NULL, input_sha256 TEXT NOT NULL CHECK (length(input_sha256) = 64), invented INTEGER NOT NULL CHECK (invented = 1), {_TIME},
        CHECK ((application = 'letter-reading') = (letter_id IS NOT NULL) AND (letter_id IS NULL) = (conversation_id IS NOT NULL)
               AND (conversation_id IS NULL) = (entry_id IS NULL))""", {"input", "input_sha256"}),
    "reading_results": (f"""
        run_id INTEGER PRIMARY KEY REFERENCES reading_runs(id), outcome TEXT NOT NULL CHECK (outcome IN ('completed', 'rejected_output', 'failed')),
        model TEXT NOT NULL, milliseconds INTEGER NOT NULL CHECK (milliseconds >= 0), detail TEXT, {_TIME}, CHECK (outcome = 'completed' OR detail IS NOT NULL)""", {"detail"}),
    "message_marks": (f"""
        id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id), entry_id INTEGER NOT NULL REFERENCES conversation_entries(id),
        matter TEXT NOT NULL, origin TEXT NOT NULL CHECK (origin IN ('rule', 'model')), run_id INTEGER REFERENCES reading_runs(id),
        part TEXT NOT NULL CHECK (part IN ('subject', 'content')), {_PLACE}, {_CONFIDENCE}, ruleset TEXT NOT NULL, {_TIME},
        CHECK ((origin = 'model') = (run_id IS NOT NULL) AND (origin = 'model') = (confidence IS NOT NULL))""", set()),
    "message_answers": (f"""
        run_id INTEGER PRIMARY KEY REFERENCES reading_runs(id), conversation_id TEXT NOT NULL REFERENCES conversations(id), questions TEXT NOT NULL, facts TEXT NOT NULL,
        content TEXT, refusal TEXT, entry_id INTEGER UNIQUE REFERENCES conversation_entries(id), ruleset TEXT NOT NULL, {_TIME},
        CHECK ((entry_id IS NULL) = (refusal IS NOT NULL) AND (entry_id IS NULL OR content IS NOT NULL))""", {"facts", "content"}),
    "proceeding_letter_findings": (f"""
        id INTEGER PRIMARY KEY, letter_id INTEGER NOT NULL REFERENCES proceeding_letters(id), run_id INTEGER REFERENCES reading_runs(id),
        code TEXT NOT NULL CHECK (code IN ('date', 'period', 'mention', 'reference', 'deadline', 'hearing')), label TEXT, due_on TEXT, {_PLACE}, {_CONFIDENCE},
        ruleset TEXT NOT NULL, {_TIME}, CHECK ((run_id IS NULL) = (code IN ('date', 'period', 'mention')) AND (run_id IS NULL) = (confidence IS NULL)
               AND (code IN ('deadline', 'hearing')) = (label IS NOT NULL))""", {"label"}),
    "proceeding_letter_checks": (f"""
        id INTEGER PRIMARY KEY, letter_id INTEGER NOT NULL REFERENCES proceeding_letters(id), finding_id INTEGER UNIQUE REFERENCES proceeding_letter_findings(id),
        outcome TEXT NOT NULL CHECK (outcome IN ('deadline', 'dismissed', 'done')), deadline_id INTEGER REFERENCES proceeding_deadlines(id), reason TEXT, {_TIME},
        CHECK ((outcome = 'done') = (finding_id IS NULL) AND (outcome = 'deadline') = (deadline_id IS NOT NULL) AND (outcome = 'dismissed') = (reason IS NOT NULL))""", {"reason"}),
}
TABLES = tuple(_TABLES)


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, (columns, _) in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, TABLES)
    for table, (_, personal) in _TABLES.items():
        _finalize(db, table, personal, "Prepared mail is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Prepared mail is final'); END")
    # Kein Verfahren endet mit einem Schreiben, das niemand zu Ende geprüft hat.
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS proceeding_entries_letters BEFORE INSERT ON proceeding_entries WHEN NEW.ends = 1 AND EXISTS (
            SELECT 1 FROM proceeding_letters l WHERE l.proceeding_id = NEW.proceeding_id
            AND NOT EXISTS (SELECT 1 FROM proceeding_letter_checks c WHERE c.letter_id = l.id AND c.outcome = 'done'))
        BEGIN SELECT RAISE(ABORT, 'Proceeding has open letters'); END""")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS message_marks_rule ON message_marks(entry_id, matter) WHERE origin = 'rule'")
    for table, column in (("message_marks", "conversation_id"), ("message_reviews", "conversation_id"), ("message_answers", "conversation_id"), ("reading_runs", "conversation_id"),
                          ("reading_runs", "letter_id"), ("proceeding_letters", "proceeding_id"), ("proceeding_letter_findings", "letter_id"), ("proceeding_letter_checks", "letter_id")):
        db.execute(f"CREATE INDEX IF NOT EXISTS {table}_{column} ON {table}({column})")
