"""Postfach: Anliegen mit unveränderlichen Einträgen, Lesestand und Dateianhänge samt Prüfergebnis."""
from ..temporal import ensure_temporal

TABLES = ("conversations", "attachments", "attachment_checks", "conversation_entries", "conversation_reads")
_TIMES = {"technical_valid_from", "technical_valid_to", "business_valid_from", "business_valid_to"}
# Diese Angaben ersetzt nur der Löschlauf.
_PERSONAL = {"conversations": {"subject", "recorded_by"}, "conversation_entries": {"content", "recorded_by"},
             "conversation_reads": {"recorded_by"}, "attachments": {"file_name", "sha256", "recorded_by"}}


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
            topic TEXT NOT NULL CHECK (topic IN ('general', 'contract', 'claim', 'invoice')),
            policy_id TEXT REFERENCES issued_policies(id), claim_id TEXT REFERENCES claims(id), invoice_id TEXT REFERENCES invoices(id),
            subject TEXT NOT NULL, ruleset TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((topic = 'general') = (policy_id IS NULL) AND (topic = 'claim') = (claim_id IS NOT NULL)
                   AND (topic = 'invoice') = (invoice_id IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS conversations_customer ON conversations(customer_id);
        CREATE TABLE IF NOT EXISTS attachments (
            id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
            claim_id TEXT REFERENCES claims(id), conversation_id TEXT REFERENCES conversations(id),
            sender TEXT NOT NULL CHECK (sender IN ('customer', 'insurer')), file_name TEXT NOT NULL, media_type TEXT NOT NULL,
            size INTEGER NOT NULL CHECK (size > 0), sha256 TEXT NOT NULL, ruleset TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((claim_id IS NULL) <> (conversation_id IS NULL))
        );
        CREATE INDEX IF NOT EXISTS attachments_customer ON attachments(customer_id, recorded_at);
        CREATE INDEX IF NOT EXISTS attachments_claim ON attachments(claim_id);
        CREATE TABLE IF NOT EXISTS attachment_checks (
            attachment_id TEXT PRIMARY KEY REFERENCES attachments(id), outcome TEXT NOT NULL CHECK (outcome IN ('released', 'blocked')),
            reason TEXT NOT NULL, scanner TEXT, ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS conversation_entries (
            id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id),
            kind TEXT NOT NULL CHECK (kind IN ('message', 'file', 'note', 'assignment', 'escalation', 'closure')),
            sender TEXT NOT NULL CHECK (sender IN ('customer', 'insurer', 'rule')), content TEXT, assignee TEXT,
            attachment_id TEXT UNIQUE REFERENCES attachments(id), ruleset TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((kind IN ('message', 'note', 'closure')) = (content IS NOT NULL) AND (kind = 'file') = (attachment_id IS NOT NULL)
                   AND (kind = 'assignment') = (assignee IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS conversation_entries_conversation ON conversation_entries(conversation_id, id);
        CREATE TABLE IF NOT EXISTS conversation_reads (
            id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id),
            entry_id INTEGER NOT NULL REFERENCES conversation_entries(id),
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, UNIQUE (conversation_id, entry_id)
        );
    """)
    ensure_temporal(db, TABLES)
    for table in TABLES:
        final = [row[1] for row in db.execute(f"PRAGMA table_info({table})") if row[1] not in _TIMES | _PERSONAL.get(table, set())]
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS {table}_are_final BEFORE UPDATE OF {', '.join(final)} ON {table}
            BEGIN SELECT RAISE(ABORT, 'Mailbox record is final'); END
        """)
