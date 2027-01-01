"""Sachverständige zulassen, nach Regel beauftragen, Gutachten und Rechnung erfassen."""
import json
from contextlib import closing
from uuid import uuid4

from . import clock, health_store, payout_store, sanctions_store, settlement
from .claim_store import _LABELS, _item, write_claim
from .store import open_store
from ..modules.billing.mandates import mask_iban, normalize_iban
from ..modules.claims import models, repository
from ..modules.governance import journal as governance
from ..modules.injuries import experts

RULES = experts.RULES


class UnknownExpert(LookupError):
    pass


def _public(item):
    return dict(item, iban=mask_iban(item["iban"]))


def listed(db):
    return [_public(item) for item in experts.listed(db)]


def admit(name, field, contact, iban, qualification, independence, privacy, actor, path=None):
    """Aufnahme in den Kreis durch die Geschäftsleitung, mit Nachweis von Eignung, Unabhängigkeit und Datenschutz."""
    if field not in tuple(experts.FIELDS):
        raise ValueError("Bitte ein Fachgebiet wählen.")
    values = {"name": models.text(name, "Der Name", models.MAX_SHORT, required=True), "field": field, "contact": models.text(contact, "Der Kontakt", models.MAX_SHORT, required=True),
              "iban": normalize_iban(iban), "qualification": models.text(qualification, "Der Nachweis der Eignung", models.MAX_ITEM, required=True),
              "independence": models.text(independence, "Die Prüfung der Unabhängigkeit", models.MAX_ITEM, required=True),
              "privacy": models.text(privacy, "Die Prüfung des Datenschutzes", models.MAX_ITEM, required=True), "ruleset": RULES.version}
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if any(item["admitted"] and item["field"] == field and item["name"].casefold() == values["name"].casefold() for item in experts.listed(db)):
            raise ValueError("Diese Stelle ist für das Fachgebiet schon zugelassen.")
        governance.insert(db, "experts", values, actor, clock.utc_now())


