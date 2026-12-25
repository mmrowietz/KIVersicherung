"""Hinweise per E-Mail: Einstellung je Kunde, Versuche und der Hinweis hinter einer Zustellung im Portal."""
from ..temporal import ensure_temporal

TABLES = ("mail_preferences", "mail_notices")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS mail_preferences (
            id INTEGER PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
            enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)), channel TEXT NOT NULL CHECK (channel IN ('portal', 'internal')),
            reason TEXT, ruleset TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((channel = 'internal') = (reason IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS mail_preferences_customer ON mail_preferences(customer_id, id);
        CREATE TABLE IF NOT EXISTS mail_notices (
            id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
            version_id INTEGER NOT NULL REFERENCES customer_versions(id),
            occasion TEXT NOT NULL CHECK (occasion IN ('document', 'message')), outcome TEXT NOT NULL CHECK (outcome IN ('sent', 'failed')),
            template TEXT NOT NULL, ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS mail_notices_customer ON mail_notices(customer_id, recorded_at);
    """)
    if "notice_id" not in {row[1] for row in db.execute("PRAGMA table_info(document_delivery_attempts)")}:
        db.execute("ALTER TABLE document_delivery_attempts ADD COLUMN notice_id TEXT REFERENCES mail_notices(id)")
    ensure_temporal(db, TABLES)
    db.executescript("""
        CREATE TRIGGER IF NOT EXISTS mail_preference_is_final
        BEFORE UPDATE OF customer_id, enabled, channel, ruleset, recorded_at, effective_at ON mail_preferences
        BEGIN SELECT RAISE(ABORT, 'Mail preference is final'); END;
        CREATE TRIGGER IF NOT EXISTS mail_notice_is_final
        BEFORE UPDATE OF customer_id, version_id, occasion, outcome, template, ruleset, recorded_at, effective_at ON mail_notices
        BEGIN SELECT RAISE(ABORT, 'Mail notice is final'); END;
        CREATE TRIGGER IF NOT EXISTS delivery_notice_is_final BEFORE UPDATE OF notice_id ON document_delivery_attempts
        BEGIN SELECT RAISE(ABORT, 'Delivery attempt is final'); END;
        CREATE TRIGGER IF NOT EXISTS delivery_needs_a_sent_notice BEFORE INSERT ON document_delivery_attempts
        WHEN NEW.notice_id IS NOT NULL AND (NEW.channel <> 'portal' OR (SELECT outcome FROM mail_notices WHERE id = NEW.notice_id) <> 'sent')
        BEGIN SELECT RAISE(ABORT, 'Notice was not sent'); END;
    """)
