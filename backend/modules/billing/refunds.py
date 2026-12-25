"""Erstattungen nach einem Widerruf: Auftrag, Konto und Ergebnis (§ 9 VVG). Die Auszahlung ist simuliert.

Ausgezahlt wird nur auf das Konto des Mandats oder auf eines, das der angemeldete Kunde nennt. IBAN verlassen das Modul maskiert.
"""
from datetime import date, timedelta

from . import mandates
from .payments import text_input
from ..customers import deaths
from ..policies import holders
from ...database.clock import business_day

RULESET = "withdrawal-refund-demo-v1"
REFUND_DAYS = 30
STATES = {"account_missing": "Konto fehlt", "ordered": "Auszahlung beauftragt", "paid": "ausgezahlt", "settled": "ohne Auszahlung erledigt"}


def _insert(db, table, values, recorded):
    values = {**values, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def open_order(db, policy_id):
    return db.execute("""
        SELECT o.* FROM refund_orders o WHERE o.policy_id = ? AND NOT EXISTS (SELECT 1 FROM refund_results r WHERE r.order_id = o.id)
        ORDER BY o.id DESC LIMIT 1
    """, (policy_id,)).fetchone()


def account_of(db, order, today):
    """Konto für die Auszahlung mit maskierter IBAN, sonst ``None``. Es muss am Tag der Auszahlung noch gelten."""
    if deaths.active(db, order["customer_id"]):
        return None
    row = db.execute("SELECT * FROM refund_accounts WHERE order_id = ? ORDER BY id DESC LIMIT 1", (order["id"],)).fetchone()
    if row is None:
        return None
    if row["mandate_id"] is None:
        return {"source": "portal", "account_holder": row["account_holder"], "iban": mandates.mask_iban(row["iban"])}
    mandate = mandates.refund_account(db, order["policy_id"], order["customer_id"], today)
    if mandate is None or mandate["id"] != row["mandate_id"]:
        return None
    return {"source": "mandate", "account_holder": mandate["account_holder"], "iban": mandates.mask_iban(mandate["iban"])}


def create(db, policy_id, customer_id, request_id, amount, currency, received_at, recorded):
    order_id = _insert(db, "refund_orders", {
        "policy_id": policy_id, "customer_id": customer_id, "request_id": request_id, "amount": amount, "currency": currency,
        "due_date": str(date.fromisoformat(business_day(received_at)) + timedelta(days=REFUND_DAYS)), "ruleset": RULESET}, recorded)
    mandate = mandates.refund_account(db, policy_id, customer_id, business_day(recorded))
    if mandate:
        _insert(db, "refund_accounts", {"order_id": order_id, "mandate_id": mandate["id"]}, recorded)
    return describe(db, open_order(db, policy_id), business_day(recorded))


def name_account(db, order, account_holder, iban, actor, recorded):
    _insert(db, "refund_accounts", {
        "order_id": order["id"], "account_holder": text_input(account_holder, "Der Kontoinhaber", required=True),
        "iban": mandates.normalize_iban(iban), "recorded_by": actor}, recorded)


def finish(db, order, payment_id, reason, recorded):
    _insert(db, "refund_results", {"order_id": order["id"], "outcome": "paid" if payment_id else "settled", "payment_id": payment_id,
                                   "reason": reason}, recorded)


def describe(db, order, today):
    result = db.execute("SELECT * FROM refund_results WHERE order_id = ?", (order["id"],)).fetchone()
    account = account_of(db, order, today) if result is None else None
    state = result["outcome"] if result else "ordered" if account else "account_missing"
    return {"amount": order["amount"], "currency": order["currency"], "due_date": order["due_date"], "state": state,
            "state_label": STATES[state], "account": account, "finished_on": result and result["effective_at"]}


def overview(db, policy_id, customer_id, today):
    """Jüngste Erstattung dieses Kunden zum Vertrag, sonst ``None``."""
    row = db.execute("SELECT * FROM refund_orders WHERE policy_id = ? ORDER BY id DESC LIMIT 1", (policy_id,)).fetchone()
    return describe(db, row, today) if row and holders.same(db, row["customer_id"], customer_id) else None


def policies_open(db):
    return [row[0] for row in db.execute("""
        SELECT DISTINCT o.policy_id FROM refund_orders o
        WHERE NOT EXISTS (SELECT 1 FROM refund_results r WHERE r.order_id = o.id)
          AND EXISTS (SELECT 1 FROM refund_accounts a WHERE a.order_id = o.id) ORDER BY o.policy_id
    """)]
