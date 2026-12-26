"""Bestätigte E-Mail-Adressen, unzustellbare E-Mails und der Versand per Post, den eine unzustellbare E-Mail nach sich zieht.

Bestätigung und Rückmeldung gehören zu einer Fassung der Kundendaten. Die Adresse selbst wird nicht kopiert.
"""
from ..temporal import ensure_temporal

TABLES = ("mail_codes", "mail_code_entries", "mail_returns", "document_postal_attempts")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS mail_codes (
            id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id), version_id INTEGER NOT NULL REFERENCES customer_versions(id),
            salt TEXT, code_hash TEXT, outcome TEXT NOT NULL CHECK (outcome IN ('sent', 'failed')), template TEXT NOT NULL, ruleset TEXT NOT NULL,
            expires_at TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS mail_codes_customer ON mail_codes(customer_id, recorded_at);
        CREATE TABLE IF NOT EXISTS mail_code_entries (
            id INTEGER PRIMARY KEY, code_id TEXT NOT NULL REFERENCES mail_codes(id), outcome TEXT NOT NULL CHECK (outcome IN ('confirmed', 'wrong')),
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS mail_code_entries_code ON mail_code_entries(code_id);
        CREATE UNIQUE INDEX IF NOT EXISTS mail_code_confirmed_once ON mail_code_entries(code_id) WHERE outcome = 'confirmed';
        CREATE TABLE IF NOT EXISTS mail_returns (
            id INTEGER PRIMARY KEY, notice_id TEXT UNIQUE REFERENCES mail_notices(id), code_id TEXT UNIQUE REFERENCES mail_codes(id),
            ruleset TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((notice_id IS NULL) <> (code_id IS NULL))
        );
        CREATE TABLE IF NOT EXISTS document_postal_attempts (
            id INTEGER PRIMARY KEY, attempt_id INTEGER NOT NULL REFERENCES document_delivery_attempts(id), return_id INTEGER NOT NULL REFERENCES mail_returns(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('delivered', 'failed')), ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE UNIQUE INDEX IF NOT EXISTS document_posted_once ON document_postal_attempts(attempt_id) WHERE outcome = 'delivered';
        CREATE INDEX IF NOT EXISTS document_postal_attempts_attempt ON document_postal_attempts(attempt_id);
        CREATE INDEX IF NOT EXISTS document_delivery_attempts_notice ON document_delivery_attempts(notice_id) WHERE notice_id IS NOT NULL;
    """)
    ensure_temporal(db, TABLES)
    db.executescript("""
        CREATE TRIGGER IF NOT EXISTS mail_code_is_final
        BEFORE UPDATE OF customer_id, version_id, outcome, template, ruleset, expires_at, recorded_at, effective_at ON mail_codes
        BEGIN SELECT RAISE(ABORT, 'Mail code is final'); END;
        CREATE TRIGGER IF NOT EXISTS mail_code_entry_is_final BEFORE UPDATE OF code_id, outcome, recorded_at, effective_at ON mail_code_entries
        BEGIN SELECT RAISE(ABORT, 'Mail code entry is final'); END;
        CREATE TRIGGER IF NOT EXISTS mail_return_is_final BEFORE UPDATE OF notice_id, code_id, ruleset, recorded_at, effective_at ON mail_returns
        BEGIN SELECT RAISE(ABORT, 'Mail return is final'); END;
        CREATE TRIGGER IF NOT EXISTS mail_return_needs_a_sent_mail BEFORE INSERT ON mail_returns
        WHEN COALESCE((SELECT outcome FROM mail_notices WHERE id = NEW.notice_id), (SELECT outcome FROM mail_codes WHERE id = NEW.code_id)) IS NOT 'sent'
        BEGIN SELECT RAISE(ABORT, 'Mail was not sent'); END;
        CREATE TRIGGER IF NOT EXISTS document_postal_attempt_is_final BEFORE UPDATE OF attempt_id, return_id, outcome, ruleset, recorded_at, effective_at ON document_postal_attempts
        BEGIN SELECT RAISE(ABORT, 'Postal attempt is final'); END;
        CREATE TRIGGER IF NOT EXISTS document_post_needs_a_returned_hint BEFORE INSERT ON document_postal_attempts
        WHEN (SELECT notice_id FROM document_delivery_attempts WHERE id = NEW.attempt_id AND outcome = 'delivered') IS NOT (SELECT notice_id FROM mail_returns WHERE id = NEW.return_id)
            OR (SELECT notice_id FROM mail_returns WHERE id = NEW.return_id) IS NULL
        BEGIN SELECT RAISE(ABORT, 'Hint did not return'); END;
    """)
