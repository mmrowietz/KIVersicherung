"""Ergebnis eines eigenen Verfahrens: zugesprochener Betrag, Verzicht auf den Rest und Schreiben an den Kunden."""
from decimal import Decimal

from . import claim_store, clock, receivables, settlement
from ..modules.billing import service as billing
from ..modules.billing.payments import positive_amount
from ..modules.claims import models, recourse_journal
from ..modules.claims import repository as claims
from ..modules.disputes import proceedings, recoveries
from ..modules.documents import service as documents

ZERO = Decimal("0.00")


def awarded(item, outcome, amount):
    """Zugesprochener Teil der eingereichten Forderung, einschließlich seitdem gezahlter Beträge, ohne Zinsen und Kosten."""
    given = amount not in (None, "")
    if outcome not in proceedings.needs_amount(item["kind"]):
        if given:
            raise ValueError("Zu diesem Ergebnis gehört kein Betrag. Voll zugesprochen ist immer der eingereichte.")
        return item["claimed_amount"] if outcome in proceedings.PAYING else None
    if not given:
        raise ValueError("Zu diesem Ergebnis gehört der Betrag, der dem Versicherer zusteht.")
    value = positive_amount(amount)
    if value >= Decimal(item["claimed_amount"]):
        raise ValueError(f"Der Betrag muss unter der eingereichten Forderung von {item['claimed_amount']} {proceedings.CURRENCY} liegen.")
    return str(value)


def _filed(db, item):
    amounts = proceedings.filed_amounts(db, item["id"])
    return [dict(entry, filed=amounts[entry["id"]]) for entry in recoveries.items(db, item["recovery_id"]) if entry["id"] in amounts]


def require_settled(db, item, today):
    amounts = receivables.open_amounts(db, recoveries.find(db, item["recovery_id"]), today)
    still = receivables.total(amounts.get(entry["key"], "0") for entry in _filed(db, item))
    if Decimal(still):
        raise ValueError(f"Im Konto sind noch {still} {proceedings.CURRENCY} offen. Bitte buchen Sie zuerst den Eingang.")


def _shares(filed, item, amounts):
    """Zugesprochener Betrag je Forderung. Zusammen ergeben sie das Ergebnis."""
    due = Decimal(item["amount"] or 0)
    if not due and amounts is None:
        return {entry["id"]: ZERO for entry in filed}
    if not isinstance(amounts, dict) or set(amounts) != {str(entry["position"]) for entry in filed}:
        raise ValueError("Bitte für jede Forderung angeben, wie viel davon zugesprochen ist, sonst 0.")
    shares = {entry["id"]: Decimal(models.amount(amounts[str(entry["position"])], "Der zugesprochene Betrag") or 0) for entry in filed}
    if any(shares[entry["id"]] > Decimal(entry["filed"]) for entry in filed):
        raise ValueError("Zugesprochen ist je Forderung höchstens der eingereichte Betrag.")
    if sum(shares.values()) != due:
        raise ValueError(f"Die Beträge je Forderung ergeben zusammen nicht das Ergebnis von {due} {proceedings.CURRENCY}.")
    return shares


def carry_out(db, item, amounts, actor, recorded):
    """Verzichtet auf den noch offenen Teil, der dem Versicherer nicht zusteht. Ob zu viel Gezahltes erstattet wird, klärt ein Mensch."""
    recovery, filed = recoveries.find(db, item["recovery_id"]), _filed(db, item)
    shares, still = _shares(filed, item, amounts), receivables.open_amounts(db, recovery, clock.business_day(recorded))
    done, lines, invoices = {}, [], {}
    for entry in filed:
        lost = Decimal(entry["filed"]) - shares[entry["id"]]
        waived = min(lost, Decimal(still.get(entry["key"], "0")))
        if waived and entry["invoice_id"]:
            invoices[entry["invoice_id"]] = invoices.get(entry["invoice_id"], ZERO) + waived
        elif waived and entry["recourse_id"]:
            recourse_journal.receive(db, entry["recourse_id"], "waiver", str(waived), entry["currency"], f"Ergebnis {item['number']}", actor, recorded)
        elif waived:
            claim = claims.get(db, recovery["claim_id"])
            part = next(part for part in claim["items"] if part["id"] == entry["claim_item_id"])
            claim_store.apply_event(db, "claim_reclaim_waiver", claim, recorded, {"item": part, "amount": str(waived), "actor": actor})
        done[str(entry["position"])] = {"awarded": str(shares[entry["id"]].quantize(ZERO)), "waived": str(waived.quantize(ZERO)), "overpaid": str((lost - waived).quantize(ZERO))}
        lines += [f"{entry['label']}: Wir verzichten auf {waived} {entry['currency']}."] if waived else []
        lines += [f"{entry['label']}: {lost - waived} {entry['currency']} sind bereits beglichen. Ob wir Ihnen etwas erstatten, teilen wir Ihnen gesondert mit."] if lost > waived else []
    for invoice_id, amount in invoices.items():
        settlement.waive(db, invoice_id, min(amount, billing.waivable(db, invoice_id)), recorded)
    return done, lines


def letter(db, item, outcome, recorded, content=None, changes=()):
    recovery = recoveries.find(db, item["recovery_id"])
    if recovery["recourse_id"]:
        return  # Das Verfahren betrifft einen Dritten. Der Kunde erhält dazu kein Schreiben.
    recipient, contact = settlement.reachable(db, recovery["customer_id"])
    amounts = receivables.open_amounts(db, recovery, clock.business_day(recorded))
    documents.create_recovery_result(
        db, recovery, dict(item, kind_label=proceedings.told_kind(item), outcome_label=proceedings.told(item["kind"], outcome)), recipient, recorded,
        still=receivables.total(amounts.get(entry["key"], "0") for entry in _filed(db, item)), content=content, changes=changes, internal=contact)
