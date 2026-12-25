"""Aufträge, Ergebnisse und Schreiben zum Portalzugang. Die Codes liegen als Hashwert bei den Konten."""
from ..temporal import ensure_temporal

TABLES = ("portal_invitation_orders", "portal_invitation_results", "portal_letters")
_TIMES = {"technical_valid_from", "technical_valid_to", "business_valid_from", "business_valid_to"}
_PERSONAL = {"portal_letters": {"content"}}  # Den Text ersetzt nur der Löschlauf.


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS portal_invitation_orders (
            id TEXT PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id), customer_id TEXT NOT NULL REFERENCES customers(id),
            occasion TEXT NOT NULL CHECK (occasion IN ('contract', 'request')),
            ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE UNIQUE INDEX IF NOT EXISTS portal_invitation_one_per_contract ON portal_invitation_orders(policy_id) WHERE occasion = 'contract';
        CREATE INDEX IF NOT EXISTS portal_invitation_orders_customer ON portal_invitation_orders(customer_id);
        CREATE TABLE IF NOT EXISTS portal_invitation_results (
            order_id TEXT PRIMARY KEY REFERENCES portal_invitation_orders(id),
            outcome TEXT NOT NULL CHECK (outcome IN ('sent', 'has_account', 'blocked')),
            ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS portal_letters (
            id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES portal_invitation_orders(id), customer_id TEXT NOT NULL REFERENCES customers(id),
            kind TEXT NOT NULL CHECK (kind IN ('code', 'address_notice')), title TEXT NOT NULL, content TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, UNIQUE (order_id, kind)
        );
        CREATE INDEX IF NOT EXISTS portal_letters_customer ON portal_letters(customer_id);
    """)
    ensure_temporal(db, TABLES)
    for table in TABLES:
        final = [row[1] for row in db.execute(f"PRAGMA table_info({table})") if row[1] not in _TIMES | _PERSONAL.get(table, set())]
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS {table}_are_final BEFORE UPDATE OF {', '.join(final)} ON {table}
            BEGIN SELECT RAISE(ABORT, 'Portal access record is final'); END
        """)
