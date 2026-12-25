"""Bewertung und Entscheidung über Einsprüche, Rückfragen und Zwischenbescheide, Rücknahme einer Beitragsanpassung.

Die Datenbank prüft selbst, dass niemand über den Einspruch gegen eine eigene Entscheidung entscheidet und dass die Prüfpunkte vollständig sind.
"""
from . import v035_disputes as former
from ..temporal import ensure_temporal

TABLES = ("dispute_assessments", "dispute_assessment_points", "dispute_decisions")
OUTCOMES = "('granted', 'partly_granted', 'rejected', 'settled')"
_PERSONAL = {"dispute_assessments": {"summary"}, "dispute_assessment_points": {"evidence"}, "dispute_decisions": {"remedy_details"}}
_ENDED = "e.kind IN ('withdrawal', 'decision')"


def _allow_new_entries(db):
    """SQLite ändert eine Prüfregel nur durch Neuaufbau der Tabelle. Auf sie verweist noch keine andere."""
    if "'interim'" in db.execute("SELECT sql FROM sqlite_master WHERE name = 'dispute_entries'").fetchone()[0]:
        return
    db.execute("DROP TRIGGER disputes_one_open")  # Verweist auf die alte Tabelle.
    db.execute("""
        CREATE TABLE dispute_entries_new (
            id INTEGER PRIMARY KEY, dispute_id TEXT NOT NULL REFERENCES disputes(id),
            kind TEXT NOT NULL CHECK (kind IN ('statement', 'withdrawal', 'assignment', 'escalation', 'question', 'interim', 'decision')),
            sender TEXT NOT NULL CHECK (sender IN ('customer', 'insurer', 'rule')), content TEXT,
            channel TEXT CHECK (channel IN ('portal', 'letter', 'email', 'phone', 'mailbox')), received_on TEXT, assignee TEXT,
            ruleset TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            technical_valid_from TEXT, technical_valid_to TEXT, business_valid_from TEXT, business_valid_to TEXT, due_on TEXT,
            CHECK ((kind IN ('statement', 'withdrawal')) = (sender = 'customer') AND (sender = 'customer') = (channel IS NOT NULL)
                   AND (sender = 'customer') = (received_on IS NOT NULL) AND (kind = 'assignment') = (assignee IS NOT NULL)
                   AND (kind IN ('question', 'interim', 'decision')) <= (sender = 'insurer' AND content IS NOT NULL)
                   AND (kind = 'statement') <= (content IS NOT NULL) AND (kind NOT IN ('assignment', 'escalation') OR content IS NULL)
                   AND (kind = 'interim') = (due_on IS NOT NULL))
        )
    """)
    columns = ", ".join(former._columns(db, "dispute_entries"))
    db.execute(f"INSERT INTO dispute_entries_new ({columns}) SELECT {columns} FROM dispute_entries ORDER BY id")
    db.execute("DROP TRIGGER dispute_entries_stay")
    db.execute("DROP TABLE dispute_entries")
    db.execute("ALTER TABLE dispute_entries_new RENAME TO dispute_entries")


def _guard_entries(db):
    db.execute("CREATE INDEX IF NOT EXISTS dispute_entries_dispute ON dispute_entries(dispute_id, id)")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS dispute_entries_one_end ON dispute_entries(dispute_id) WHERE kind IN ('withdrawal', 'decision')")
    ensure_temporal(db, ("dispute_entries",))
    former._finalize(db, "dispute_entries", former._PERSONAL["dispute_entries"], "Dispute record is final")
    _stay(db, "dispute_entries")
    db.execute(f"""
        CREATE TRIGGER IF NOT EXISTS disputes_one_open BEFORE INSERT ON disputes
        WHEN EXISTS (SELECT 1 FROM disputes d WHERE d.decision_kind = NEW.decision_kind AND d.decision_id = NEW.decision_id
                     AND NOT EXISTS (SELECT 1 FROM dispute_entries e WHERE e.dispute_id = d.id AND {_ENDED}))
        BEGIN SELECT RAISE(ABORT, 'Decision is already disputed'); END
    """)
    db.execute(f"""
        CREATE TRIGGER IF NOT EXISTS dispute_entries_end BEFORE INSERT ON dispute_entries
        WHEN EXISTS (SELECT 1 FROM dispute_entries e WHERE e.dispute_id = NEW.dispute_id AND {_ENDED})
        BEGIN SELECT RAISE(ABORT, 'Dispute has ended'); END
    """)
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS dispute_entries_decided BEFORE INSERT ON dispute_entries
        WHEN NEW.kind = 'decision' AND NOT EXISTS (SELECT 1 FROM dispute_decisions WHERE dispute_id = NEW.dispute_id AND recorded_by = NEW.recorded_by)
        BEGIN SELECT RAISE(ABORT, 'Answer without a decision'); END
    """)


def _stay(db, table):
    db.execute(f"""
        CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table}
        BEGIN SELECT RAISE(ABORT, 'Dispute record is final'); END
    """)


# Wer die angefochtene Entscheidung getroffen oder freigegeben oder schon über einen Einspruch dagegen entschieden hat.
_INVOLVED = """
    SELECT 1 FROM disputes d WHERE d.id = NEW.dispute_id AND NEW.recorded_by IN (
        SELECT recorded_by FROM claim_decisions WHERE d.decision_kind = 'claim_decision' AND id = d.decision_id
        UNION ALL SELECT recorded_by FROM claim_item_assessments WHERE d.decision_kind = 'claim_cover' AND id = d.decision_id
        UNION ALL SELECT recorded_by FROM change_reviews
            WHERE d.decision_kind IN ('insurer_cancellation', 'request_refusal', 'premium_adjustment') AND id = d.decision_id
        UNION ALL SELECT a.recorded_by FROM premium_adjustments a JOIN change_reviews r ON r.adjustment_id = a.id
            WHERE d.decision_kind = 'premium_adjustment' AND r.id = d.decision_id
        UNION ALL SELECT a.recorded_by FROM premium_adjustment_decisions a JOIN change_reviews r ON r.adjustment_id = a.adjustment_id
            WHERE d.decision_kind = 'premium_adjustment' AND r.id = d.decision_id
        UNION ALL SELECT p.recorded_by FROM dispute_decisions p JOIN disputes o ON o.id = p.dispute_id
            WHERE o.decision_kind = d.decision_kind AND o.decision_id = d.decision_id)
