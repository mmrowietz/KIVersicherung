"""Nebenforderungen und Verjährung eigener Klagen aus Mahnung, Konto, Schadenzahlungen und Verfahren. Rechnen: ``modules.disputes.ancillary``."""
from datetime import date, timedelta
from decimal import Decimal

from . import clock
from ..modules.billing import dunning
from ..modules.claims import recourse_journal
from ..modules.customers import identity
from ..modules.disputes import ancillary, proceedings
from ..modules.disputes.journal import _insert
from ..modules.documents import deliveries
from ..modules.products.business_events import DELIVERY_DAYS

LABELS = {"running": "verjährt nach dem", "suspended": "Verjährung durch das Verfahren gehemmt", "expired": "verjährt seit Ablauf des", "titled": "tituliert, verjährt nach dem"}


def _default_from(db, policy_id, item):
    """Erster Verzugstag: der Tag nach dem Zugang der ersten Mahnung. Bei Rückforderungen und Rückgriffen beginnen Zinsen erst mit der Zustellung (§ 291 BGB)."""
    if item["claim_item_id"] or item["recourse_id"]:
        return None
    column = "installment_id" if item["installment_id"] else "invoice_id"
    letters = [row[0] for row in db.execute(f"""SELECT n.document_id FROM dunning_notices n JOIN dunning_case_items i ON i.case_id = n.case_id
        WHERE i.{column} = ? ORDER BY n.effective_at, n.id""", (item[column],))]
    known = deliveries.by_policy(db, policy_id)
    days = [day for day in (known.get(letter, {}).get("delivered_on") for letter in letters) if day]
    return str(date.fromisoformat(min(days)) + timedelta(days=DELIVERY_DAYS + 1)) if days else None


def _balances(db, recovery, item, start, until, cap):
    """Offener Betrag ab Verzugsbeginn und nach jeder Buchung, höchstens ``cap``."""
    customer = identity.canonical(db, recovery["customer_id"])
    days = {start, *(row[0] for row in db.execute("SELECT DISTINCT effective_at FROM payments WHERE policy_id = ? AND effective_at > ? AND effective_at <= ?",
                                                  (recovery["policy_id"], start, until)))}
    result = []
    for day in sorted(days):
        amount = dunning.open_amounts(db, recovery["policy_id"], customer, day).get(item["key"].removeprefix("charge:"), "0")
        result.append((day, str(min(Decimal(amount), Decimal(cap)))))
    return result


def limitation(db, item, today):
    """``item`` nennt die Forderung mit ihren Spalten und der Fälligkeit. Alle Verfahren über sie zählen."""
    column = next(name for name in ("recourse_id", "claim_item_id", "installment_id", "invoice_id") if item[name])
    arisen = item["due_date"]
    if column == "recourse_id":  # Vorsichtig: Der Anspruch ging so über, wie der Kunde ihn hatte. Er entstand mit dem Schaden.
        arisen = recourse_journal.find(db, item[column])["occurred_on"]
    if column == "claim_item_id":  # Vorsichtig: Der Anspruch entsteht mit der ersten Auszahlung, nicht erst mit der Entscheidung über die Rückforderung.
        paid = db.execute("SELECT MIN(effective_at) FROM claim_payments WHERE item_id = ?", (item[column],)).fetchone()[0]
        arisen = min(filter(None, (paid, arisen)))
    known = [proceedings.find(db, row[0]) for row in db.execute(f"""SELECT DISTINCT p.proceeding_id FROM proceeding_recovery_items p JOIN recovery_items i ON i.id = p.item_id
        WHERE i.{column} = ?""", (item[column],)).fetchall()]
    result = ancillary.limitation(arisen, [
        {"filed_on": entry["received_on"], "ended_on": clock.business_day(entry["ended_at"]) if entry["ended_at"] else None,
         "title_on": entry["basis_on"] if entry["basis"] == "final" and entry["outcome"] in proceedings.PAYING else None} for entry in known], today)
    return dict(result, label=" ".join(filter(None, (LABELS[result["state"]], result["on"]))))


def calculate(db, recovery, amounts, until):
    """Aufstellung zu einem Tag. ``amounts`` nennt je Forderung den geltend gemachten Betrag. Kosten und Zinsen werden nirgends gebucht."""
    items = []
    for item in recovery["items"]:
        principal = amounts.get(item["id"])
        if not principal or not Decimal(principal):
            continue
        start = _default_from(db, recovery["policy_id"], item)
        balances = _balances(db, recovery, item, start, until, principal) if start and start <= until else []
        items.append({"item_id": item["id"], "position": item["position"], "principal": str(principal), "interest_from": start,
                      "interest": str(ancillary.interest(balances, start, until)), "limitation": limitation(db, item, until)})
    if not items:
        return None
    total = lambda name: sum((Decimal(entry[name]) for entry in items), Decimal("0.00"))
    former = recovery["previous_id"] and proceedings.find(db, recovery["previous_id"])["claimed_amount"]
    fee, credit = ancillary.court_fee(recovery["route"], total("principal"), former)
    daily = sum((Decimal(entry["principal"]) * ancillary.rate_on(until) / 36500 for entry in items if entry["interest_from"] and entry["interest_from"] <= until), Decimal(0))
    return {"until": until, "items": items, "principal": str(total("principal")), "interest": str(total("interest")), "daily_interest": str(daily.quantize(Decimal("0.0001"))),
            "rate": str(ancillary.rate_on(until)), "court_fee": str(fee), "court_fee_credit": str(credit), "court_fee_due": str(max(fee - credit, Decimal("0.00"))),
            "total": str(total("principal") + total("interest") + fee), "rate_known": until <= ancillary.KNOWN_UNTIL, "ruleset": ancillary.VERSION}


def save(db, proceeding_id, statement, currency, recorded):
    stamp = {"recorded_at": recorded, "effective_at": clock.business_day(recorded)}
    statement_id = _insert(db, "recovery_statements", {
        "proceeding_id": proceeding_id, "interest_until": statement["until"], "interest": statement["interest"], "court_fee": statement["court_fee"],
        "court_fee_credit": statement["court_fee_credit"], "currency": currency, "ruleset": statement["ruleset"], **stamp})
    for entry in statement["items"]:
        _insert(db, "recovery_statement_items", {
            "statement_id": statement_id, "item_id": entry["item_id"], "principal": entry["principal"], "interest_from": entry["interest_from"], "interest": entry["interest"],
            "limitation_state": entry["limitation"]["state"], "limitation_on": entry["limitation"]["on"], **stamp})


def saved(db, proceeding_id):
    row = db.execute("SELECT interest_until, interest, court_fee, court_fee_credit, currency, ruleset FROM recovery_statements WHERE proceeding_id = ?", (proceeding_id,)).fetchone()
    return dict(row) if row else None
