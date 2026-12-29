"""Zweiter Faktor im Kundenportal, Schreiben an Kunden ohne Vertragsbezug und Regelentscheidungen zu einem Kunden.

Codes stehen nur als Hashwert mit Salz im Bestand. Eine Bestätigung gehört zu einer Sitzung, gespeichert ist nur ein abgeleiteter Wert.
"""
from ..temporal import ensure_temporal

TABLES = ("portal_confirmation_codes", "portal_confirmation_entries", "security_notices", "customer_letters")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS portal_confirmation_codes (
            id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id), version_id INTEGER NOT NULL REFERENCES customer_versions(id),
            channel TEXT NOT NULL CHECK (channel IN ('mail', 'letter')), session_ref TEXT, salt TEXT, code_hash TEXT,
            outcome TEXT NOT NULL CHECK (outcome IN ('sent', 'failed')), ruleset TEXT NOT NULL, expires_at TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS portal_confirmation_codes_customer ON portal_confirmation_codes(customer_id, recorded_at);
        CREATE TABLE IF NOT EXISTS portal_confirmation_entries (
            id INTEGER PRIMARY KEY, code_id TEXT NOT NULL REFERENCES portal_confirmation_codes(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('confirmed', 'wrong')), session_ref TEXT, confirmed_until TEXT, ruleset TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, CHECK ((outcome = 'confirmed') = (confirmed_until IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS portal_confirmation_entries_code ON portal_confirmation_entries(code_id);
        CREATE INDEX IF NOT EXISTS portal_confirmation_entries_session ON portal_confirmation_entries(session_ref) WHERE outcome = 'confirmed';
        CREATE UNIQUE INDEX IF NOT EXISTS portal_confirmed_once ON portal_confirmation_entries(code_id) WHERE outcome = 'confirmed';
        CREATE TABLE IF NOT EXISTS security_notices (
            id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id), version_id INTEGER NOT NULL REFERENCES customer_versions(id),
            occasion TEXT NOT NULL, outcome TEXT NOT NULL CHECK (outcome IN ('sent', 'failed')), template TEXT NOT NULL, ruleset TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS security_notices_customer ON security_notices(customer_id, recorded_at);
        CREATE TABLE IF NOT EXISTS customer_letters (
            id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id), kind TEXT NOT NULL, title TEXT NOT NULL, content TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS customer_letters_customer ON customer_letters(customer_id, recorded_at);
    """)
    if "customer_id" not in {row[1] for row in db.execute("PRAGMA table_info(rule_decisions)")}:
        db.execute("ALTER TABLE rule_decisions ADD COLUMN customer_id TEXT REFERENCES customers(id)")
    # Wer eine Begründung schrieb, entscheidet über ihre Herausgabe. Zu früheren Einträgen ist das unbekannt.
    if "recorded_by" not in {row[1] for row in db.execute("PRAGMA table_info(customer_change_reasons)")}:
        db.execute("ALTER TABLE customer_change_reasons ADD COLUMN recorded_by TEXT")
    db.execute("CREATE INDEX IF NOT EXISTS rule_decisions_customer ON rule_decisions(customer_id) WHERE customer_id IS NOT NULL")
    db.execute("CREATE INDEX IF NOT EXISTS customer_versions_birth_date ON customer_versions(birth_date)")  # Suche nach Dubletten
    ensure_temporal(db, TABLES)
    # Der Kunde einer Entscheidung ist so endgültig wie ihr Ergebnis. Der Auslöser aus v050 nennt weiter die übrigen Spalten.
    db.executescript("""
        CREATE TRIGGER IF NOT EXISTS rule_decision_customer_is_final BEFORE UPDATE OF customer_id ON rule_decisions
        BEGIN SELECT RAISE(ABORT, 'Rule decision is final'); END;
        CREATE TRIGGER IF NOT EXISTS portal_confirmation_code_is_final
        BEFORE UPDATE OF customer_id, version_id, channel, outcome, ruleset, expires_at, recorded_at, effective_at ON portal_confirmation_codes
        BEGIN SELECT RAISE(ABORT, 'Confirmation code is final'); END;
        CREATE TRIGGER IF NOT EXISTS portal_confirmation_entry_is_final
        BEFORE UPDATE OF code_id, outcome, confirmed_until, ruleset, recorded_at, effective_at ON portal_confirmation_entries
        BEGIN SELECT RAISE(ABORT, 'Confirmation entry is final'); END;
        CREATE TRIGGER IF NOT EXISTS security_notice_is_final
        BEFORE UPDATE OF customer_id, version_id, occasion, outcome, template, ruleset, recorded_at, effective_at ON security_notices
        BEGIN SELECT RAISE(ABORT, 'Security notice is final'); END;
        CREATE TRIGGER IF NOT EXISTS customer_letter_is_final BEFORE UPDATE OF customer_id, kind, title, recorded_at, effective_at ON customer_letters
        BEGIN SELECT RAISE(ABORT, 'Customer letter is final'); END;
    """)
