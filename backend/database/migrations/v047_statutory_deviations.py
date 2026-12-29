"""Vorschläge gegen eine Verlängerung und Nachweise für den Zugang der letzten Mahnung."""
from ..temporal import ensure_temporal, utc_now
from ...modules.reasons import demo_catalog, journal

REBUILDS_REFERENCED_TABLES = True  # ``termination_proposal_decisions`` verweist auf ``termination_proposals``.
_TIMES = "technical_valid_from TEXT, technical_valid_to TEXT, business_valid_from TEXT, business_valid_to TEXT"


def _open_proposals_to_renewals(db):
    """SQLite macht eine Pflichtspalte nur durch Neuaufbau der Tabelle freiwillig."""
    former = [row[1] for row in db.execute("PRAGMA table_info(termination_proposals)")]
    if "term_end" in former:
        return
    db.execute(f"""
        CREATE TABLE termination_proposals_new (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            case_id INTEGER UNIQUE REFERENCES dunning_cases(id), event_code TEXT NOT NULL, ruleset TEXT NOT NULL,
            customer_id TEXT REFERENCES customers(id), term_end TEXT, reason TEXT, renewal_ruleset TEXT, acceptance_ruleset TEXT, details TEXT,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, {_TIMES},
            CHECK ((case_id IS NULL) = (term_end IS NOT NULL)),
            CHECK ((term_end IS NULL) = (customer_id IS NULL) AND (term_end IS NULL) = (reason IS NULL) AND (term_end IS NULL) = (renewal_ruleset IS NULL)
                   AND (term_end IS NULL) = (acceptance_ruleset IS NULL) AND (term_end IS NULL) = (details IS NULL))
        )
    """)
    names = ", ".join(former)
    db.execute(f"INSERT INTO termination_proposals_new ({names}) SELECT {names} FROM termination_proposals ORDER BY id")
    db.execute("DROP TABLE termination_proposals")
    db.execute("ALTER TABLE termination_proposals_new RENAME TO termination_proposals")


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    _open_proposals_to_renewals(db)
    db.execute("CREATE INDEX IF NOT EXISTS termination_proposals_policy ON termination_proposals(policy_id)")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS termination_proposal_per_term ON termination_proposals(policy_id, customer_id, term_end)
                  WHERE term_end IS NOT NULL""")
    db.execute("""CREATE TABLE IF NOT EXISTS document_proof_letters (
        id INTEGER PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id), outcome TEXT NOT NULL CHECK (outcome IN ('sent', 'failed')),
        ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL)""")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS document_proof_letter_sent_once ON document_proof_letters(document_id) WHERE outcome = 'sent'")
    db.execute("""CREATE TABLE IF NOT EXISTS document_receipts (
        id INTEGER PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id), source TEXT NOT NULL CHECK (source IN ('portal', 'post')),
        letter_id INTEGER REFERENCES document_proof_letters(id), received_on TEXT NOT NULL, ruleset TEXT NOT NULL,
        recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
        UNIQUE (document_id, source), CHECK ((source = 'post') = (letter_id IS NOT NULL)), CHECK (received_on <= effective_at))""")
    ensure_temporal(db, ("termination_proposals", "document_proof_letters", "document_receipts"))
    for table, columns in (("document_proof_letters", "document_id, outcome, ruleset, recorded_at, effective_at"),
                           ("document_receipts", "document_id, source, letter_id, received_on, ruleset, recorded_at, effective_at")):
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_final BEFORE UPDATE OF {columns} ON {table}
                       BEGIN SELECT RAISE(ABORT, 'Proof of receipt is final'); END""")
    known, now = {row[0] for row in db.execute("SELECT code FROM decision_reasons")}, utc_now()
    for values in demo_catalog.ADDED:
        if values["code"] not in known:
            number = journal.add(db, values, "system", now, origin="ruleset", ruleset=demo_catalog.ADDED_VERSION)
            journal.set_state(db, number, "released", None, "system", now)
