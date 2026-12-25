"""Prüfungen von Vertragsänderungen in einer Tabelle, geschlüsselt über ``change_types``."""
from dataclasses import dataclass

from ..temporal import COLUMNS as TIMES, ensure_temporal

# Ersatzwerte des Löschlaufs. Nur sie dürfen eine gespeicherte Angabe ersetzen.
ERASED, ERASED_ACCOUNT = "gelöscht", "gelöschtes Konto"
# Angaben, die nur einzelne Arten haben.
SPECIFIC = ("policy_id", "customer_id", "change_id", "request_id", "application_id", "previous_customer_id", "product_id",
            "previous_version", "tariff_version", "adjustment_id", "previous_premium", "premium", "currency", "renewed_until",
            "terminable_until", "deadline", "acceptance_ruleset", "details", "reason_code", "reason_catalog_version",
            "line_reason_catalog_version")
ERASABLE = {"reason": ERASED, "recorded_by": ERASED_ACCOUNT}


@dataclass(frozen=True)
class Rule:
    """Angaben einer Art. ``done`` ist das Ergebnis einer umgesetzten Änderung."""
    name: str
    codes: tuple
    done: str
    refused: str
    required: tuple
    when_done: tuple = ()  # genau dann vorhanden, wenn umgesetzt
    needed_when_done: tuple = ()  # auch bei Ablehnung möglich
    only_when_done: tuple = ()  # auch bei Umsetzung verzichtbar
    optional: tuple = ()

    def condition(self):
        known = {*self.required, *self.when_done, *self.needed_when_done, *self.only_when_done, *self.optional}
        done = f"NEW.outcome = '{self.done}'"
        return " AND ".join((
            f"NEW.outcome IN ('{self.done}', '{self.refused}')",
            *(f"NEW.{name} IS NOT NULL" for name in self.required),
            *(f"({done}) = (NEW.{name} IS NOT NULL)" for name in self.when_done),
            *(f"({done} AND NEW.{name} IS NULL) = 0" for name in self.needed_when_done),
            *(f"({done} OR NEW.{name} IS NULL)" for name in self.only_when_done),
            *(f"NEW.{name} IS NULL" for name in (*SPECIFIC, *ERASABLE) if name not in known)))


RULES = (
    Rule("holder", ("policyholder_change", "policyholder_death_continuation"), "accepted", "rejected",
         ("policy_id", "customer_id", "previous_customer_id", "details", "reason", "recorded_by"), when_done=("change_id",)),
    Rule("tariff", ("tariff_change",), "accepted", "rejected",
         ("policy_id", "customer_id", "product_id", "previous_version", "tariff_version", "previous_premium", "currency",
          "acceptance_ruleset", "details", "recorded_by"),
         when_done=("change_id",), needed_when_done=("premium",), optional=("reason",)),
    Rule("renewal", ("contract_renewal",), "renewed", "rejected",
         ("policy_id", "customer_id", "acceptance_ruleset", "details"), when_done=("change_id", "renewed_until")),
    Rule("adjustment", ("premium_adjustment",), "adjusted", "skipped", ("policy_id", "customer_id", "adjustment_id"),
         when_done=("change_id", "previous_premium", "premium"), only_when_done=("terminable_until",), optional=("currency",)),
    Rule("termination", ("customer_cancellation", "special_cancellation", "payment_default", "insurer_ordinary",
                         "insurer_after_claim", "application_withdrawal"), "accepted", "rejected",
         ("request_id", "application_id", "deadline", "reason"),
         optional=("policy_id", "reason_code", "reason_catalog_version", "line_reason_catalog_version", "recorded_by")),
)
# Frühere Tabelle, abweichende Ausdrücke je Spalte und Reihenfolge der Zeilen ``o``.
_SHARED = ("policy_id", "customer_id", "change_id", "outcome", "decision_reason", "ruleset", "recorded_at", "effective_at")
_SOURCES = (
    ("policy_holder_requests", (*_SHARED, "previous_customer_id", "details", "reason", "recorded_by"), {
        # Abgelehnte Fortführungen nach einem Todesfall sind nur an ihrer festen Begründung erkennbar.
        "change_code": """COALESCE((SELECT c.change_code FROM policy_changes c WHERE c.id = o.change_id),
            CASE o.reason WHEN 'Fortführung nach Todesfall' THEN 'policyholder_death_continuation' ELSE 'policyholder_change' END)"""}),
    ("policy_tariff_requests", (*_SHARED, "product_id", "previous_version", "tariff_version", "previous_premium", "premium",
                                "currency", "acceptance_ruleset", "details", "reason", "recorded_by"),
     {"change_code": "'tariff_change'"}),
    ("policy_renewals", (*_SHARED, "acceptance_ruleset", "details", "renewed_until"), {"change_code": "'contract_renewal'"}),
    ("policy_premium_adjustments", (*_SHARED, "adjustment_id", "previous_premium", "premium", "currency", "terminable_until"),
     {"change_code": "'premium_adjustment'"}),
    ("termination_requests", ("application_id", "policy_id", "recorded_at", "effective_at", "deadline", "ruleset", "outcome",
                              "reason_code", "reason_catalog_version", "line_reason_catalog_version", "recorded_by"), {
        # Eine unbekannte Kombination ergibt NULL und bricht die Migration ab.
        "change_code": """CASE
            WHEN o.kind = 'application_withdrawal' THEN 'application_withdrawal'
            WHEN o.kind = 'cancellation' THEN
                CASE o.reason_code WHEN 'special_cancellation' THEN 'special_cancellation' ELSE 'customer_cancellation' END
            WHEN o.kind = 'insurer_cancellation' AND o.reason_code IN ('payment_default', 'insurer_ordinary', 'insurer_after_claim')
                THEN o.reason_code END""",
        "request_id": "o.id", "former_id": "NULL", "decision_reason": "o.reason", "reason": "o.request_reason"}),
)


