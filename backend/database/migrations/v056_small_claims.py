"""Kleine Schäden nach Regel: Bestätigungen des Kunden, Ergebnisse der Regel und Auffälligkeiten.

Die Datenbank sichert selbst, dass die Regel nur voll zusagt und nur innerhalb fester Grenzen ohne zweite Person zahlt. Die Grenzen
stehen hier unabhängig von der Regelversion. Eine Änderung braucht eine neue Migration.
"""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal

ACTOR = "Kleinschadenregel"
CLAIM_CENTS, DAILY_CENTS = 50_000, 500_000
_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_KINDS = "'same_file', 'same_invoice', 'same_day'"
# Angaben zu Personen darf nur ein Löschlauf ersetzen.
_TABLES = {
    "claim_demands": (f"""
        id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id), recipient TEXT NOT NULL CHECK (recipient IN ('customer', 'claimant')), recipient_name TEXT,
        course_confirmed INTEGER NOT NULL CHECK (course_confirmed = 1), liability TEXT NOT NULL CHECK (liability IN ('accepted', 'disputed')),
        child TEXT NOT NULL CHECK (child IN ('no', 'yes', 'unknown')), notice_version TEXT NOT NULL, {_TIME},
        CHECK ((recipient = 'claimant') = (recipient_name IS NOT NULL))""", {"recipient_name"}),
    "claim_demand_items": (f"""
        id INTEGER PRIMARY KEY, demand_id INTEGER NOT NULL REFERENCES claim_demands(id), item_id INTEGER NOT NULL REFERENCES claim_items(id),
        assessment_id INTEGER NOT NULL REFERENCES claim_item_assessments(id), amount TEXT NOT NULL CHECK (CAST(amount AS REAL) > 0), currency TEXT NOT NULL,
        invoice_number TEXT NOT NULL, issuer TEXT NOT NULL, invoice_key TEXT NOT NULL CHECK (length(invoice_key) = 64),
        attachment_id TEXT NOT NULL REFERENCES attachments(id), {_TIME}, UNIQUE (demand_id, item_id)""", {"invoice_number", "issuer", "invoice_key"}),
    "claim_rule_checks": (f"""
        id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id), demand_id INTEGER NOT NULL REFERENCES claim_demands(id), ruleset TEXT NOT NULL,
        stage TEXT NOT NULL CHECK (stage IN ('comparison', 'decision')), outcome TEXT NOT NULL CHECK (outcome IN ('grant', 'person')), reasons TEXT NOT NULL,
        amount TEXT NOT NULL, granted_today TEXT NOT NULL, {_TIME}, CHECK ((outcome = 'grant') = (reasons = '[]'))""", set()),
    "claim_hints": (f"""
        id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id), other_claim_id TEXT NOT NULL REFERENCES claims(id),
        kind TEXT NOT NULL CHECK (kind IN ({_KINDS})), ruleset TEXT NOT NULL, {_TIME}, UNIQUE (claim_id, other_claim_id, kind), CHECK (claim_id <> other_claim_id)""", set()),
    "claim_hint_reviews": (f"""
        hint_id INTEGER PRIMARY KEY REFERENCES claim_hints(id), outcome TEXT NOT NULL CHECK (outcome IN ('confirmed', 'dismissed')), reason TEXT NOT NULL, {_TIME}""", {"reason"}),
}
TABLES = tuple(_TABLES)
_DELETABLE = {"claim_hints", "claim_hint_reviews"}  # Sie löscht der Tageslauf nach fester Frist.
_CENTS = "CAST(ROUND(CAST(x.amount AS REAL) * 100) AS INTEGER)"
# Bestätigte Zusage der Regel zu genau dieser Zahlung
_GRANTED = f"""EXISTS (SELECT 1 FROM claim_payments p JOIN claim_decisions d ON d.id = p.decision_id JOIN claim_items i ON i.id = p.item_id
    JOIN claim_rule_checks k ON k.id = (SELECT MAX(id) FROM claim_rule_checks WHERE claim_id = i.claim_id) JOIN claim_demand_items m ON m.demand_id = k.demand_id AND m.item_id = p.item_id
    WHERE p.id = NEW.payment_id AND k.stage = 'decision' AND k.outcome = 'grant' AND k.effective_at = NEW.effective_at
      AND p.recorded_by = '{ACTOR}' AND d.recorded_by = '{ACTOR}' AND d.outcome = 'full' AND CAST(p.amount AS REAL) = CAST(m.amount AS REAL))"""
