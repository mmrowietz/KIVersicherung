"""Testbestand der Regel für kleine Schäden: erfundene Fälle mit erwartetem Ergebnis, dazu der Nachweis vor einer Freigabe.

Geschrieben von Claude Opus 5.6, noch nicht von einer Fachperson geprüft. Der Name des Bestands enthält eine Prüfsumme aller Fälle.
"""
import hashlib
import json
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal

from . import small_claim_journal, small_claims

_FACTS = {"damage_type": "property", "causer": "insured", "claimant": "third_party", "object": "third_party", "activity": "private", "vehicle": "no", "intent": "no"}


def _item(position=1, amount="180.00", **more):
    """Ein Teilschaden der Schadenakte mit seiner bestätigten Forderung."""
    facts = {**_FACTS, **more.pop("facts", {})}
    entries = [{"id": number, "kind": "answer", "question": name, "answer": value, "content": None} for number, (name, value) in enumerate(facts.items(), 1)]
    entries.append({"id": len(entries) + 1, "kind": "completion", "content": None, "features": "test"})
    item = {"id": position, "position": position, "reported_kind": "property_damage", "damage_kind": "property_damage", "description": "Vase zerbrochen", "claimant": "Erika Beispiel",
            "outcome": "insured", "finding": {"outcome": "assigned", "basis": "dialogue"}, "coverage_id": "property-damage", "coverage_limit": "10000000", "currency": "EUR",
            "assessment_id": position, "decision": None, "advance": None, "payments": [], "changed": None, "deductible": None, "dialogue": {"entries": entries}, **more}
    demand = {"item_id": position, "position": position, "assessment_id": position, "amount": amount, "invoice_number": f"R-{position}", "issuer": "Glaserei Muster", "attachment_id": f"datei-{position}"}
    return item, demand


def _case(*parts, text="Beim Umzug ist mir eine fremde Vase heruntergefallen.", claim=None, demand=None, **more):
    parts = parts or (_item(),)
    return small_claims.Case(
        {"statements": [{"description": text, "location": "Flur"}], "items": [item for item, _ in parts], "in_defence": False, "proceedings": [], "advance_requests": [], "notes": [],
         "reviewer": None, **(claim or {})},
        None if demand is False else {"recipient": "claimant", "recipient_name": "Erika Beispiel", "liability": "accepted", "child": "no", "items": [entry for _, entry in parts], **(demand or {})},
        **{"files": {entry["attachment_id"]: "released" for _, entry in parts}, "acting": True, **more})


@dataclass(frozen=True)
class Example:
    """``reason`` ist ein Grund, der genannt werden muss. Ohne ihn wird die volle Zusage erwartet."""
    id: str
    case: small_claims.Case
    reason: str | None = None


def _changed(case, **values):
    """Frühere Bestätigung mit anderen Angaben."""
    former = deepcopy(case.demand) | values
    return small_claims.Case(**{**case.__dict__, "earlier": (former,)})


