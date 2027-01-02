"""Abwehr einer Klage gegen den Kunden: aufnehmen, Ergebnis als Schadenentscheidung umsetzen und den Kunden informieren."""
from contextlib import closing
from decimal import Decimal

from . import claim_store, clock, consequences, settlement
from .store import open_store
from ..modules.claims import decisions, models, repository
from ..modules.customers import identity
from ..modules.customers.privacy import measures
from ..modules.disputes import proceedings
from ..modules.documents import service as documents


def _concerned(claim, positions):
    if not isinstance(positions, list) or not positions or any(type(value) is not int for value in positions) or len(set(positions)) != len(positions):
        raise ValueError("Bitte mindestens einen betroffenen Teilschaden angeben.")
    found = [item for item in claim["items"] if item["position"] in positions]
    if len(found) != len(positions):
        raise ValueError("Mindestens einen dieser Teilschäden gibt es nicht.")
    return found


def require_stored(db, claim):
    """Gelöschte Akten nehmen nichts mehr auf. Eine eingeschränkte Verarbeitung hindert die Verteidigung nicht (Art. 18 Abs. 2 DSGVO)."""
    measures.require_not_erased(db, identity.canonical(db, claim["customer_id"]))
    claim_store.require_contract(db, claim["policy_id"], identity.members(db, claim["customer_id"]))


def open_defence(claim_id, body, subject, received_on, claimant, positions, actor, reference=None, claimed_amount=None, path=None):
    """Nimmt eine Klage oder einen Mahnbescheid gegen den Kunden auf. Das kann jedes interne Konto."""
    details = {"body": models.text(body, "Das Gericht", models.MAX_SHORT, required=True), "reference": models.text(reference, "Das Aktenzeichen", models.MAX_SHORT),
               "subject": models.text(subject, "Der Gegenstand der Klage", models.MAX_DESCRIPTION, required=True), "received_on": clock.effective_date(received_on),
               "opened_by": "claimant"}
    claimant, amount = models.text(claimant, "Die geschädigte Person", models.MAX_SHORT, required=True), models.amount(claimed_amount, "Die Forderung")
    if amount is not None and not Decimal(amount):
        raise ValueError("Die Forderung muss über null liegen.")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        claim, recorded = repository.get(db, claim_id), clock.utc_now()
        require_stored(db, claim)
        if not claim["occurred_on"] <= details["received_on"] <= clock.business_day(recorded):
            raise ValueError("Der Eingang liegt zwischen dem Schadentag und heute.")
        for item in _concerned(claim, positions):
            claim_store.require_current_cover(db, claim, item)
            if item["outcome"] != "insured":
                raise ValueError(f"Für Teilschaden Nr. {item['position']} bestand kein Versicherungsschutz. Die Abwehr ist deshalb nicht möglich. "
                                 "Der Kunde kann der Deckungsentscheidung widersprechen.")
        claim_store.apply_event(db, "claim_defence", claim, recorded, {
            "owner": {"claim_id": claim["id"], "claimant": claimant, "claimed_amount": amount}, "details": details,
            "item_ids": [item["id"] for item in _concerned(claim, positions)], "actor": actor}, "third_party")
        return claim_store.claim_file(db, claim_id)


def plan(db, item, amounts):
    """Schadenentscheidungen, mit denen die betroffenen Teilschäden dem Ergebnis entsprechen. Leer, wenn sie es schon tun."""
    claim, linked = repository.get(db, item["claim_id"]), set(proceedings.item_ids(db, item["id"]))
    require_stored(db, claim)
    reason = f"Ergebnis des Verfahrens {item['number']}: {proceedings.told('defence', item['outcome'])}."
    return decisions.for_judgment(claim["items"], linked, amounts, item["amount"], reason, partial=item["outcome"] == "partly_upheld")


def carry_out(db, item, decided, actor, recorded):
    """Speichert die Entscheidungen. Die Zahlung bleibt ein eigener Vorgang mit zweiter Person."""
    if not decided:
        return []
    claim = repository.get(db, item["claim_id"])
    if claim["reviewer"] != actor or claim["new_information"]:
        claim_store.apply_event(db, "claim_review", claim, recorded, {"actor": actor})
        claim = repository.get(db, claim["id"])
    claim_store.decide(db, claim, decided, actor, recorded, judged=True)
    currency = {part["position"]: part["currency"] for part in claim["items"]}
    return [f"Für Teilschaden Nr. {entry.position} leisten wir insgesamt {entry.amount} {currency[entry.position]} an die geschädigte Person." if entry.amount else
            f"Für Teilschaden Nr. {entry.position} leisten wir nichts." for entry in decided]


def letter(db, item, outcome, recorded, content=None, changes=(), provisional=False):
    claim, linked = repository.get(db, item["claim_id"]), proceedings.item_ids(db, item["id"])
    recipient, contact = settlement.reachable(db, claim["customer_id"])
    positions = [part["position"] for part in claim["items"] if part["id"] in linked]
    documents.create_defence_result(db, claim, dict(item, kind_label=proceedings.told_kind(item), outcome_label=proceedings.told("defence", outcome)),
                                    positions, recipient, recorded, content=content, changes=changes, provisional=provisional, internal=contact)


def refresh_reserves(db, item, actor, recorded):
    consequences.update_claim_reserves(db, item["claim_id"], actor, recorded)