_PAID = f"""(SELECT COALESCE(SUM({_CENTS}), 0) FROM claim_payments x LEFT JOIN claim_payment_decisions r ON r.payment_id = x.id
    WHERE (x.id = NEW.payment_id OR r.outcome = 'approved' AND r.recorded_by = '{ACTOR}' AND {{scope}}))"""
_OF_CLAIM = _PAID.format(scope="x.item_id IN (SELECT id FROM claim_items WHERE claim_id = (SELECT claim_id FROM claim_items WHERE id = (SELECT item_id FROM claim_payments WHERE id = NEW.payment_id)))")
_OF_DAY = _PAID.format(scope="r.effective_at = NEW.effective_at")
_CHECKS = (
    ("claim_payment_decisions", "claim_payment_second_person", f"""NEW.outcome = 'approved' AND NEW.recorded_by <> '{ACTOR}' AND EXISTS (
        SELECT 1 FROM claim_payments p JOIN claim_decisions d ON d.id = p.decision_id
        WHERE p.id = NEW.payment_id AND NEW.recorded_by IN (p.recorded_by, d.recorded_by))""", "Payment needs a second person"),
    ("claim_payment_decisions", "claim_payment_rule_grant", f"""NEW.recorded_by = '{ACTOR}' AND (NEW.outcome <> 'approved' OR NOT {_GRANTED}
        OR {_OF_CLAIM} > {CLAIM_CENTS} OR {_OF_DAY} > {DAILY_CENTS})""", "Rule payment needs a grant within the limits"),
    ("claim_decisions", "claim_decision_rule_grant", f"""NEW.recorded_by = '{ACTOR}' AND (NEW.outcome <> 'full' OR NEW.advance <> 0 OR NOT EXISTS (
        SELECT 1 FROM claim_rule_checks k JOIN claim_demand_items m ON m.demand_id = k.demand_id AND m.assessment_id = NEW.assessment_id
        WHERE k.stage = 'decision' AND k.outcome = 'grant' AND k.effective_at = NEW.effective_at AND CAST(m.amount AS REAL) = CAST(NEW.amount AS REAL)
          AND k.id = (SELECT MAX(id) FROM claim_rule_checks WHERE claim_id = k.claim_id)))""", "The rule only grants confirmed demands in full"),
)
_INDEXES = (("claim_demands", "claim_id"), ("claim_demand_items", "demand_id"), ("claim_demand_items", "invoice_key"), ("claim_demand_items", "item_id"),
            ("claim_rule_checks", "claim_id"), ("claim_hints", "claim_id"), ("attachments", "sha256"))


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, (columns, _) in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, TABLES)
    for table, (_, personal) in _TABLES.items():
        _finalize(db, table, personal, "Small claim record is final")
        if table not in _DELETABLE:
            db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Small claim record is final'); END")
    for table, name, condition, message in _CHECKS:
        db.execute(f"DROP TRIGGER IF EXISTS {name}")
        db.execute(f"CREATE TRIGGER {name} BEFORE INSERT ON {table} WHEN {condition} BEGIN SELECT RAISE(ABORT, '{message}'); END")
    for table, column in _INDEXES:
        db.execute(f"CREATE INDEX IF NOT EXISTS {table}_{column} ON {table}({column})")
