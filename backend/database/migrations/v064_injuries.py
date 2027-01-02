"""Großschäden, Renten und Sachverständige. Gesundheitsdaten stehen nicht hier, sondern in ``health.db``.

Zahlungsaufträge nennen jetzt auch eine Rentenrate oder die Rechnung eines Sachverständigen. Die Datenbank sichert selbst, dass beides nur mit Auftrag entsteht
und eine Rente drei verschiedene Personen braucht: Festsetzung, Rückstellung und Freigabe.
"""
from . import v055_payment_traffic as traffic
from .v035_disputes import _columns, _finalize
from ..temporal import ensure_temporal

REBUILDS_REFERENCED_TABLES = True  # ``bank_assignments`` verweist auf ``payment_orders``.
_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_CLAIM = "claim_id TEXT NOT NULL REFERENCES claims(id)"
_AMOUNT = "amount TEXT NOT NULL CHECK (CAST(amount AS REAL) > 0)"
# Spalten mit Angaben zu Personen darf nur ein Löschlauf ersetzen.
_TABLES = {
    "claim_large_losses": (f"""
        id INTEGER PRIMARY KEY, {_CLAIM}, resolution_id INTEGER NOT NULL UNIQUE REFERENCES governance_resolutions(id),
        up_to TEXT NOT NULL CHECK (CAST(up_to AS REAL) > 0), currency TEXT NOT NULL, ruleset TEXT NOT NULL, {_TIME}""", set()),
    "annuities": (f"""
        id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, {_CLAIM}, item_id INTEGER NOT NULL REFERENCES claim_items(id), recipient_name TEXT NOT NULL,
        currency TEXT NOT NULL, ruleset TEXT NOT NULL, {_TIME}""", {"recipient_name"}),
    "annuity_decisions": (f"""
        id INTEGER PRIMARY KEY, annuity_id INTEGER NOT NULL REFERENCES annuities(id), kind TEXT NOT NULL CHECK (kind IN ('grant', 'change', 'end')),
        amount TEXT CHECK (CAST(amount AS REAL) > 0), iban TEXT, starts_on TEXT, ends_on TEXT, reason TEXT NOT NULL CHECK (length(reason) > 0), {_TIME},
        CHECK ((kind = 'end') = (amount IS NULL) AND (kind = 'end') = (iban IS NULL) AND (kind = 'end') = (starts_on IS NULL) AND (kind <> 'end' OR ends_on IS NOT NULL)
               AND (kind <> 'change' OR ends_on IS NULL))""", {"iban", "reason"}),
    "annuity_reserves": (f"""
        id INTEGER PRIMARY KEY, annuity_id INTEGER NOT NULL REFERENCES annuities(id), decision_id INTEGER REFERENCES annuity_decisions(id), {_AMOUNT},
        note TEXT NOT NULL CHECK (length(note) > 0), {_TIME}""", {"note"}),
    "annuity_approvals": (f"""
        decision_id INTEGER PRIMARY KEY REFERENCES annuity_decisions(id), outcome TEXT NOT NULL CHECK (outcome IN ('approved', 'rejected')), reason TEXT, {_TIME},
        CHECK ((outcome = 'rejected') = (reason IS NOT NULL))""", {"reason"}),
    "annuity_payments": (f"""
        id TEXT PRIMARY KEY, annuity_id INTEGER NOT NULL REFERENCES annuities(id), decision_id INTEGER NOT NULL REFERENCES annuity_decisions(id), due_on TEXT NOT NULL,
        {_AMOUNT}, currency TEXT NOT NULL, ruleset TEXT NOT NULL, {_TIME}, UNIQUE (annuity_id, due_on), CHECK (due_on <= effective_at)""", set()),
    "annuity_reviews": (f"""
        id INTEGER PRIMARY KEY, annuity_id INTEGER NOT NULL REFERENCES annuities(id), alive_on TEXT NOT NULL, outcome TEXT NOT NULL CHECK (outcome IN ('unchanged', 'adjust')),
        reason TEXT NOT NULL CHECK (length(reason) > 0), next_on TEXT NOT NULL, ruleset TEXT NOT NULL, {_TIME}, CHECK (alive_on <= effective_at AND next_on > effective_at)""", {"reason"}),
    "experts": (f"""
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, field TEXT NOT NULL CHECK (field IN ('property', 'building', 'course', 'medical')), contact TEXT NOT NULL, iban TEXT NOT NULL,
        qualification TEXT NOT NULL, independence TEXT NOT NULL, privacy TEXT NOT NULL, ruleset TEXT NOT NULL, {_TIME}""", set()),
    "expert_endings": (f"expert_id INTEGER PRIMARY KEY REFERENCES experts(id), reason TEXT NOT NULL CHECK (length(reason) > 0), {_TIME}", set()),
    "expert_commissions": (f"""
        id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, {_CLAIM}, item_id INTEGER NOT NULL REFERENCES claim_items(id), expert_id INTEGER NOT NULL REFERENCES experts(id),
        content TEXT NOT NULL CHECK (json_valid(content)), sha256 TEXT NOT NULL CHECK (length(sha256) = 64), fee TEXT NOT NULL CHECK (CAST(fee AS REAL) > 0), currency TEXT NOT NULL,
        due_on TEXT NOT NULL, ruleset TEXT NOT NULL, {_TIME}, CHECK (due_on > effective_at)""", {"content", "sha256"}),
    "expert_results": (f"""
        commission_id INTEGER PRIMARY KEY REFERENCES expert_commissions(id), outcome TEXT NOT NULL CHECK (outcome IN ('report', 'withdrawn')),
        finding TEXT CHECK (finding IN ('supports', 'partly', 'contradicts', 'open')), summary TEXT NOT NULL CHECK (length(summary) > 0), {_TIME},
        CHECK ((outcome = 'report') = (finding IS NOT NULL))""", {"summary"}),
    "expert_invoices": (f"""
        id TEXT PRIMARY KEY, commission_id INTEGER NOT NULL REFERENCES expert_commissions(id), number TEXT NOT NULL, {_AMOUNT}, currency TEXT NOT NULL,
        outcome TEXT NOT NULL CHECK (outcome IN ('paid', 'refused')), reason TEXT NOT NULL, ruleset TEXT NOT NULL, {_TIME}""", set()),
}
TABLES = tuple(_TABLES)
_CHECKS = (
    ("annuity_approvals", "three_persons", """EXISTS (SELECT 1 FROM annuity_decisions d WHERE d.id = NEW.decision_id AND NEW.outcome = 'approved' AND (d.recorded_by = NEW.recorded_by
        OR d.kind <> 'end' AND NOT EXISTS (SELECT 1 FROM annuity_reserves r WHERE r.decision_id = d.id AND r.recorded_by NOT IN (d.recorded_by, NEW.recorded_by))))""",
     "Annuity needs reserve and a second person"),
    ("annuity_payments", "approved", "NOT EXISTS (SELECT 1 FROM annuity_approvals a JOIN annuity_decisions d ON d.id = a.decision_id WHERE d.id = NEW.decision_id AND d.annuity_id = NEW.annuity_id AND a.outcome = 'approved')",
     "Annuity is not approved"),
    ("annuity_payments", "ordered", "NOT EXISTS (SELECT 1 FROM payment_orders WHERE annuity_payment_id = NEW.id)", "Annuity payment needs a payment order"),
    ("expert_invoices", "ordered", "NEW.outcome = 'paid' AND NOT EXISTS (SELECT 1 FROM payment_orders WHERE expert_invoice_id = NEW.id)", "Expert payment needs a payment order"),
    ("expert_commissions", "admitted", "EXISTS (SELECT 1 FROM expert_endings WHERE expert_id = NEW.expert_id)", "Expert is not admitted"),
)
_INDEXES = (("claim_large_losses", "claim_id"), ("annuities", "claim_id"), ("annuity_decisions", "annuity_id"), ("annuity_reserves", "annuity_id"), ("annuity_reviews", "annuity_id"),
            ("expert_commissions", "claim_id"), ("expert_commissions", "expert_id"), ("expert_invoices", "commission_id"))


