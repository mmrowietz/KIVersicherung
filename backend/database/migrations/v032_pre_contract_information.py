"""Unterlagen vor dem Antrag und die Zustimmungen, mit denen der Kunde ihn stellt."""
from ..temporal import ensure_temporal

TABLES = ("application_information", "application_consents")
_TIMES = {"technical_valid_from", "technical_valid_to", "business_valid_from", "business_valid_to"}


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS application_information (
            id TEXT PRIMARY KEY, product_id TEXT NOT NULL, product_version TEXT NOT NULL,
            start_at TEXT NOT NULL, end_at TEXT, payment_frequency TEXT NOT NULL, premium TEXT NOT NULL, currency TEXT NOT NULL,
            early_start INTEGER NOT NULL CHECK (early_start IN (0, 1)), withdrawal_until TEXT NOT NULL,
            content TEXT NOT NULL, sha256 TEXT NOT NULL, ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS application_information_recorded ON application_information(recorded_at);
        CREATE TABLE IF NOT EXISTS application_consents (
            application_id TEXT PRIMARY KEY REFERENCES applications(id),
            information_id TEXT NOT NULL UNIQUE REFERENCES application_information(id),
            early_start INTEGER NOT NULL CHECK (early_start IN (0, 1)),
            ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
    """)
    ensure_temporal(db, TABLES)
    for table in TABLES:
        final = [row[1] for row in db.execute(f"PRAGMA table_info({table})") if row[1] not in _TIMES]
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS {table}_are_final BEFORE UPDATE OF {', '.join(final)} ON {table}
            BEGIN SELECT RAISE(ABORT, 'Application record is final'); END
        """)
