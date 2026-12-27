"""Zahlungen auf entschiedene Teilschäden: Protokoll, abgeleiteter Zustand und Prüfregeln.

Eine freigegebene Zahlung gilt als gezahlt. Ein offener Vorschlag ist überholt, sobald seine Entscheidung nicht mehr gilt.
"""
import json
from decimal import Decimal

from . import models
from ...database.clock import business_day

RECIPIENTS = {"customer": "Kunde", "claimant": "Geschädigte Person"}
STATES = {"pending": "Wartet auf Freigabe", "approved": "Gezahlt", "rejected": "Abgelehnt", "outdated": "Überholt"}
ZERO = Decimal("0.00")

# Die geltende Entscheidung beruht auf der neuesten Deckungsprüfung des Teilschadens.
_CURRENT_DECISION = """(SELECT MAX(id) FROM claim_decisions WHERE assessment_id = (
    SELECT MAX(id) FROM claim_item_assessments WHERE item_id = p.item_id))"""


def _insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
                      tuple(values.values())).lastrowid


def by_item(db, claim_ids):
    """Zahlungen sowie Summe der Rückzahlungen und des Verzichts auf Rückforderungen je Teilschaden."""
    payments, repaid, waived = {}, {}, {}
    chosen = "(SELECT id FROM claim_items WHERE claim_id IN (SELECT value FROM json_each(?)))"
    for row in db.execute(f"""
        SELECT p.item_id, p.id, p.recipient, p.recipient_name, p.amount, p.currency, p.recorded_by AS proposed_by,
               p.recorded_at AS proposed_at, r.reason, r.recorded_by AS decided_by, r.recorded_at AS decided_at,
               COALESCE(r.outcome, CASE WHEN p.decision_id = {_CURRENT_DECISION} THEN 'pending' ELSE 'outdated' END) AS state
        FROM claim_payments p LEFT JOIN claim_payment_decisions r ON r.payment_id = p.id
        WHERE p.item_id IN {chosen} ORDER BY p.id
    """, (json.dumps(claim_ids),)):
        payments.setdefault(row["item_id"], []).append({key: row[key] for key in row.keys() if key != "item_id"})
    for row in db.execute(f"SELECT item_id, amount, kind FROM claim_repayments WHERE item_id IN {chosen}", (json.dumps(claim_ids),)):
        totals = waived if row["kind"] == "waiver" else repaid
        totals[row["item_id"]] = totals.get(row["item_id"], ZERO) + Decimal(row["amount"])
    return payments, repaid, waived


def summary(decision, payments, repaid, waived=ZERO):
    """``decision`` ist die geltende Entscheidung oder der Abschlag. Gezahlter Betrag nach Rückzahlungen, dazu was noch zu zahlen oder zurückzufordern ist. Ein Verzicht mindert nur die Rückforderung."""
    paid = sum((Decimal(p["amount"]) for p in payments if p["state"] == "approved"), ZERO) - repaid
    difference = Decimal(decision["amount"] or 0) - paid if decision else ZERO
    return {"paid": str(paid), "payable": str(max(difference, ZERO).quantize(ZERO)),
            "reclaim": str(max(-difference - waived, ZERO).quantize(ZERO)), "waived": str(waived)}


def settled(item):
    return Decimal(item["payable"]) == Decimal(item["reclaim"]) == 0


def pending(db):
    """Vorschläge zu geltenden Entscheidungen, die auf eine Freigabe warten, älteste zuerst."""
    return [dict(row) for row in db.execute(f"""
        SELECT c.id AS claim_id, c.number, i.position, p.amount, p.currency, p.recorded_by AS proposed_by, p.recorded_at AS proposed_at
        FROM claim_payments p JOIN claim_items i ON i.id = p.item_id JOIN claims c ON c.id = i.claim_id
        WHERE NOT EXISTS (SELECT 1 FROM claim_payment_decisions WHERE payment_id = p.id) AND p.decision_id = {_CURRENT_DECISION}
        ORDER BY p.id
    """)]


def item_at(claim, position):
    item = next((item for item in claim["items"] if type(position) is int and item["position"] == position), None)
    if item is None:
        raise ValueError("Diesen Teilschaden gibt es nicht.")
    return item


def check_proposal(item, decision_id):
    if not (item["decision"] or item["advance"]) or item["decision_id"] != decision_id:
        raise ValueError("Die Entscheidung gilt nicht mehr oder fehlt. Bitte den Schaden neu öffnen.")
    if any(payment["state"] == "pending" for payment in item["payments"]):
        raise ValueError("Zu diesem Teilschaden wartet bereits eine Zahlung auf die Freigabe.")
    if Decimal(item["payable"]) <= 0:
        raise ValueError("Zu diesem Teilschaden ist nichts zu zahlen.")


def recipient(kind, name):
    if not isinstance(kind, str) or kind not in RECIPIENTS:
        raise ValueError("Der Empfänger ist der Kunde oder die geschädigte Person.")
    name = models.text(name, "Der Name der geschädigten Person", models.MAX_SHORT, required=kind == "claimant")
    if kind == "customer" and name:
        raise ValueError("Ein Name wird nur für die geschädigte Person angegeben.")
    return {"recipient": kind, "recipient_name": name}


def find(claim, payment_id):
    """Offene Zahlung mit ihrem Teilschaden. ``payment_id`` kommt aus dem Pfad."""
    for item in claim["items"]:
        for payment in item["payments"]:
            if str(payment["id"]) == payment_id:
                if payment["state"] != "pending":
                    raise ValueError(f"Diese Zahlung ist nicht mehr offen: {STATES[payment['state']]}.")
                return item, payment
    raise ValueError("Diese Zahlung gibt es nicht.")


def check_approval(item, payment, actor):
    if actor in (payment["proposed_by"], item["decided_by"]):
        raise ValueError("Die Freigabe benötigt eine zweite Person, die weder entschieden noch die Zahlung vorgeschlagen hat.")


def repayment(item, value):
    amount = models.amount(value, "Der Betrag")
    if amount is None or not 0 < Decimal(amount) <= Decimal(item["reclaim"]):
        raise ValueError(f"Die Rückzahlung muss über null liegen und darf die Rückforderung von {item['reclaim']} {item['currency']} "
                         "nicht übersteigen.")
    return amount


def propose(db, item, target, actor, recorded):
    return _insert(db, "claim_payments", {"item_id": item["id"], "decision_id": item["decision_id"], **target,
                                          "amount": item["payable"], "currency": item["currency"]}, actor, recorded)


def decide(db, payment_id, outcome, reason, actor, recorded):
    return _insert(db, "claim_payment_decisions", {"payment_id": payment_id, "outcome": outcome, "reason": reason}, actor, recorded)


def repay(db, item, amount, actor, recorded, kind="payment"):
    return _insert(db, "claim_repayments", {"item_id": item["id"], "kind": kind, "amount": amount, "currency": item["currency"]}, actor, recorded)
