"""Rücktritt bei nicht gezahltem Erstbeitrag (§ 37 VVG) sowie Abschläge auf Schäden, deren Prüfung länger als einen Monat dauert (§ 14 Abs. 2 VVG)."""
from . import v030_customer_termination as former
from .v035_disputes import _columns, _finalize
from ..temporal import ensure_temporal

ADDED = "first_premium_rescission"
TABLES = ("claim_advance_requests", "claim_advance_answers")


def _rescission(db):
    db.execute("""INSERT OR IGNORE INTO change_types (code, label, category, recorded_at, effective_at)
        VALUES (?, 'Rücktritt wegen nicht gezahlten Erstbeitrags', 'termination',
                strftime('%Y-%m-%dT%H:%M:%f', 'now') || '000+00:00', '2026-01-01')""", (ADDED,))
    termination, _ = former._rules()
    name = f"change_reviews_{termination.name}_rules"
    for trigger, anchor in (("change_reviews_known_type", "'payment_default'"), (name, "'payment_default'")):
        sql = db.execute("SELECT sql FROM sqlite_master WHERE type = 'trigger' AND name = ?", (trigger,)).fetchone()[0]
        if ADDED in sql:
            continue
        if sql.count(anchor) != 1:
            raise ValueError(f"Unerwarteter Aufbau der Datenbankregel {trigger}.")
        db.execute(f"DROP TRIGGER {trigger}")
        db.execute(sql.replace(anchor, f"{anchor}, '{ADDED}'"))


def _advances(db):
    """Ein Abschlag ist eine Teilleistung, die den Teilschaden nicht abschließt. Zahlung und Freigabe bleiben unverändert."""
    if "advance" not in _columns(db, "claim_decisions"):
        db.execute("ALTER TABLE claim_decisions ADD COLUMN advance INTEGER NOT NULL DEFAULT 0 CHECK (advance = 0 OR (advance = 1 AND outcome = 'partial'))")
    person = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS claim_advance_requests (
            id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id),
            channel TEXT NOT NULL CHECK (channel IN ('customer', 'internal')), ruleset TEXT NOT NULL, {person})
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS claim_advance_answers (
            id INTEGER PRIMARY KEY, request_id INTEGER NOT NULL UNIQUE REFERENCES claim_advance_requests(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('granted', 'refused')), ground TEXT CHECK (ground IN ('customer_delay', 'no_minimum')),
            reason TEXT NOT NULL, {person}, CHECK ((outcome = 'refused') = (ground IS NOT NULL)))
    """)
    db.execute("CREATE INDEX IF NOT EXISTS claim_advance_requests_claim ON claim_advance_requests(claim_id)")
    unanswered = "SELECT 1 FROM claim_advance_requests r WHERE NOT EXISTS (SELECT 1 FROM claim_advance_answers a WHERE a.request_id = r.id) AND r.claim_id ="
    db.execute(f"""CREATE TRIGGER IF NOT EXISTS claim_advance_request_once BEFORE INSERT ON claim_advance_requests WHEN EXISTS ({unanswered} NEW.claim_id)
        BEGIN SELECT RAISE(ABORT, 'Advance is already requested'); END""")
    db.execute(f"""CREATE TRIGGER IF NOT EXISTS claim_advance_needs_request BEFORE INSERT ON claim_decisions WHEN NEW.advance = 1 AND NOT EXISTS ({unanswered}
            (SELECT i.claim_id FROM claim_items i JOIN claim_item_assessments s ON s.item_id = i.id WHERE s.id = NEW.assessment_id))
        BEGIN SELECT RAISE(ABORT, 'Advance needs a request'); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS claim_decision_advance_is_final BEFORE UPDATE OF advance ON claim_decisions
        BEGIN SELECT RAISE(ABORT, 'Claim decision is final'); END""")
    ensure_temporal(db, TABLES)
    for table, personal in (("claim_advance_requests", set()), ("claim_advance_answers", {"reason"})):
        _finalize(db, table, personal, "Advance record is final")


def apply(db):
    _rescission(db)
    _advances(db)
