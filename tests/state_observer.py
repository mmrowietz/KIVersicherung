"""Leitet die Zustände des Vorgangskatalogs aus den gespeicherten Daten ab und hält beobachtete Übergänge fest."""
from contextlib import contextmanager
from unittest.mock import patch

from backend.database import consequences
from backend.database.cancellation_journal import current_cancellation
from backend.database.policy_store import _cancelled_by
from backend.modules.billing import installments, mandates
from backend.modules.claims import repository as claims
from backend.modules.policies import holders, renewals

_ENDS = {"customer": "cancelled_customer", "insurer": "cancelled_insurer", "death": "ended_death"}


def _contract(db, policy_id):
    cancellation = current_cancellation(db, policy_id)
    if cancellation:
        return _ENDS[_cancelled_by(cancellation)]
    end = renewals.agreed_end(db, policy_id)
    return "expiring" if end and renewals._rejected(db, policy_id, end) else "active"


def _mandate(db, policy_id, day, customer_id):
    view = mandates.overview(db, policy_id, day, customer_id)
    if view["active"]:
        return "active"
    return "none" if not view["ended"] else "suspended" if view["ended"][-1]["ended_kind"] == "death" else "ended"


def _item(claim, item):
    if claim["reviewer"] is None:
        return "reported"
    if item["decision"] is None:
        return "in_review"
    return "payable" if float(item["payable"]) else "reclaim" if float(item["reclaim"]) else "closed"


def _states(db, event, context, day, customer_id):
    if event.category == "claim":
        claim_id = context.change.get("claim_id")
        claim = claims.get(db, claim_id) if claim_id else {"items": []}
        result = {("claim_item", item["id"]): _item(claim, item) for item in claim["items"]}
        return result | {("claim_payment", payment["id"]): payment["state"] for item in claim["items"] for payment in item["payments"]}
    start = installments.next_period(db, context.policy_id)
    result = {("contract", context.policy_id): _contract(db, context.policy_id)}
    if start:
        result["payment_frequency", start] = installments.terms_at(db, context.policy_id, start)["frequency"]
    # Eine Rücknahme gilt schon vor ihren Folgen, das Mandat ruht dann bereits nicht mehr.
    if event.code != "policyholder_death_retraction":
        result["mandate", customer_id] = _mandate(db, context.policy_id, day, customer_id)
    return result


@contextmanager
def observe():
    """Liefert eine Liste aus Vorfall, Gegenstand, Start- und Endzustand."""
    seen, original = [], consequences.apply

    def apply(db, event, context, **options):
        day = max(context.recorded[:10], context.snapshot["effective_at"])
        customer = holders.holder_at(db, context.policy_id, context.recorded[:10])
        before = _states(db, event, context, day, customer)
        result = original(db, event, context, **options)
        after = _states(db, event, context, day, customer)
        for key, state in after.items():
            start = before.get(key, "none" if event.category == "claim" else None)
            if event.code == "contract_expiry" and key[0] == "contract":  # Der Tageslauf speichert die Ablehnung vor dem Vorgang.
                start = "active"
            if start:
                seen.append((event.code, key[0], start, state))
        return result

    with patch.object(consequences, "apply", apply):
        yield seen


def undeclared(events, seen):
    """Beobachtete Übergänge, die im Katalog fehlen. Unveränderte Zustände zählen nur, wenn der Vorfall den Vertrag betrifft."""
    known = {(event.code, path["subject"], path["from"], path["to"]) for event in events for path in event.paths()}
    return sorted({entry for entry in seen if entry not in known and (entry[2] != entry[3] or entry[1] == "contract" and any(
        (entry[0], "contract") == item[:2] for item in known))})
