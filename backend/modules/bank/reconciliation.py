"""Täglicher Vergleich von Bank und Buchung. Jede Abweichung bleibt sichtbar, bis sie sich erledigt oder eine Person sie erklärt."""
from datetime import date, timedelta
from decimal import Decimal

from . import journal
from ..policies.periods import next_working_day

RULESET = "bank-abgleich-demo-v1"
WORKING_DAYS = 3  # So lange darf eine Auszahlung bis zur Bestätigung im Auszug brauchen
RECEIPT_DAYS = 7  # So lange darf eine Handbuchung auf ihren Umsatz warten
KINDS = {"unconfirmed": "Auszahlung fehlt im Kontoauszug", "unbanked": "Zahlungseingang fehlt im Kontoauszug", "gap": "Kontoauszüge schließen nicht aneinander an",
         "reversed": "Zugeordnete Buchung wurde von Hand aufgehoben"}


def _working_days_after(day, count):
    day = date.fromisoformat(day)
    for _ in range(count):
        day = next_working_day(day + timedelta(days=1))
    return str(day)


def _deviation(kind, subject, text, **more):
    return {"kind": kind, "label": KINDS[kind], "subject": str(subject), "text": text, **more}


def compare(db):
    """``(Letzter Tag der Auszüge, Zahl der Vergleiche, Abweichungen)``. Ohne Auszug gibt es nichts zu vergleichen."""
    statements = journal.statements(db)
    if not statements:
        return None, 0, []
    first, last = min(item["opened_on"] for item in statements), max(item["closed_on"] for item in statements)
    found, compared = [], 0
    for before, after in zip(statements, statements[1:]):
        compared += 1
        if Decimal(before["closing"]) != Decimal(after["opening"]) and (before["opened_on"], before["closed_on"]) != (after["opened_on"], after["closed_on"]):
            found.append(_deviation("gap", after["id"], f"Auszug {before['reference']} endet mit {before['closing']}, Auszug {after['reference']} beginnt mit {after['opening']} {after['currency']}."))
    for order in db.execute("""SELECT o.* FROM payment_orders o WHERE o.effective_at >= ? AND o.iban IS NOT NULL
                               AND NOT EXISTS (SELECT 1 FROM bank_assignments a WHERE a.order_id = o.id AND a.outcome IN ('confirmed', 'returned_payout'))""", (first,)):
        compared += 1
        if _working_days_after(order["effective_at"], WORKING_DAYS) <= last:
            found.append(_deviation("unconfirmed", order["id"], f"Auftrag {order['number']} vom {order['effective_at']} über {order['amount']} {order['currency']}.", policy_id=order["policy_id"]))
    for row in db.execute("""SELECT p.* FROM payments p WHERE p.kind = 'receipt' AND p.effective_at BETWEEN ? AND ?
                             AND NOT EXISTS (SELECT 1 FROM payments x WHERE x.related_payment_id = p.id) AND NOT EXISTS (SELECT 1 FROM bank_assignments a WHERE a.payment_id = p.id)""",
                          (first, str(date.fromisoformat(last) - timedelta(days=RECEIPT_DAYS)))):
        compared += 1
        found.append(_deviation("unbanked", row["id"], f"Eingang vom {row['effective_at']} über {row['amount']} {row['currency']} ist gebucht.", policy_id=row["policy_id"]))
    for row in db.execute("""SELECT a.entry_id, a.policy_id, e.amount, e.currency, e.booked_on FROM bank_assignments a JOIN bank_entries e ON e.id = a.entry_id
                             JOIN payments x ON x.related_payment_id = a.payment_id AND x.kind = 'correction' WHERE a.outcome IN ('booked', 'linked')"""):
        found.append(_deviation("reversed", row["entry_id"], f"Eingang vom {row['booked_on']} über {row['amount']} {row['currency']} ist nicht mehr gebucht. Bitte richtig buchen.", policy_id=row["policy_id"]))
    done = journal.cleared(db)
    return last, compared, [item for item in found if (item["kind"], item["subject"]) not in done]
