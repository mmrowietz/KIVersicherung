"""Forderungen, die der Versicherer heute gerichtlich geltend machen darf: gemahnte Beiträge, Rückforderungen aus Schäden und Rückgriffe bei Dritten."""
from decimal import Decimal

from . import clock, recovery_statement
from ..modules.billing import dunning, payments
from ..modules.claims import recourse_journal, repository as claims
from ..modules.customers import deaths, identity
from ..modules.disputes import journal, recoveries
from ..modules.policies import holders


def _item(label, due, amount, currency, *, invoice_id=None, installment_id=None, claim_item_id=None, recourse_id=None):
    columns = {"invoice_id": invoice_id, "installment_id": installment_id, "claim_item_id": claim_item_id, "recourse_id": recourse_id}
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


def _recourse(db, case_id, today):
    """Ein bestrittener oder überfälliger Rückgriff. Gegner ist der Dritte, nicht der Kunde."""
    case = recourse_journal.find(db, case_id)
    if not (case["state"] == "disputed" or case["state"] == "demanded" and case["demand"]["due_on"] < today):
        return []
    return [_item(f"Rückgriff {case['number']} zu Schaden {case['claim_number']}", case["demand"]["due_on"], case["remaining"], case["demand"]["currency"], recourse_id=case_id)]


def of_owner(db, policy_id, customer_id, claim_id, recourse_id, today, but=()):
    """Forderungen eines Kunden zu einem Vertrag oder Schaden, die niemand schon geltend macht. ``but`` nennt Forderungssachen, die nicht zählen."""
    found = _recourse(db, recourse_id, today) if recourse_id else _reclaims(db, claims.get(db, claim_id), today) if claim_id else _premiums(db, policy_id, customer_id, today)
    taken = recoveries.taken(db, policy_id, claim_id, but)
    return [item for item in found if item["key"] not in taken]


def open_amounts(db, recovery, today):
    """Heute offener Betrag je Forderung einer Forderungssache."""
    if recovery["recourse_id"]:
        case = recourse_journal.find(db, recovery["recourse_id"])
        return {f"recourse:{case['id']}": case["remaining"] if case["state"] in ("demanded", "disputed") else "0.00"}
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
    owners = [{"policy_id": policy_id, "customer_id": customer_id, "claim_id": None, "claim_number": None, "recourse_id": None}
              for policy_id in dunning.expired_final_notices(db, today, proposed=True) for customer_id in holders.parties(db, policy_id, today)]
    owners += [{"policy_id": claim["policy_id"], "customer_id": identity.canonical(db, claim["customer_id"]), "claim_id": claim["id"], "claim_number": claim["number"], "recourse_id": None}
               for claim in claims.reclaimed(db)]
    owners += [{"policy_id": case["policy_id"], "customer_id": identity.canonical(db, case["customer_id"]), "claim_id": case["claim_id"], "claim_number": case["claim_number"],
                "recourse_id": case["id"]} for case in recourse_journal.live(db)]
    result = []
    for owner in owners:
        items = of_owner(db, owner["policy_id"], owner["customer_id"], owner["claim_id"], owner["recourse_id"], today)
        if items:
            result.append({**owner, "items": [{key: item[key] for key in ("key", "label", "due", "open")}
                                               | {"limitation": recovery_statement.limitation(db, {**item["columns"], "due_date": item["due"]}, today)} for item in items],
                           "total": total(item["open"] for item in items), "currency": items[0]["currency"]})
    return sorted(result, key=lambda entry: entry["items"][0]["due"])