def _columns(db, table):
    return [row[1] for row in db.execute(f"PRAGMA table_info({table})")]


def _create(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS change_reviews (
            id INTEGER PRIMARY KEY, former_id INTEGER,
            change_code TEXT NOT NULL REFERENCES change_types(code),
            policy_id TEXT REFERENCES issued_policies(id), customer_id TEXT REFERENCES customers(id),
            change_id TEXT UNIQUE REFERENCES policy_changes(id),
            outcome TEXT NOT NULL, decision_reason TEXT NOT NULL, ruleset TEXT NOT NULL,
            request_id TEXT UNIQUE, application_id TEXT REFERENCES applications(id),
            previous_customer_id TEXT REFERENCES customers(id),
            product_id TEXT, previous_version TEXT, tariff_version TEXT,
            adjustment_id INTEGER REFERENCES premium_adjustments(id),
            previous_premium TEXT, premium TEXT, currency TEXT, renewed_until TEXT, terminable_until TEXT, deadline TEXT,
            acceptance_ruleset TEXT, details TEXT, reason TEXT, reason_code TEXT, reason_catalog_version TEXT,
            line_reason_catalog_version TEXT, recorded_by TEXT, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            UNIQUE (adjustment_id, policy_id)
        )
    """)
    for name, columns in (("policy", "policy_id, change_code, effective_at"), ("application", "application_id"),
                          ("type", "change_code, recorded_at")):
        db.execute(f"CREATE INDEX IF NOT EXISTS change_reviews_{name} ON change_reviews({columns})")
    ensure_temporal(db, ("change_reviews",))


def _protect(db):
    known = ", ".join(f"'{code}'" for rule in RULES for code in rule.codes)
    db.execute(f"""
        CREATE TRIGGER IF NOT EXISTS change_reviews_known_type BEFORE INSERT ON change_reviews WHEN NEW.change_code NOT IN ({known})
        BEGIN SELECT RAISE(ABORT, 'No review rules for this change type'); END
    """)
    for rule in RULES:
        codes = ", ".join(f"'{code}'" for code in rule.codes)
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS change_reviews_{rule.name}_rules BEFORE INSERT ON change_reviews
            WHEN NEW.change_code IN ({codes}) AND NOT ({rule.condition()})
            BEGIN SELECT RAISE(ABORT, 'Change review does not match its type: {rule.name}'); END
        """)
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS change_reviews_same_change BEFORE INSERT ON change_reviews
        WHEN NEW.change_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM policy_changes WHERE id = NEW.change_id AND policy_id = NEW.policy_id AND change_code = NEW.change_code)
        BEGIN SELECT RAISE(ABORT, 'Change review requires its own change'); END
    """)
    opened = ("technical_valid_from", "business_valid_from")  # Setzt der Zeittrigger nach dem Einfügen einmal.
    changed = [f"NEW.{name} IS NOT OLD.{name}" for name in _columns(db, "change_reviews") if name not in (*opened, *ERASABLE)]
    changed += [f"(OLD.{name} IS NOT NULL AND NEW.{name} IS NOT OLD.{name})" for name in opened]
    changed += [f"(NEW.{name} IS NOT OLD.{name} AND (OLD.{name} IS NULL OR NEW.{name} IS NOT '{value}'))"
                for name, value in ERASABLE.items()]
    db.execute(f"""
        CREATE TRIGGER IF NOT EXISTS change_reviews_are_final BEFORE UPDATE ON change_reviews WHEN {' OR '.join(changed)}
        BEGIN SELECT RAISE(ABORT, 'Change review is final'); END
    """)
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS change_reviews_stay BEFORE DELETE ON change_reviews
        BEGIN SELECT RAISE(ABORT, 'Change review is final'); END
    """)


