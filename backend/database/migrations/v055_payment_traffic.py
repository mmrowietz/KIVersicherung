"""Zahlungsverkehr: Kontoauszüge mit Zuordnung, Sanktionslisten mit Prüfungen und Treffern sowie ein Auftrag je ausgehender Zahlung.

Die Datenbank sichert selbst, dass keine Zahlung ohne Auftrag und kein Auftrag ohne Prüfung vom selben Tag gegen die geltende Liste entsteht.
"""
from .v035_disputes import _columns, _finalize
from ..temporal import ensure_temporal

REBUILDS_REFERENCED_TABLES = True  # ``refund_accounts`` und ``refund_results`` verweisen auf ``refund_orders``.
_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_CUSTOMER = "customer_id TEXT REFERENCES customers(id)"
_AMOUNT = "amount TEXT NOT NULL CHECK (CAST(amount AS REAL) > 0), currency TEXT NOT NULL"
# Angaben zu Personen darf nur ein Löschlauf ersetzen.
_TABLES = {
    "sanctions_lists": (f"""
        id INTEGER PRIMARY KEY, issued_on TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE CHECK (length(sha256) = 64), entry_count INTEGER NOT NULL CHECK (entry_count > 0),
        format TEXT NOT NULL, {_TIME}""", set()),
    "sanctions_entries": (f"""
        id INTEGER PRIMARY KEY, list_id INTEGER NOT NULL REFERENCES sanctions_lists(id), reference TEXT NOT NULL,
        subject_type TEXT NOT NULL CHECK (subject_type IN ('person', 'enterprise')), names TEXT NOT NULL, birth_dates TEXT NOT NULL, countries TEXT NOT NULL,
        programme TEXT, entry_key TEXT NOT NULL, {_TIME}, UNIQUE (list_id, reference)""", set()),
    "sanctions_refreshes": (f"id INTEGER PRIMARY KEY, list_id INTEGER NOT NULL REFERENCES sanctions_lists(id), {_TIME}", set()),
    "sanctions_checks": (f"""
        id INTEGER PRIMARY KEY, purpose TEXT NOT NULL CHECK (purpose IN ('payment', 'screening')), {_CUSTOMER}, claim_id TEXT REFERENCES claims(id), names TEXT NOT NULL, birth_date TEXT,
        person_key TEXT NOT NULL, list_id INTEGER NOT NULL REFERENCES sanctions_lists(id), ruleset TEXT NOT NULL,
        outcome TEXT NOT NULL CHECK (outcome IN ('clear', 'held')), {_TIME}""", {"names", "birth_date", "person_key"}),
    "sanctions_hits": (f"""
        id INTEGER PRIMARY KEY, check_id INTEGER NOT NULL REFERENCES sanctions_checks(id), entry_id INTEGER NOT NULL REFERENCES sanctions_entries(id), {_CUSTOMER},
        person_key TEXT NOT NULL, entry_key TEXT NOT NULL, name TEXT NOT NULL, matched_name TEXT NOT NULL, rule TEXT NOT NULL, {_TIME},
        UNIQUE (check_id, entry_id)""", {"person_key", "name"}),
    "sanctions_decisions": (f"""
        id INTEGER PRIMARY KEY, hit_id INTEGER NOT NULL REFERENCES sanctions_hits(id), outcome TEXT NOT NULL CHECK (outcome IN ('excluded', 'confirmed')),
        reason TEXT NOT NULL, {_TIME}""", {"reason"}),
    "sanctions_reports": (f"""
        hit_id INTEGER PRIMARY KEY REFERENCES sanctions_hits(id), authority TEXT NOT NULL, submitted_on TEXT NOT NULL, {_TIME},
        CHECK (submitted_on <= effective_at)""", set()),
    "bank_statements": (f"""
        id INTEGER PRIMARY KEY, reference TEXT NOT NULL, iban TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE CHECK (length(sha256) = 64),
        opened_on TEXT NOT NULL, closed_on TEXT NOT NULL, opening TEXT NOT NULL, closing TEXT NOT NULL, currency TEXT NOT NULL,
        entry_count INTEGER NOT NULL CHECK (entry_count >= 0), {_TIME}, CHECK (opened_on <= closed_on AND closed_on <= effective_at)""", set()),
    "bank_entries": (f"""
        id INTEGER PRIMARY KEY, statement_id INTEGER NOT NULL REFERENCES bank_statements(id), bank_reference TEXT NOT NULL UNIQUE,
        direction TEXT NOT NULL CHECK (direction IN ('credit', 'debit')), {_AMOUNT}, booked_on TEXT NOT NULL, valued_on TEXT NOT NULL,
        party_name TEXT, iban TEXT, end_to_end TEXT, mandate_reference TEXT, purpose TEXT, return_code TEXT, content_key TEXT NOT NULL, {_TIME}""",
                     {"party_name", "iban", "purpose", "end_to_end", "content_key"}),
    "bank_reviews": (f"""
        entry_id INTEGER PRIMARY KEY REFERENCES bank_entries(id), reason TEXT NOT NULL, conversation_id TEXT REFERENCES conversations(id),
        ruleset TEXT NOT NULL, {_TIME}""", set()),
    "bank_candidates": (f"""
        id INTEGER PRIMARY KEY, entry_id INTEGER NOT NULL REFERENCES bank_entries(id), customer_id TEXT NOT NULL REFERENCES customers(id),
        basis TEXT NOT NULL CHECK (basis IN ('reference', 'iban', 'name', 'amount')), {_TIME}, UNIQUE (entry_id, customer_id)""", set()),
    "payment_orders": (f"""
        id TEXT PRIMARY KEY, number TEXT NOT NULL UNIQUE, kind TEXT NOT NULL CHECK (kind IN ('premium', 'claim', 'bank_return')), {_CUSTOMER},
        policy_id TEXT REFERENCES issued_policies(id), recipient TEXT NOT NULL, iban TEXT, {_AMOUNT}, check_id INTEGER NOT NULL REFERENCES sanctions_checks(id),
        payment_id TEXT UNIQUE REFERENCES payments(id) DEFERRABLE INITIALLY DEFERRED, claim_payment_id INTEGER UNIQUE REFERENCES claim_payments(id),
        entry_id INTEGER UNIQUE REFERENCES bank_entries(id), {_TIME},
        CHECK ((kind = 'premium') = (payment_id IS NOT NULL) AND (kind = 'claim') = (claim_payment_id IS NOT NULL) AND (kind = 'bank_return') = (entry_id IS NOT NULL)
               AND (kind <> 'bank_return' OR iban IS NOT NULL))""", {"recipient", "iban"}),
    "bank_assignments": (f"""
        entry_id INTEGER PRIMARY KEY REFERENCES bank_entries(id),
        outcome TEXT NOT NULL CHECK (outcome IN ('booked', 'linked', 'repaid', 'charged_back', 'returned_payout', 'confirmed', 'sent_back', 'explained')),
        origin TEXT NOT NULL CHECK (origin IN ('rule', 'person')), policy_id TEXT REFERENCES issued_policies(id), {_CUSTOMER},
        payment_id TEXT UNIQUE REFERENCES payments(id), repayment_id INTEGER UNIQUE REFERENCES claim_repayments(id), order_id TEXT REFERENCES payment_orders(id),
        reason TEXT NOT NULL, ruleset TEXT NOT NULL, {_TIME}, UNIQUE (order_id, outcome),
        CHECK ((outcome IN ('booked', 'linked', 'charged_back', 'returned_payout')) = (payment_id IS NOT NULL) AND (outcome = 'repaid') = (repayment_id IS NOT NULL)
               AND (outcome IN ('returned_payout', 'confirmed', 'sent_back')) = (order_id IS NOT NULL) AND (outcome <> 'explained' OR origin = 'person'))""", {"reason"}),
    "bank_reconciliations": (f"""
        id INTEGER PRIMARY KEY, covered_until TEXT, compared INTEGER NOT NULL, deviations TEXT NOT NULL, deviation_count INTEGER NOT NULL, ruleset TEXT NOT NULL,
        {_TIME}""", set()),
    "bank_clearances": (f"""
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL, reason TEXT NOT NULL, {_TIME}, UNIQUE (kind, subject)""", {"reason"}),
}
TABLES = tuple(_TABLES)
_CURRENT = "(SELECT list_id FROM sanctions_refreshes ORDER BY id DESC LIMIT 1)"
_CHECKS = (
    ("payment_orders", "screened", f"""NOT EXISTS (SELECT 1 FROM sanctions_checks c WHERE c.id = NEW.check_id AND c.outcome = 'clear'
        AND c.list_id = {_CURRENT} AND c.effective_at = NEW.effective_at)
        OR NOT EXISTS (SELECT 1 FROM sanctions_refreshes WHERE effective_at = NEW.effective_at)""", "Payment needs a current sanctions check"),
    ("payments", "ordered", "NEW.kind = 'payout' AND NOT EXISTS (SELECT 1 FROM payment_orders WHERE payment_id = NEW.id)", "Payout needs a payment order"),
    ("claim_payment_decisions", "ordered", """NEW.outcome = 'approved'
        AND NOT EXISTS (SELECT 1 FROM payment_orders WHERE claim_payment_id = NEW.payment_id)""", "Claim payment needs a payment order"),
    ("bank_assignments", "sent_back", """NEW.outcome = 'sent_back'
        AND NOT EXISTS (SELECT 1 FROM payment_orders WHERE id = NEW.order_id AND entry_id = NEW.entry_id)""", "Return needs its own payment order"),
)
_INDEXES = (("sanctions_entries", "list_id"), ("sanctions_checks", "person_key, list_id"), ("sanctions_checks", "customer_id"), ("sanctions_hits", "person_key, entry_key"),
            ("sanctions_hits", "customer_id"), ("sanctions_decisions", "hit_id"), ("bank_entries", "statement_id"), ("bank_entries", "iban"), ("bank_entries", "end_to_end"),
            ("bank_candidates", "customer_id"), ("payment_orders", "customer_id"), ("bank_assignments", "policy_id"))


