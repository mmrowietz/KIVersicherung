"""Widerrufserklärungen, Belehrung, Entscheidung mit Fristbeginn und Erstattung."""
from . import v027_change_reviews as reviews
from ..temporal import ensure_temporal

TABLES = ("withdrawal_instructions", "withdrawal_declarations", "withdrawal_supplements", "withdrawal_decisions", "withdrawal_results",
          "refund_orders", "refund_accounts", "refund_results")
# Angaben zur Person ersetzt nur der Löschlauf. Alles andere ist endgültig.
_PERSONAL = {"withdrawal_declarations": {"first_name", "last_name", "email", "contract_number", "confirmation", "recorded_by"},
             "withdrawal_supplements": {"first_name", "last_name", "contract_number"},
             "refund_accounts": {"account_holder", "iban", "recorded_by"}}
_TIMES = {"technical_valid_from", "technical_valid_to", "business_valid_from", "business_valid_to"}


def _rules():
    """Ohne nachgewiesenen Zugang hat ein Widerruf keine Frist. Kündigungen benötigen sie weiter."""
    known = next(rule for rule in reviews.RULES if rule.name == "termination")
    codes = tuple(code for code in known.codes if code != "application_withdrawal")
    required = tuple(name for name in known.required if name != "deadline")
    return (reviews.Rule("termination", codes, known.done, known.refused, known.required, optional=known.optional),
            reviews.Rule("withdrawal", ("application_withdrawal",), known.done, known.refused, required,
                         optional=(*known.optional, "deadline")))


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS withdrawal_instructions (
            document_id TEXT PRIMARY KEY REFERENCES documents(id), policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS withdrawal_instructions_policy ON withdrawal_instructions(policy_id);
        CREATE TABLE IF NOT EXISTS withdrawal_declarations (
            id TEXT PRIMARY KEY, channel TEXT NOT NULL CHECK (channel IN ('public', 'portal')),
            first_name TEXT NOT NULL, last_name TEXT NOT NULL, email TEXT NOT NULL, contract_number TEXT NOT NULL,
            confirmation TEXT NOT NULL, recorded_by TEXT, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS withdrawal_declarations_time ON withdrawal_declarations(recorded_at);
        CREATE TABLE IF NOT EXISTS withdrawal_supplements (
            id INTEGER PRIMARY KEY, declaration_id TEXT NOT NULL REFERENCES withdrawal_declarations(id),
            first_name TEXT NOT NULL, last_name TEXT NOT NULL, contract_number TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS withdrawal_supplements_declaration ON withdrawal_supplements(declaration_id);
        CREATE TABLE IF NOT EXISTS withdrawal_decisions (
            request_id TEXT PRIMARY KEY REFERENCES change_reviews(request_id),
            application_id TEXT NOT NULL REFERENCES applications(id), policy_id TEXT REFERENCES issued_policies(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('accepted', 'rejected')), received_at TEXT NOT NULL,
            concluded_on TEXT, documents_on TEXT, instructed_on TEXT, deadline TEXT, covered_until TEXT,
            ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK (covered_until IS NULL OR outcome = 'accepted')
        );
        CREATE UNIQUE INDEX IF NOT EXISTS withdrawal_decisions_once ON withdrawal_decisions(application_id) WHERE outcome = 'accepted';
        CREATE INDEX IF NOT EXISTS withdrawal_decisions_policy ON withdrawal_decisions(policy_id);
        CREATE TABLE IF NOT EXISTS withdrawal_results (
            id INTEGER PRIMARY KEY, declaration_id TEXT NOT NULL REFERENCES withdrawal_declarations(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('accepted', 'rejected', 'repeated', 'unmatched')), reason TEXT NOT NULL,
            application_id TEXT REFERENCES applications(id), request_id TEXT REFERENCES change_reviews(request_id),
            ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((outcome = 'unmatched') = (application_id IS NULL))
        );
        CREATE INDEX IF NOT EXISTS withdrawal_results_declaration ON withdrawal_results(declaration_id);
        CREATE UNIQUE INDEX IF NOT EXISTS withdrawal_results_once ON withdrawal_results(declaration_id) WHERE outcome <> 'unmatched';
        CREATE INDEX IF NOT EXISTS withdrawal_results_application ON withdrawal_results(application_id);
        CREATE TABLE IF NOT EXISTS refund_orders (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            customer_id TEXT NOT NULL REFERENCES customers(id), request_id TEXT NOT NULL REFERENCES change_reviews(request_id),
            amount TEXT NOT NULL, currency TEXT NOT NULL, due_date TEXT NOT NULL,
            ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS refund_orders_policy ON refund_orders(policy_id);
        CREATE TABLE IF NOT EXISTS refund_accounts (
            id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES refund_orders(id),
            mandate_id TEXT REFERENCES sepa_mandates(id), account_holder TEXT, iban TEXT,
            recorded_by TEXT, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((mandate_id IS NULL) = (iban IS NOT NULL)), CHECK ((iban IS NULL) = (account_holder IS NULL))
        );
        CREATE INDEX IF NOT EXISTS refund_accounts_order ON refund_accounts(order_id);
        CREATE TABLE IF NOT EXISTS refund_results (
            id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL UNIQUE REFERENCES refund_orders(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('paid', 'settled')), payment_id TEXT UNIQUE REFERENCES payments(id),
            reason TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((outcome = 'paid') = (payment_id IS NOT NULL))
        );
    """)
    db.execute("DROP TRIGGER IF EXISTS change_reviews_termination_rules")
    for rule in _rules():
        codes = ", ".join(f"'{code}'" for code in rule.codes)
        db.execute(f"DROP TRIGGER IF EXISTS change_reviews_{rule.name}_rules")
        db.execute(f"""
            CREATE TRIGGER change_reviews_{rule.name}_rules BEFORE INSERT ON change_reviews
            WHEN NEW.change_code IN ({codes}) AND NOT ({rule.condition()})
            BEGIN SELECT RAISE(ABORT, 'Change review does not match its type: {rule.name}'); END
        """)
    ensure_temporal(db, TABLES)
    for table in TABLES:
        final = [row[1] for row in db.execute(f"PRAGMA table_info({table})") if row[1] not in _TIMES | _PERSONAL.get(table, set())]
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS {table}_are_final BEFORE UPDATE OF {', '.join(final)} ON {table}
            BEGIN SELECT RAISE(ABORT, 'Withdrawal record is final'); END
        """)
