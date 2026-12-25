"""Automatischer Abschluss: Kanal und Antwort, Nachweise mit Code, Schreiben zum Antrag und verschobener Beginn."""
from ..temporal import ensure_temporal

TABLES = ("application_intakes", "application_inquiries", "application_inquiry_results", "application_inquiry_attempts",
          "application_letters", "application_start_changes")
_TIMES = {"technical_valid_from", "technical_valid_to", "business_valid_from", "business_valid_to"}
_PERSONAL = {"application_letters": {"title", "content"}}  # Den Text ersetzt nur der Löschlauf.


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS application_intakes (
            application_id TEXT PRIMARY KEY REFERENCES applications(id), channel TEXT NOT NULL CHECK (channel IN ('public', 'internal')),
            existing_customer INTEGER NOT NULL CHECK (existing_customer IN (0, 1)),
            ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS application_inquiries (
            id INTEGER PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
            kind TEXT NOT NULL CHECK (kind IN ('identity', 'start')), customer_id TEXT REFERENCES customers(id),
            salt TEXT, code_hash TEXT, deadline TEXT NOT NULL,
            ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((salt IS NULL) = (code_hash IS NULL)), CHECK (code_hash IS NULL OR customer_id IS NOT NULL)
        );
        CREATE INDEX IF NOT EXISTS application_inquiries_application ON application_inquiries(application_id);
        CREATE TABLE IF NOT EXISTS application_inquiry_results (
            id INTEGER PRIMARY KEY, inquiry_id INTEGER NOT NULL UNIQUE REFERENCES application_inquiries(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('proven', 'expired', 'obsolete')),
            method TEXT CHECK (method IN ('code', 'portal')), recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((outcome = 'proven') = (method IS NOT NULL))
        );
        CREATE TABLE IF NOT EXISTS application_inquiry_attempts (
            id INTEGER PRIMARY KEY, inquiry_id INTEGER NOT NULL REFERENCES application_inquiries(id),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS application_inquiry_attempts_inquiry ON application_inquiry_attempts(inquiry_id);
        CREATE TABLE IF NOT EXISTS application_letters (
            id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
            inquiry_id INTEGER UNIQUE REFERENCES application_inquiries(id), customer_id TEXT REFERENCES customers(id),
            kind TEXT NOT NULL CHECK (kind IN ('identity_code', 'start_code', 'refusal')), title TEXT NOT NULL, content TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, CHECK ((kind = 'refusal') = (inquiry_id IS NULL))
        );
        CREATE INDEX IF NOT EXISTS application_letters_application ON application_letters(application_id);
        CREATE UNIQUE INDEX IF NOT EXISTS application_letters_one_refusal ON application_letters(application_id) WHERE kind = 'refusal';
        CREATE TABLE IF NOT EXISTS application_start_changes (
            id INTEGER PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
            inquiry_id INTEGER NOT NULL UNIQUE REFERENCES application_inquiries(id),
            calculation_id INTEGER NOT NULL REFERENCES application_calculations(id),
            previous_start TEXT NOT NULL, new_start TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS application_start_changes_application ON application_start_changes(application_id);
        CREATE TRIGGER IF NOT EXISTS application_inquiries_one_open BEFORE INSERT ON application_inquiries
        WHEN EXISTS (SELECT 1 FROM application_inquiries i WHERE i.application_id = NEW.application_id
                     AND NOT EXISTS (SELECT 1 FROM application_inquiry_results r WHERE r.inquiry_id = i.id))
        BEGIN SELECT RAISE(ABORT, 'Application already has an open inquiry'); END;
    """)
    ensure_temporal(db, TABLES)
    for table in TABLES:
        final = [row[1] for row in db.execute(f"PRAGMA table_info({table})") if row[1] not in _TIMES | _PERSONAL.get(table, set())]
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS {table}_are_final BEFORE UPDATE OF {', '.join(final)} ON {table}
            BEGIN SELECT RAISE(ABORT, 'Application record is final'); END
        """)
