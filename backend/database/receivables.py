"""Forderungen, die der Versicherer heute gerichtlich geltend machen darf: gemahnte Beiträge und Rückforderungen aus Schäden."""
from decimal import Decimal

from . import clock, recovery_statement
from ..modules.billing import dunning, payments
from ..modules.claims import repository as claims
from ..modules.customers import deaths, identity
from ..modules.disputes import journal, recoveries
from ..modules.policies import holders


def _item(label, due, amount, currency, *, invoice_id=None, installment_id=None, claim_item_id=None):
    columns = {"invoice_id": invoice_id, "installment_id": installment_id, "claim_item_id": claim_item_id}
    return {"key": recoveries.key_of(columns), "columns": columns, "label": label, "due": due, "open": amount, "currency": currency}


def _premiums(db, policy_id, customer_id, today):
    currency = payments.account(db, policy_id, today, customer_id)["currency"]
    return [_item(charge["label"], charge["due"], charge["open"], currency, **charge["columns"]) for charge in dunning.collectable(db, policy_id, customer_id, today)]


def _reclaims(db, claim, today):
    """Rückforderungen nach Ablauf der Zahlungsfrist. Solange eine Klage gegen den Kunden läuft, kann sich die Leistung noch ändern."""
    if deaths.active(db, claim["customer_id"]) or journal.claims_contested(db, [claim["id"]]):
        return []
    found = []
    for part in claim["items"]:
        if not Decimal(part["reclaim"]) or part["defended"]:
            continue
        due = recoveries.RULES.reclaim_due(clock.business_day(part["decision"]["recorded_at"]))
        if due < today:
            found.append(_item(f"Rückforderung zu Schaden {claim['number']}, Teilschaden Nr. {part['position']}", due, part["reclaim"], part["currency"], claim_item_id=part["id"]))
    return found


def of_owner(db, policy_id, customer_id, claim_id, today, but=()):
    """Forderungen eines Kunden zu einem Vertrag oder Schaden, die niemand schon geltend macht. ``but`` nennt Forderungssachen, die nicht zählen."""
    found = _reclaims(db, claims.get(db, claim_id), today) if claim_id else _premiums(db, policy_id, customer_id, today)
    taken = recoveries.taken(db, policy_id, claim_id, but)
    return [item for item in found if item["key"] not in taken]


def open_amounts(db, recovery, today):
    """Heute offener Betrag je Forderung einer Forderungssache."""
    if recovery["claim_id"]:
        return {f"claim_item:{part['id']}": part["reclaim"] for part in claims.get(db, recovery["claim_id"])["items"]}
    customer = identity.canonical(db, recovery["customer_id"])
    if customer not in holders.parties(db, recovery["policy_id"], today):
        return {}
    return {f"charge:{key}": amount for key, amount in dunning.open_amounts(db, recovery["policy_id"], customer, today).items()}


def total(amounts):
    return str(sum(map(Decimal, amounts), Decimal("0.00")))


def available(db, today):
    """Alle Forderungen, zu denen ein Vorschlag möglich ist, je Kunde und Vertrag oder Schaden."""
    owners = [{"policy_id": policy_id, "customer_id": customer_id, "claim_id": None, "claim_number": None}
              for policy_id in dunning.expired_final_notices(db, today, proposed=True) for customer_id in holders.parties(db, policy_id, today)]
    owners += [{"policy_id": claim["policy_id"], "customer_id": identity.canonical(db, claim["customer_id"]), "claim_id": claim["id"], "claim_number": claim["number"]}
               for claim in claims.reclaimed(db)]
    result = []
    for owner in owners:
        items = of_owner(db, owner["policy_id"], owner["customer_id"], owner["claim_id"], today)
        if items:
            result.append({**owner, "items": [{key: item[key] for key in ("key", "label", "due", "open")}
                                               | {"limitation": recovery_statement.limitation(db, {**item["columns"], "due_date": item["due"]}, today)} for item in items],
                           "total": total(item["open"] for item in items), "currency": items[0]["currency"]})
    return sorted(result, key=lambda entry: entry["items"][0]["due"])
