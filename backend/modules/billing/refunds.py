"""Auszahlung von Guthaben: Anlass, Auftrag, Konto und Ergebnis (§§ 9, 39 VVG). Die Auszahlung ist simuliert.

Ausgezahlt wird nur auf das Konto des Mandats oder auf eines, das der angemeldete Kunde nennt. Vollständige IBAN bleiben in der Abrechnung und im Zahlungsauftrag.
"""
import json
from datetime import date, timedelta

from . import mandates
from .payments import text_input
from ..bank import orders
from ..customers import deaths, identity
from ..policies import holders
from ...database.clock import business_day

RULESET = "credit-refund-demo-v2"  # v2: jedes Guthaben, nicht nur nach einem Widerruf
REFUND_DAYS = 30
IDLE_DAYS = 30   # So lange bleibt ein Guthaben im laufenden Vertrag ohne Bewegung stehen, die nächste Rechnung könnte es verbrauchen
CHANGE_DAYS = 7  # So lange wartet die Auszahlung nach einem Kontowechsel. Eine fremde Person im Portal soll kein Geld umleiten.
CAUSES = {"withdrawal": "Widerruf", "former_holder": "Wechsel des Versicherungsnehmers", "ended": "Ende des Vertrags", "idle": "Überzahlung im laufenden Vertrag"}
STATES = {"account_missing": "Konto fehlt", "ordered": "Auszahlung beauftragt", "paid": "ausgezahlt", "settled": "ohne Auszahlung erledigt"}