def _move(db):
    """Übernimmt vorhandene Tabellen in ihrer Reihenfolge. Neue Nummern liegen über allen früheren."""
    sources = [source for source in _SOURCES if _columns(db, source[0])]
    last = max([db.execute(f"SELECT COALESCE(MAX(id), 0) FROM {table}").fetchone()[0]
                for table, *_ in sources if table != "termination_requests"] + [0])
    for table, same, other in sources:
        last = max(last, db.execute("SELECT COALESCE(MAX(id), 0) FROM change_reviews").fetchone()[0])
        values = {"former_id": "o.id", **{name: f"o.{name}" for name in (*same, *TIMES)}, **other}
        db.execute(f"""INSERT INTO change_reviews (id, {', '.join(values)})
            SELECT ? + ROW_NUMBER() OVER (ORDER BY o.rowid), {', '.join(values.values())} FROM {table} o ORDER BY o.rowid""", (last,))
    return [table for table, *_ in sources]


def _point_decisions_to_reviews(db):
    """SQLite ändert einen Fremdschlüssel nur durch Neuaufbau der Tabelle."""
    if "termination_requests" not in {row[2] for row in db.execute("PRAGMA foreign_key_list(termination_proposal_decisions)")}:
        return
    db.execute("""
        CREATE TABLE termination_proposal_decisions_new (
            id INTEGER PRIMARY KEY, proposal_id INTEGER NOT NULL UNIQUE REFERENCES termination_proposals(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('approved', 'rejected')), reason TEXT,
            request_id TEXT REFERENCES change_reviews(request_id), recorded_by TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            technical_valid_from TEXT, technical_valid_to TEXT, business_valid_from TEXT, business_valid_to TEXT,
            CHECK ((outcome = 'approved') = (request_id IS NOT NULL)), CHECK (outcome = 'approved' OR reason IS NOT NULL)
        )
    """)
    columns = ", ".join(_columns(db, "termination_proposal_decisions"))
    db.execute(f"""INSERT INTO termination_proposal_decisions_new ({columns})
                   SELECT {columns} FROM termination_proposal_decisions ORDER BY id""")
    db.execute("DROP TABLE termination_proposal_decisions")
    db.execute("ALTER TABLE termination_proposal_decisions_new RENAME TO termination_proposal_decisions")
    ensure_temporal(db, ("termination_proposal_decisions",))


def apply(db):
    # Eine Transaktion bis zum Commit des Aufrufers. ``executescript`` würde sie vorzeitig beenden.
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    _create(db)
    _protect(db)
    moved = _move(db)
    _point_decisions_to_reviews(db)
    for table in moved:
        db.execute(f"DROP TABLE {table}")