def _open_refunds_to_all_credits(db):
    """Ein Auftrag entsteht nicht mehr nur nach einem Widerruf. SQLite macht eine Pflichtspalte nur durch Neuaufbau freiwillig."""
    former = _columns(db, "refund_orders")
    if "cause" in former:
        return
    times = ", ".join(f"{name} TEXT" for name in former if name.startswith(("technical_", "business_")))
    db.execute(f"""
        CREATE TABLE refund_orders_new (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id), customer_id TEXT NOT NULL REFERENCES customers(id),
            cause TEXT NOT NULL CHECK (cause IN ('withdrawal', 'former_holder', 'ended', 'idle')), request_id TEXT REFERENCES change_reviews(request_id),
            amount TEXT NOT NULL, currency TEXT NOT NULL, due_date TEXT NOT NULL, ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, {times},
            CHECK ((cause = 'withdrawal') = (request_id IS NOT NULL)))
    """)
    names = ", ".join(former)
    db.execute(f"INSERT INTO refund_orders_new ({names}, cause) SELECT {names}, 'withdrawal' FROM refund_orders ORDER BY id")
    db.execute("DROP TABLE refund_orders")
    db.execute("ALTER TABLE refund_orders_new RENAME TO refund_orders")
    db.execute("CREATE INDEX IF NOT EXISTS refund_orders_policy ON refund_orders(policy_id)")
    ensure_temporal(db, ("refund_orders",))
    _finalize(db, "refund_orders", set(), "Refund order is final")


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    _open_refunds_to_all_credits(db)
    for table, (columns, _) in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, TABLES)
    for table, (_, personal) in _TABLES.items():
        _finalize(db, table, personal, "Payment traffic is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Payment traffic is final'); END")
    for table, name, condition, message in _CHECKS:
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{name} BEFORE INSERT ON {table} WHEN {condition} BEGIN SELECT RAISE(ABORT, '{message}'); END")
    for table, columns in _INDEXES:
        db.execute(f"CREATE INDEX IF NOT EXISTS {table}_{columns.split(',')[0]} ON {table}({columns})")