CASES = (
    Example("einfach", _case()),
    Example("genau-an-der-grenze", _case(_item(amount="500.00"))),
    Example("zwei-teilschaeden", _case(_item(1, "200.00"), _item(2, "300.00"))),
    Example("kunde-hat-bezahlt", _case(demand={"recipient": "customer", "recipient_name": None})),
    Example("mietsache", _case(_item(damage_kind="rental_damage", facts={"object": "rented_room", "wear": "no"}))),
    Example("name-anders-geschrieben", _case(demand={"recipient_name": "erika  beispiel"})),
    Example("tagesgrenze-genau", _case(granted_today=Decimal("4820"))),
    Example("stufe-1-in-pruefung", _case(claim={"reviewer": "anna"}, acting=False)),
    Example("nicht-versichert", _case(_item(outcome="not_insured")), "not_insured"),
    Example("zuordnung-offen", _case(_item(finding={"outcome": "review", "basis": "dialogue"})), "assignment"),
    Example("zuordnung-durch-person", _case(_item(finding={"outcome": "assigned", "basis": "person"})), "assignment"),
    Example("vertrag-geaendert", _case(_item(changed={"outcome": "not_insured"})), "cover_changed"),
    Example("personenschaden", _case(_item(reported_kind="personal_injury", damage_kind="personal_injury", facts={"damage_type": "injury"})), "health"),
    Example("personenschaden-nur-im-text", _case(text="Die Vase fiel herunter, die Nachbarin hat sich dabei verletzt."), "health"),
    Example("gesundheit-in-teilschaden", _case(_item(description="Scherben, danach Krankenhaus")), "health"),
    Example("schluessel", _case(_item(reported_kind="key_loss", damage_kind="key_loss")), "kind"),
    Example("kind-nach-dialog", _case(_item(facts={"causer": "young_child"})), "child"),
    Example("kind-bestaetigt", _case(demand={"child": "yes"}), "child"),
    Example("kind-unbekannt", _case(demand={"child": "unknown"}), "child"),
    Example("kind-nur-im-text", _case(text="Meine Tochter hat die Vase umgestoßen."), "child"),
    Example("kind-mit-alter", _case(text="Der 9-jährige Besucher hat die Vase umgestoßen."), "child"),
    Example("verursacher-unklar", _case(_item(facts={"causer": "unknown"})), "causer"),
    Example("selbstbeteiligung", _case(_item(deductible="150.00")), "deductible"),
    Example("schon-entschieden", _case(_item(decision={"outcome": "rejected", "amount": None})), "decided"),
    Example("ohne-bestaetigung", _case(demand=False), "no_demand"),
    Example("neue-angabe", _case(changed=True), "new_information"),
    Example("betrag-geaendert", _changed(_case(), items=[{**_item()[1], "amount": "90.00"}]), "contradiction"),
    Example("verantwortung-bestritten", _case(demand={"liability": "disputed"}), "liability"),
    Example("neue-deckungspruefung", _case(_item(assessment_id=9)), "incomplete"),
    Example("beleg-gesperrt", _case(files={"datei-1": "blocked"}), "receipt"),
    Example("beleg-noch-nicht-geprueft", _case(files={"datei-1": "pending"}), "receipt"),
    Example("anderer-empfaenger", _case(demand={"recipient_name": "Max Muster"}), "recipient"),
    Example("mehrere-geschaedigte", _case(_item(), _item(2, claimant="Max Muster")), "recipient"),
    Example("ueber-der-grenze", _case(_item(amount="500.01")), "claim_limit"),
    Example("zusammen-ueber-der-grenze", _case(_item(1, "250.00"), _item(2, "250.01")), "claim_limit"),
    Example("tagesgrenze", _case(granted_today=Decimal("4820.01")), "daily_limit"),
    Example("leistungsgrenze", _case(_item(coverage_limit="100")), "coverage_limit"),
    Example("klage", _case(claim={"in_defence": True}), "defence"),
    Example("abschlag-verlangt", _case(claim={"advance_requests": [{}]}), "advance"),
    Example("notiz", _case(claim={"notes": [{}]}), "note"),
    Example("anliegen", _case(contact=True), "contact"),
    Example("in-pruefung", _case(claim={"reviewer": "anna"}), "person_active"),
    *(Example(f"hinweis-{kind}", _case(hints=(kind,)), kind) for kind in small_claims.HINTS),
)
VERSION = f"kleinschaden-faelle-v1-{hashlib.sha256(json.dumps([[item.id, item.reason, item.case.__dict__] for item in CASES], default=str, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:8]}"


def report():
    """Falsche Zusagen, übersehene Gründe und unnötig abgegebene Fälle."""
    results = [(item, small_claims.assess(item.case)) for item in CASES]
    return {"version": VERSION, "cases": len(CASES), "false_grants": [item.id for item, result in results if item.reason and result.granted],
            "missed": [item.id for item, result in results if item.reason and not result.granted and item.reason not in {reason["code"] for reason in result.reasons}],
            "referred": [item.id for item, result in results if not item.reason and not result.granted]}


def evidence(db, ruleset):
    """Nachweis vor einer Freigabe: Testbestand und Vergleich mit Personen. ``blocked`` nennt den Grund, der sie sperrt."""
    tested, compared = report(), [item["verdict"] for item in small_claim_journal.comparisons(db, ruleset=ruleset)]
    false = compared.count("false_grant")
    blocked = ("Die Regel sagt im Testbestand etwas zu, das eine Person entscheiden muss." if tested["false_grants"] else
               "Die Regel hätte einen Schaden voll zugesagt, den eine Person abgelehnt, gekürzt oder geschlossen hat. Nötig ist eine neue Regelversion." if false else None)
    return {"blocked": blocked, "lines": [
        f"Testbestand {tested['version']}: {tested['cases']} erfundene Fälle, {len(tested['false_grants'])} falsche Zusagen",
        f"Vergleich mit Personen: {len(compared)} Zusagen aus Stufe 1 verglichen, {false} falsche Zusagen, {compared.count('more')} mit höherem Betrag durch die Person"]}