"""
_CHECKS = (
    ("uninvolved", f"EXISTS ({_INVOLVED})", "Decided by an involved person"),
    ("open", f"EXISTS (SELECT 1 FROM dispute_entries e WHERE e.dispute_id = NEW.dispute_id AND {_ENDED})", "Dispute has ended"),
    ("assessed", """NOT EXISTS (SELECT 1 FROM dispute_assessments a WHERE a.id = NEW.assessment_id AND a.dispute_id = NEW.dispute_id
        AND a.recorded_by = NEW.recorded_by
        AND a.statement_id = (SELECT MAX(id) FROM dispute_entries WHERE dispute_id = NEW.dispute_id AND kind = 'statement')
        AND a.point_count = (SELECT COUNT(*) FROM dispute_assessment_points WHERE assessment_id = a.id AND result <> 'open'))""",
     "Assessment is missing or incomplete"),
    ("rejection", """NEW.outcome = 'rejected' AND EXISTS (SELECT 1 FROM dispute_assessment_points
        WHERE assessment_id = NEW.assessment_id AND result <> 'met')""", "Rejection contradicts the assessment"),
)


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    db.execute("""INSERT OR IGNORE INTO change_types (code, label, category, recorded_at, effective_at)
        VALUES ('premium_adjustment_reversal', 'Rücknahme einer Beitragsanpassung', 'reversal',
                strftime('%Y-%m-%dT%H:%M:%f', 'now') || '000+00:00', '2026-01-01')""")
    _allow_new_entries(db)
    times = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS dispute_assessments (
            id INTEGER PRIMARY KEY, dispute_id TEXT NOT NULL REFERENCES disputes(id),
            statement_id INTEGER NOT NULL REFERENCES dispute_entries(id), checklist TEXT NOT NULL, point_count INTEGER NOT NULL CHECK (point_count > 0),
            summary TEXT NOT NULL, prospects TEXT NOT NULL CHECK (prospects IN ('good', 'open', 'poor')), amount TEXT,
            recommendation TEXT NOT NULL CHECK (recommendation IN {OUTCOMES}), {times})
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS dispute_assessment_points (
            id INTEGER PRIMARY KEY, assessment_id INTEGER NOT NULL REFERENCES dispute_assessments(id), code TEXT NOT NULL, label TEXT NOT NULL,
            result TEXT NOT NULL CHECK (result IN ('met', 'not_met', 'open')), evidence TEXT NOT NULL, sources TEXT NOT NULL, {times},
            UNIQUE (assessment_id, code))
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS dispute_decisions (
            id INTEGER PRIMARY KEY, dispute_id TEXT NOT NULL UNIQUE REFERENCES disputes(id),
            assessment_id INTEGER NOT NULL UNIQUE REFERENCES dispute_assessments(id), outcome TEXT NOT NULL CHECK (outcome IN {OUTCOMES}),
            remedy TEXT, remedy_details TEXT, agreed_on TEXT, agreed_channel TEXT CHECK (agreed_channel IN ('letter', 'email', 'phone', 'mailbox')),
            ruleset TEXT NOT NULL, {times},
            CHECK ((outcome = 'settled') = (agreed_on IS NOT NULL) AND (agreed_on IS NULL) = (agreed_channel IS NULL)
                   AND (outcome <> 'rejected' OR remedy IS NULL) AND (remedy IS NULL) = (remedy_details IS NULL)))
    """)
    db.execute("CREATE INDEX IF NOT EXISTS dispute_assessments_dispute ON dispute_assessments(dispute_id, id)")
    ensure_temporal(db, TABLES)
    _guard_entries(db)
    for table in TABLES:
        former._finalize(db, table, _PERSONAL[table], "Dispute record is final")
        _stay(db, table)
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS dispute_assessment_points_closed BEFORE INSERT ON dispute_assessment_points
        WHEN EXISTS (SELECT 1 FROM dispute_decisions WHERE assessment_id = NEW.assessment_id)
        BEGIN SELECT RAISE(ABORT, 'Assessment is closed'); END
    """)
    for name, condition, message in _CHECKS:
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS dispute_decisions_{name} BEFORE INSERT ON dispute_decisions WHEN {condition}
            BEGIN SELECT RAISE(ABORT, '{message}'); END
        """)