def _insert(db, table, values, recorded):
    values = {**values, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def open_orders(db, policy_id):
    return db.execute("""
        SELECT o.* FROM refund_orders o WHERE o.policy_id = ? AND NOT EXISTS (SELECT 1 FROM refund_results r WHERE r.order_id = o.id)
        ORDER BY o.id
    """, (policy_id,)).fetchall()


def open_order(db, policy_id, customer_id):
    return next((order for order in open_orders(db, policy_id) if holders.same(db, order["customer_id"], customer_id)), None)


def cause_of(db, policy_id, customer_id, current, today):
    """Warum ein Guthaben jetzt auszuzahlen ist, sonst ``None``. Ein laufender Vertrag behält es, solange sich auf dem Konto etwas bewegt."""
    if not holders.same(db, holders.holder_at(db, policy_id, today), customer_id):
        return "former_holder"
    if not mandates.running(db, policy_id, today):
        return "ended"
    moved = max([business_day(row["recorded_at"]) for row in (*current["invoices"], *current["payments"])], default=today)
    return "idle" if date.fromisoformat(moved) + timedelta(days=IDLE_DAYS) <= date.fromisoformat(today) else None


def payout_account(db, order, today):
    """Konto für die Auszahlung mit vollständiger IBAN, sonst ``None``. Es muss am Tag der Auszahlung noch gelten und darf keine Zahlung zurückgewiesen haben."""
    if deaths.active(db, order["customer_id"]):
        return None
    row = db.execute("SELECT * FROM refund_accounts WHERE order_id = ? ORDER BY id DESC LIMIT 1", (order["id"],)).fetchone()
    if row is None:
        return None
    if row["mandate_id"] is None:
        account = {"source": "portal", "account_holder": row["account_holder"], "iban": row["iban"], "since": row["effective_at"],
                   "replaced": _other_account(db, order, row["iban"])}
    else:
        mandate = mandates.refund_account(db, order["policy_id"], order["customer_id"], today)
        if mandate is None or mandate["id"] != row["mandate_id"]:
            return None
        account = {"source": "mandate", "account_holder": mandate["account_holder"], "iban": mandate["iban"], "since": mandate["effective_at"],
                   "replaced": _other_account(db, order, mandate["iban"])}
    return None if account["iban"] in orders.returned_ibans(db, order["customer_id"]) else account


def _other_account(db, order, iban):
    """Kannten wir zu diesem Kunden vorher ein anderes Konto? Dann ist es ein Wechsel und keine erste Angabe."""
    members = json.dumps(identity.members(db, order["customer_id"]))
    return db.execute("""
        SELECT 1 FROM sepa_mandates WHERE iban <> :iban AND customer_id IN (SELECT value FROM json_each(:members)) UNION ALL
        SELECT 1 FROM refund_accounts a JOIN refund_orders o ON o.id = a.order_id
        WHERE a.iban <> :iban AND o.customer_id IN (SELECT value FROM json_each(:members)) LIMIT 1""", {"iban": iban, "members": members}).fetchone() is not None


def payable_from(account):
    """Erster Tag, an dem auf dieses Konto gezahlt wird."""
    return str(date.fromisoformat(account["since"]) + timedelta(days=CHANGE_DAYS)) if account["replaced"] else account["since"]


def account_of(db, order, today):
    """Wie ``payout_account``, mit maskierter IBAN."""
    account = payout_account(db, order, today)
    return account and {"source": account["source"], "account_holder": account["account_holder"], "iban": mandates.mask_iban(account["iban"])}


def create(db, policy_id, customer_id, cause, request_id, amount, currency, received_at, recorded):
    """Nach einem Widerruf gilt die gesetzliche Frist, sonst zahlt der nächste Tageslauf."""
    wait = REFUND_DAYS if cause == "withdrawal" else 1
    _insert(db, "refund_orders", {
        "policy_id": policy_id, "customer_id": customer_id, "cause": cause, "request_id": request_id, "amount": amount, "currency": currency,
        "due_date": str(date.fromisoformat(business_day(received_at)) + timedelta(days=wait)), "ruleset": RULESET}, recorded)
    order = open_order(db, policy_id, customer_id)
    adopt_mandate(db, order, business_day(recorded), recorded)
    return describe(db, order, business_day(recorded))


def adopt_mandate(db, order, today, recorded):
    """Verwendet das geltende Mandat, solange der Kunde kein Konto genannt hat."""
    last = db.execute("SELECT mandate_id FROM refund_accounts WHERE order_id = ? ORDER BY id DESC LIMIT 1", (order["id"],)).fetchone()
    mandate = mandates.refund_account(db, order["policy_id"], order["customer_id"], today)
    if mandate and (last is None or last["mandate_id"] not in (None, mandate["id"])):
        _insert(db, "refund_accounts", {"order_id": order["id"], "mandate_id": mandate["id"]}, recorded)


def name_account(db, order, account_holder, iban, actor, recorded):
    iban = mandates.normalize_iban(iban)
    if iban in orders.returned_ibans(db, order["customer_id"]):
        raise ValueError("Auf dieses Konto kam eine Auszahlung zurück. Bitte nennen Sie ein anderes.")
    _insert(db, "refund_accounts", {
        "order_id": order["id"], "account_holder": text_input(account_holder, "Der Kontoinhaber", required=True),
        "iban": iban, "recorded_by": actor}, recorded)


def finish(db, order, payment_id, reason, recorded):
    _insert(db, "refund_results", {"order_id": order["id"], "outcome": "paid" if payment_id else "settled", "payment_id": payment_id,
                                   "reason": reason}, recorded)


def describe(db, order, today):
    result = db.execute("SELECT * FROM refund_results WHERE order_id = ?", (order["id"],)).fetchone()
    full = payout_account(db, order, today) if result is None else None
    state = result["outcome"] if result else "ordered" if full else "account_missing"
    wait = payable_from(full) if full else None
    return {"amount": order["amount"], "currency": order["currency"], "due_date": order["due_date"], "cause": order["cause"], "cause_label": CAUSES[order["cause"]], "state": state,
            "state_label": STATES[state], "account": account_of(db, order, today) if full else None, "waits_until": wait if wait and wait > today else None,
            "finished_on": result and result["effective_at"]}


def overview(db, policy_id, customer_id, today):
    """Jüngster Auftrag dieses Kunden zum Vertrag, sonst ``None``."""
    row = next((row for row in db.execute("SELECT * FROM refund_orders WHERE policy_id = ? ORDER BY id DESC", (policy_id,)).fetchall()
                if holders.same(db, row["customer_id"], customer_id)), None)
    return describe(db, row, today) if row else None


def without_account(db, today):
    """Offene Aufträge, zu denen ein nutzbares Konto fehlt."""
    rows = db.execute("SELECT o.* FROM refund_orders o WHERE NOT EXISTS (SELECT 1 FROM refund_results r WHERE r.order_id = o.id) ORDER BY o.id").fetchall()
    return [dict(row) for row in rows if payout_account(db, row, today) is None]


def credits(db):
    """Verträge und Kunden mit Guthaben."""
    return [(row["policy_id"], row["customer_id"]) for row in db.execute("""
        SELECT policy_id, customer_id FROM (
            SELECT policy_id, customer_id, CAST(ROUND(CAST(amount AS REAL) * 100) AS INTEGER) AS cents FROM invoices
            UNION ALL SELECT policy_id, customer_id, -CAST(ROUND(CAST(amount AS REAL) * 100) AS INTEGER) FROM payments
        ) GROUP BY policy_id, customer_id HAVING SUM(cents) < 0 ORDER BY policy_id, customer_id""")]


def policies_open(db):
    """Verträge mit offenem Auftrag oder mit Guthaben, für das noch keiner besteht."""
    return sorted({row[0] for row in db.execute("""
        SELECT DISTINCT o.policy_id FROM refund_orders o WHERE NOT EXISTS (SELECT 1 FROM refund_results r WHERE r.order_id = o.id)
    """)} | {policy_id for policy_id, _ in credits(db)})