def _open_orders_to_new_kinds(db):
    """SQLite ändert eine Prüfregel nur durch Neuaufbau der Tabelle. Regeln anderer Tabellen, die sie lesen, entstehen danach neu."""
    former = _columns(db, "payment_orders")
    if "annuity_payment_id" in former:
        return
    columns, personal = traffic._TABLES["payment_orders"]
    for old, new in (("'bank_return')), customer_id", "'bank_return', 'annuity', 'expert')), customer_id"),
                     ("entry_id INTEGER UNIQUE REFERENCES bank_entries(id),", """entry_id INTEGER UNIQUE REFERENCES bank_entries(id),
        annuity_payment_id TEXT UNIQUE REFERENCES annuity_payments(id) DEFERRABLE INITIALLY DEFERRED, expert_invoice_id TEXT UNIQUE REFERENCES expert_invoices(id) DEFERRABLE INITIALLY DEFERRED,"""),
                     ("(kind = 'bank_return') = (entry_id IS NOT NULL)", """(kind = 'bank_return') = (entry_id IS NOT NULL)
               AND (kind = 'annuity') = (annuity_payment_id IS NOT NULL) AND (kind = 'expert') = (expert_invoice_id IS NOT NULL)"""),
                     ("kind <> 'bank_return' OR iban", "kind NOT IN ('bank_return', 'annuity', 'expert') OR iban")):
        if columns.count(old) != 1:
            raise ValueError("Unerwarteter Aufbau der Zahlungsaufträge.")
        columns = columns.replace(old, new)
    for table, name, _, _ in traffic._CHECKS:
        db.execute(f"DROP TRIGGER IF EXISTS {table}_{name}")
    db.execute(f"CREATE TABLE payment_orders_new ({columns})")
    times = [name for name in former if name.startswith(("technical_", "business_"))]
    for name in times:
        db.execute(f"ALTER TABLE payment_orders_new ADD COLUMN {name} TEXT")
    names = ", ".join(former)
    db.execute(f"INSERT INTO payment_orders_new ({names}) SELECT {names} FROM payment_orders ORDER BY rowid")
    db.execute("DROP TABLE payment_orders")
    db.execute("ALTER TABLE payment_orders_new RENAME TO payment_orders")
    ensure_temporal(db, ("payment_orders",))
    _finalize(db, "payment_orders", personal, "Payment traffic is final")
    db.execute("CREATE TRIGGER payment_orders_stay BEFORE DELETE ON payment_orders BEGIN SELECT RAISE(ABORT, 'Payment traffic is final'); END")
    for table, name, condition, message in traffic._CHECKS:
        db.execute(f"CREATE TRIGGER {table}_{name} BEFORE INSERT ON {table} WHEN {condition} BEGIN SELECT RAISE(ABORT, '{message}'); END")
    db.execute("CREATE INDEX IF NOT EXISTS payment_orders_customer_id ON payment_orders(customer_id)")


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    _open_orders_to_new_kinds(db)
    for table, (columns, _) in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, TABLES)
    for table, (_, personal) in _TABLES.items():
        _finalize(db, table, personal, "Injury record is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Injury record is final'); END")
    for table, name, condition, message in _CHECKS:
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{name} BEFORE INSERT ON {table} WHEN {condition} BEGIN SELECT RAISE(ABORT, '{message}'); END")
    for table, column in _INDEXES:
        db.execute(f"CREATE INDEX IF NOT EXISTS {table}_{column} ON {table}({column})")