def end(expert_id, reason, actor, path=None):
    """Keine neuen Aufträge mehr. Laufende bleiben bestehen."""
    reason = models.text(reason, "Die Begründung", models.MAX_ITEM, required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        item = next((entry for entry in experts.listed(db) if entry["id"] == expert_id), None)
        if item is None:
            raise UnknownExpert("Sachverständige Stelle nicht gefunden.")
        if not item["admitted"]:
            raise ValueError("Die Zulassung ist schon beendet.")
        governance.insert(db, "expert_endings", {"expert_id": expert_id, "reason": reason}, actor, clock.utc_now())


def _prepare(db, claim, position, data, actor, today):
    """Auswahl und Inhalt des Auftrags. Vorschau und Auftrag nehmen denselben Weg."""
    if claim["reviewer"] != actor:
        raise ValueError("Bitte den Schaden zuerst selbst in Prüfung nehmen.")
    item, customer = _item(claim, position), settlement.recipient(db, claim["customer_id"])
    names = [f"{customer['first_name']} {customer['last_name']}", *(entry["claimant"] for entry in claim["items"])]
    private = [*(customer[key] for key in ("first_name", "last_name", "street", "postal_code", "email")), *(word for name in names[1:] if name for word in name.split()), claim["policy_id"], claim["number"]]
    values = experts.read(data["field"], data["questions"], data["facts"], data["fee"], data["due_on"], today, private)
    documents = data["documents"]
    if not isinstance(documents, list) or len(set(map(str, documents))) != len(documents) or not all(isinstance(entry, str) for entry in documents):
        raise ValueError("Die Auswahl der Unterlagen ist ungültig.")
    if documents and values["field"] != "medical":
        raise ValueError("Unterlagen aus der Gesundheitsakte erhält nur ein medizinisches Gutachten.")
    withdrawn = {entry["expert_id"] for entry in experts.of_claim(db, claim["id"]) if entry["state"] == "withdrawn"}
    if any(entry["item_id"] == item["id"] and entry["state"] == "commissioned" and entry["field"] == values["field"] for entry in experts.of_claim(db, claim["id"])):
        raise ValueError("Zu diesem Teilschaden läuft in diesem Fachgebiet schon ein Auftrag.")
    expert = experts.choose(experts.listed(db), values["field"], names, withdrawn)
    if expert is None:
        raise ValueError("Für dieses Fachgebiet ist keine geeignete Stelle zugelassen. Die Geschäftsleitung kann eine aufnehmen.")
    count = db.execute("SELECT COUNT(*) FROM expert_commissions WHERE number LIKE ?", (f"GUT-{today[:4]}-%",)).fetchone()[0]
    found = experts.content(f"GUT-{today[:4]}-{count + 1:06d}", expert, claim, _LABELS.get(item["damage_kind"], item["damage_kind"]), values, len(documents))
    return item, expert, values, documents, found


def preview(claim_id, position, data, actor, path=None):
    """Zeigt genau, was die Stelle erhielte. Gespeichert wird nichts."""
    with closing(open_store(path)) as db:
        _, _, _, _, found = _prepare(db, repository.get(db, claim_id), position, data, actor, clock.today())
        return {"content": found, "labels": experts.CONTENT, "sha256": experts.checksum(found)}


def commission(claim_id, position, data, sha256, actor, path=None):
    """Beauftragt die von der Regel gewählte Stelle mit dem gezeigten Inhalt. Die App versendet nichts."""
    if isinstance(data.get("documents"), list) and data["documents"]:
        health_store.require_releasable(claim_id, position, data["documents"], actor)
    numbers = []

    def action(db, claim, members, recorded):
        item, expert, values, documents, found = _prepare(db, claim, position, data, actor, clock.business_day(recorded))
        if experts.checksum(found) != sha256:
            raise ValueError("Der Auftrag hat sich seit der Vorschau geändert. Bitte neu prüfen.")
        governance.insert(db, "expert_commissions", {"number": found["commission"], "claim_id": claim_id, "item_id": item["id"], "expert_id": expert["id"],
                                                     "content": json.dumps(found, ensure_ascii=False, sort_keys=True), "sha256": sha256, "fee": values["fee"], "currency": found["currency"],
                                                     "due_on": values["due_on"], "ruleset": RULES.version}, actor, recorded)
        numbers.append((documents, found["commission"]))
        if documents:
            health_store.release(documents, found["commission"], actor)
    write_claim(claim_id, action, path=path)
    return numbers[0][1]


def _write(commission_id, action, path):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        item = experts.find(db, commission_id)
        if item is None:
            raise UnknownExpert("Auftrag nicht gefunden.")
        action(db, item, clock.utc_now())
        return item["claim_id"]


def record_result(commission_id, outcome, finding, summary, actor, path=None):
    """Gutachten oder zurückgezogener Auftrag. Das Ergebnis ändert am Schaden nichts, darüber entscheidet eine Person."""
    if outcome not in tuple(experts.RESULTS) or (outcome == "report") != (finding in tuple(experts.FINDINGS)):
        raise ValueError("Bitte das Ergebnis wählen, bei einem Gutachten mit seiner Aussage.")
    summary = models.text(summary, "Die Zusammenfassung", models.MAX_DESCRIPTION, required=True)

    def action(db, item, recorded):
        if item["state"] != "commissioned":
            raise ValueError("Zu diesem Auftrag steht das Ergebnis schon fest.")
        if experts.masking.HEALTH.search(summary):
            raise ValueError("Der Text enthält vermutlich Gesundheitsangaben. Bitte das Gutachten in der Gesundheitsakte ablegen und hier nur darauf verweisen.")
        governance.insert(db, "expert_results", {"commission_id": commission_id, "outcome": outcome, "finding": finding, "summary": summary}, actor, recorded)
    return _write(commission_id, action, path)


def record_invoice(commission_id, number, amount, actor, path=None):
    """Eine Regel vergleicht die Rechnung mit dem Auftrag und zahlt sie, wenn sie passt. Auch eine abgewiesene bleibt gespeichert."""
    number, value = models.text(number, "Die Rechnungsnummer", models.MAX_SHORT, required=True), models.amount(amount, "Der Betrag")
    if value is None or not float(value):
        raise ValueError("Der Betrag liegt über null.")

    def action(db, item, recorded):
        outcome, reason = experts.check_invoice(item, number, value, any(entry["outcome"] == "paid" for entry in item["invoices"]))
        invoice = str(uuid4())
        if outcome == "paid":
            expert = next(entry for entry in experts.listed(db) if entry["id"] == item["expert_id"])
            payout_store.order_expert(db, expert, repository.get(db, item["claim_id"]), value, item["currency"], invoice, experts.ACTOR, recorded)
        governance.insert(db, "expert_invoices", {"id": invoice, "commission_id": commission_id, "number": number, "amount": value, "currency": item["currency"], "outcome": outcome,
                                                  "reason": reason, "ruleset": RULES.version}, actor, recorded)
    return sanctions_store.guarded(path, lambda: _write(commission_id, action, path))


def problems(db, today):
    """Überfällige Aufträge für den Arbeitskorb."""
    for item in experts.open_ones(db):
        if item["due_on"] <= today:
            yield item["id"], f"Gutachten {item['number']}, Schaden {item['claim_number']}", "Das Gutachten fehlt. Bitte nachfragen oder den Auftrag zurückziehen.", item["due_on"], item["claim_id"]
