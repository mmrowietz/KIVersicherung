"""Einsprüche mit unveränderlichen Einträgen. Schreiben zu Anträgen kennen zusätzlich die Bestätigung eines Einspruchs."""
from . import v031_application_conclusion as conclusion
from ..temporal import ensure_temporal

TABLES = ("disputes", "dispute_entries")
_TIMES = {"technical_valid_from", "technical_valid_to", "business_valid_from", "business_valid_to"}
# Diese Angaben ersetzt nur der Löschlauf.
_PERSONAL = {"disputes": {"recorded_by"}, "dispute_entries": {"content", "recorded_by"}}
_KINDS = ("claim_decision", "claim_cover", "insurer_cancellation", "request_refusal", "premium_adjustment", "invoice", "dunning_notice",
          "application_refusal", "complaint")
_OPEN = "NOT EXISTS (SELECT 1 FROM dispute_entries e WHERE e.dispute_id = d.id AND e.kind = 'withdrawal')"


def _columns(db, table):
    return [row[1] for row in db.execute(f"PRAGMA table_info({table})")]


def _allow_dispute_letters(db):
    """SQLite ändert eine Prüfregel nur durch Neuaufbau der Tabelle. Auf sie verweist keine andere."""
    if "'dispute'" in db.execute("SELECT sql FROM sqlite_master WHERE name = 'application_letters'").fetchone()[0]:
        return
    db.execute("""
        CREATE TABLE application_letters_new (
            id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
            inquiry_id INTEGER UNIQUE REFERENCES application_inquiries(id), customer_id TEXT REFERENCES customers(id),
            kind TEXT NOT NULL CHECK (kind IN ('identity_code', 'start_code', 'refusal', 'dispute')), title TEXT NOT NULL, content TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            technical_valid_from TEXT, technical_valid_to TEXT, business_valid_from TEXT, business_valid_to TEXT,
            CHECK ((kind IN ('refusal', 'dispute')) = (inquiry_id IS NULL))
        )
    """)
    columns = ", ".join(_columns(db, "application_letters"))
    db.execute(f"INSERT INTO application_letters_new ({columns}) SELECT {columns} FROM application_letters ORDER BY rowid")
    db.execute("DROP TABLE application_letters")
    db.execute("ALTER TABLE application_letters_new RENAME TO application_letters")
    db.execute("CREATE INDEX application_letters_application ON application_letters(application_id)")
    db.execute("CREATE UNIQUE INDEX application_letters_one_refusal ON application_letters(application_id) WHERE kind = 'refusal'")
    ensure_temporal(db, ("application_letters",))
    _finalize(db, "application_letters", conclusion._PERSONAL["application_letters"], "Application record is final")


def _finalize(db, table, personal, message):
    final = [name for name in _columns(db, table) if name not in _TIMES | personal]
    db.execute(f"""
        CREATE TRIGGER IF NOT EXISTS {table}_are_final BEFORE UPDATE OF {', '.join(final)} ON {table}
        BEGIN SELECT RAISE(ABORT, '{message}'); END
    """)


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    _allow_dispute_letters(db)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS disputes (
            id TEXT PRIMARY KEY, number TEXT NOT NULL UNIQUE, customer_id TEXT REFERENCES customers(id),
            policy_id TEXT REFERENCES issued_policies(id), application_id TEXT REFERENCES applications(id), claim_id TEXT REFERENCES claims(id),
            decision_kind TEXT NOT NULL CHECK (decision_kind IN ({', '.join(f"'{kind}'" for kind in _KINDS)})), decision_id TEXT NOT NULL,
            received_on TEXT NOT NULL, ruleset TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((decision_kind = 'application_refusal') = (application_id IS NOT NULL) AND (application_id IS NULL) = (policy_id IS NOT NULL)
                   AND (application_id IS NOT NULL OR customer_id IS NOT NULL)
                   AND (decision_kind IN ('claim_decision', 'claim_cover')) = (claim_id IS NOT NULL) AND received_on <= effective_at)
        )
    """)
    for column in ("customer_id", "policy_id", "application_id"):
        db.execute(f"CREATE INDEX IF NOT EXISTS disputes_{column} ON disputes({column})")
    db.execute("CREATE INDEX IF NOT EXISTS disputes_decision ON disputes(decision_kind, decision_id)")
    db.execute("""
        CREATE TABLE IF NOT EXISTS dispute_entries (
            id INTEGER PRIMARY KEY, dispute_id TEXT NOT NULL REFERENCES disputes(id),
            kind TEXT NOT NULL CHECK (kind IN ('statement', 'withdrawal', 'assignment', 'escalation')),
            sender TEXT NOT NULL CHECK (sender IN ('customer', 'insurer', 'rule')), content TEXT,
            channel TEXT CHECK (channel IN ('portal', 'letter', 'email', 'phone', 'mailbox')), received_on TEXT, assignee TEXT,
            ruleset TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((kind IN ('statement', 'withdrawal')) = (sender = 'customer') AND (sender = 'customer') = (channel IS NOT NULL)
                   AND (sender = 'customer') = (received_on IS NOT NULL) AND (kind = 'assignment') = (assignee IS NOT NULL)
                   AND (kind = 'statement') <= (content IS NOT NULL) AND (kind IN ('statement', 'withdrawal') OR content IS NULL))
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS dispute_entries_dispute ON dispute_entries(dispute_id, id)")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS dispute_entries_one_withdrawal ON dispute_entries(dispute_id) WHERE kind = 'withdrawal'")
    ensure_temporal(db, TABLES)
    db.execute(f"""
        CREATE TRIGGER IF NOT EXISTS disputes_one_open BEFORE INSERT ON disputes
        WHEN EXISTS (SELECT 1 FROM disputes d WHERE d.decision_kind = NEW.decision_kind AND d.decision_id = NEW.decision_id AND {_OPEN})
        BEGIN SELECT RAISE(ABORT, 'Decision is already disputed'); END
    """)
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS dispute_entries_end BEFORE INSERT ON dispute_entries
        WHEN EXISTS (SELECT 1 FROM dispute_entries WHERE dispute_id = NEW.dispute_id AND kind = 'withdrawal')
        BEGIN SELECT RAISE(ABORT, 'Dispute has ended'); END
    """)
    for table in TABLES:
        _finalize(db, table, _PERSONAL[table], "Dispute record is final")
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table}
            BEGIN SELECT RAISE(ABORT, 'Dispute record is final'); END
        """)
