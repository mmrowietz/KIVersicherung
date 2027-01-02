"""Regel für kleine Schäden, siehe docs/schaden/kleine-schaeden.md.

Sie kennt nur die volle Zusage und die Abgabe an eine Person mit allen Gründen. Sie lehnt nie ab, kürzt nie und liest keine Belege.
Das Modul kennt weder Datenbank noch Uhr.
"""
import re
from dataclasses import dataclass, field
from decimal import Decimal

from . import decisions, dialogue
from ..ai.masking import HEALTH

ACTOR = "Kleinschadenregel"  # Ein eigener Name, damit jede Entscheidung der Regel erkennbar bleibt
GRANT, PERSON = "grant", "person"
COMPARISON, DECISION = "comparison", "decision"  # Stufe 1 rechnet nur mit, Stufe 2 entscheidet
REASON = "Ihre Angaben und der Beleg sind vollständig, Ihr Tarif deckt den Schaden. Wir übernehmen die Forderung in voller Höhe."
HINTS = {"same_file": "Dieselbe Datei liegt auch in einem anderen Schaden.",
         "same_invoice": "Rechnungsnummer und Aussteller stehen auch in einem anderen Schaden.",
         "same_day": "Derselbe Kunde hat zum selben Vertrag und Schadentag einen weiteren Schaden gemeldet."}
HINT_LABELS = {"same_file": "dieselbe Datei", "same_invoice": "dieselbe Rechnung", "same_day": "weiterer Schaden am selben Tag"}
HINT_OUTCOMES = {"confirmed": "Trifft zu", "dismissed": "Harmlos"}
# Absichtlich streng. Ein falscher Treffer kostet nur die Automatik.
CHILD = re.compile(r"\bkind(?:e?s|ern?)?\b|kinder|tochter|töchter|\bsohn|söhne|\benkel|\bbaby|säugling|minderjährig|jugendlich|schüler|\bkita\b|\d+[ -]?jährig|jahre alt", re.IGNORECASE)


@dataclass(frozen=True)
class SmallClaimRules:
    """Beträge nach Entscheidung E38. Dieselben Grenzen stehen als unabhängige Kontrolle in Migration v056."""
    version: str
    claim_limit: Decimal
    daily_limit: Decimal
    kinds: tuple[str, ...]
    unconfirmed_days: int = 180  # Löschfrist eines harmlosen oder ungeprüften Hinweises ab Entstehung
    confirmed_days: int = 365    # Löschfrist eines zutreffenden Hinweises ab Prüfung
    review_days: int = 14        # Eigene Frist, um einen Hinweis zu klären
    alarm_count: int = 20        # Ab so vielen Prüfungen einer Tatsache zählt ihr Anteil harmloser Treffer
    alarm_share: int = 90        # Ab diesem Anteil in Prozent entscheidet die Geschäftsleitung, ob die Tatsache noch taugt

    def __post_init__(self):
        if not self.version or not self.kinds or not 0 < self.claim_limit <= self.daily_limit or not 0 < self.unconfirmed_days <= self.confirmed_days \
                or not 0 < self.review_days < self.unconfirmed_days or self.alarm_count < 1 or not 0 < self.alarm_share <= 100:
            raise ValueError("Die Regel für kleine Schäden ist ungültig.")


RULES = SmallClaimRules("kleinschaden-demo-v2", Decimal("500"), Decimal("5000"), ("property_damage", "rental_damage", "borrowed_item", "favour_damage"))


@dataclass(frozen=True)
class Case:
    """Alles, was die Regel über einen Schaden weiß. ``claim`` ist die interne Schadenakte."""
    claim: dict
    demand: dict | None             # Neueste Bestätigung des Kunden
    earlier: tuple = ()             # Frühere Bestätigungen
    files: dict = field(default_factory=dict)  # Zustand der Dateien des Kunden je Kennung
    hints: tuple = ()               # Arten der Auffälligkeiten
    granted_today: Decimal = Decimal(0)
    changed: bool = False           # Neue Angaben seit der Bestätigung
    contact: bool = False           # Anliegen oder Einspruch zum Schaden
    acting: bool = False            # Stufe 2


@dataclass(frozen=True)
class Result:
    outcome: str
    reasons: tuple[dict, ...]
    total: Decimal

    @property
    def granted(self):
        return self.outcome == GRANT


COMPARISON_NOTE = ("Wir vergleichen Dateien, Rechnungsnummern und den Schadentag mit anderen Schäden. Stimmt etwas überein, prüft das eine Person und hört Sie an, bevor sie daraus "
                   "etwas ableitet. Eine Übereinstimmung allein führt nie zu einer Ablehnung.")


def blocks(outcomes, hints):
    """Ein ungeprüfter Hinweis hält alles auf, was dem Kunden schaden kann (Art. 22 DSGVO). Die volle Zusage bleibt möglich."""
    return any(outcome != "full" for outcome in outcomes) and any(hint["outcome"] is None for hint in hints)


def useless(reviewed, harmless, rules=RULES):
    """Liegt eine Tatsache so oft falsch, dass die Geschäftsleitung über sie entscheiden soll?"""
    return reviewed >= rules.alarm_count and harmless * 100 >= reviewed * rules.alarm_share


def _reason(code, text):
    return {"code": code, "text": text}


def offered(claim):
    """Ob das Portal nach der Forderung fragt: nur, wenn die Antwort der Regel helfen kann."""
    return not claim["in_defence"] and all(
        item["outcome"] == "insured" and item["decision"] is None and item["damage_kind"] in RULES.kinds
        and (item["finding"]["outcome"], item["finding"]["basis"]) == ("assigned", "dialogue") for item in claim["items"])


def _texts(claim, demand):
    yield from (entry[name] for entry in claim["statements"] for name in ("description", "location"))
    for item in claim["items"]:
        yield from (item["description"], item["claimant"], *(entry["content"] for entry in item["dialogue"]["entries"]))
    if demand:
        yield from (demand["recipient_name"], *(entry["issuer"] for entry in demand["items"]))


def _item_reasons(item, rules):
    name, finding = f"Teilschaden Nr. {item['position']}", item["finding"]
    if item["outcome"] != "insured":
        yield _reason("not_insured", f"{name}: Der Schutz am Schadentag ist zu klären.")
        return
    if finding["outcome"] != "assigned" or finding["basis"] != "dialogue":
        yield _reason("assignment", f"{name}: Der Dialog hat den Schaden keiner Leistung eindeutig zugeordnet.")
    if item["changed"]:
        yield _reason("cover_changed", f"{name}: Der Vertragsstand hat sich seit der Zuordnung geändert.")
    if item["damage_kind"] not in rules.kinds or item["reported_kind"] not in rules.kinds:
        yield _reason("kind", f"{name}: Diese Schadenart entscheidet immer eine Person.")
    facts = (dialogue.completed(item["dialogue"]["entries"]) or {"facts": {}})["facts"]
    if facts.get("damage_type") == "injury":
        yield _reason("health", f"{name}: Ein Mensch wurde verletzt.")
    if facts.get("causer") == "young_child":
        yield _reason("child", f"{name}: Ein Kind hat den Schaden verursacht.")
    elif facts.get("causer") != "insured":
        yield _reason("causer", f"{name}: Der Verursacher ist nicht als versicherte Person bestätigt.")
    if item["deductible"]:
        yield _reason("deductible", f"{name}: Der Tarif sieht eine Selbstbeteiligung vor.")
    if item["decision"] or item["advance"] or item["payments"]:
        yield _reason("decided", f"{name}: Es gibt schon eine Entscheidung oder Zahlung.")


def _same(first, second):
    return " ".join((first or "").split()).casefold() == " ".join((second or "").split()).casefold()


def _demand_reasons(case, rules):
    claim, demand = case.claim, case.demand
    if demand is None:
        yield _reason("no_demand", "Der Kunde hat Hergang, Verantwortung und Forderung nicht bestätigt.")
        return
    if case.changed:
        yield _reason("new_information", "Nach der Bestätigung des Kunden kamen neue Angaben oder Dateien hinzu.")
    if any(stated(former) != stated(demand) for former in case.earlier):
        yield _reason("contradiction", "Der Kunde hat frühere Angaben zur Forderung geändert.")
    if demand["liability"] != "accepted":
        yield _reason("liability", "Der Kunde bestreitet die Verantwortung. Zu prüfen ist auch die Abwehr der Forderung.")
    if demand["child"] != "no":
        yield _reason("child", "Ein Kind war beteiligt, oder der Kunde weiß es nicht.")
    entries = {entry["item_id"]: entry for entry in demand["items"]}
    for item in claim["items"]:
        entry, name = entries.get(item["id"]), f"Teilschaden Nr. {item['position']}"
        if entry is None or entry["assessment_id"] != item["assessment_id"]:
            yield _reason("incomplete", f"{name}: Zur heutigen Zuordnung fehlt die bestätigte Forderung.")
        elif case.files.get(entry["attachment_id"]) != "released":
            yield _reason("receipt", f"{name}: Der Beleg ist noch nicht geprüft oder nicht verwendbar.")
    named = [item["claimant"] for item in claim["items"] if item["claimant"]]
    if any(not _same(name, named[0]) for name in named):
        yield _reason("recipient", "Die Meldung nennt mehrere geschädigte Personen.")
    elif demand["recipient"] == "claimant" and named and not _same(demand["recipient_name"], named[0]):
        yield _reason("recipient", "Der Empfänger ist nicht die in der Meldung genannte geschädigte Person.")


def stated(demand):
    """Angaben einer Bestätigung ohne Zeitpunkt, zum Vergleich zweier Fassungen. Teilschäden und Zuordnung dürfen sich ändern."""
    return (demand["recipient"], demand["recipient_name"], demand["liability"], demand["child"],
            tuple(sorted((entry["item_id"], entry["amount"], entry["invoice_number"], entry["issuer"]) for entry in demand["items"])))


def total(demand):
    return sum((Decimal(entry["amount"]) for entry in demand["items"]), Decimal(0)) if demand else Decimal(0)


def _limit_reasons(case, rules):
    amount, claim = total(case.demand), case.claim
    if amount > rules.claim_limit:
        yield _reason("claim_limit", f"Die Forderung von {amount} EUR liegt über der Grenze von {rules.claim_limit} EUR je Schaden.")
    elif case.granted_today + amount > rules.daily_limit:
        yield _reason("daily_limit", f"Die Tagesgrenze von {rules.daily_limit} EUR für alle Zusagen der Regel ist erreicht.")
    positions = {item["id"]: item["position"] for item in claim["items"]}
    try:
        decisions.check_limits(claim["items"], {positions[entry["item_id"]]: entry["amount"] for entry in case.demand["items"]} if case.demand else {})
    except ValueError as error:
        yield _reason("coverage_limit", str(error))


def _claim_reasons(case):
    claim = case.claim
    if any(HEALTH.search(text) for text in _texts(claim, case.demand) if text):
        yield _reason("health", "Die Angaben enthalten Hinweise auf Gesundheit oder eine Verletzung.")
    if any(CHILD.search(text) for text in _texts(claim, case.demand) if text):
        yield _reason("child", "Die Angaben enthalten Hinweise auf ein Kind.")
    if claim["in_defence"] or claim["proceedings"]:
        yield _reason("defence", "Zum Schaden gibt es ein Verfahren.")
    if claim["advance_requests"]:
        yield _reason("advance", "Der Kunde hat einen Abschlag verlangt.")
    if claim["notes"]:
        yield _reason("note", "Zum Schaden gibt es eine interne Notiz.")
    if case.contact:
        yield _reason("contact", "Zum Schaden gibt es ein Anliegen oder einen Einspruch.")
    if case.acting and claim["reviewer"]:
        yield _reason("person_active", "Eine Person prüft den Schaden bereits.")
    for kind in case.hints:
        yield _reason(kind, HINTS[kind])


def held(result):
    """Die Sanktionsprüfung hält die Zahlung an. Ohne Zahlung sagt die Regel nichts zu."""
    return Result(PERSON, (_reason("payment_held", "Die Sanktionsprüfung hält die Zahlung an oder ist gerade nicht möglich."),), result.total)


def decisions_of(claim, demand):
    """Entscheidungen der Regel: je Teilschaden die volle bestätigte Forderung."""
    positions = {item["id"]: item["position"] for item in claim["items"]}
    return [decisions.Decision(positions[entry["item_id"]], entry["assessment_id"], "full", REASON, entry["amount"]) for entry in demand["items"]]


def assess(case, rules=RULES):
    """Volle Zusage nur ohne einen einzigen Grund dagegen. Alle Gründe werden genannt, nicht nur der erste."""
    reasons = [reason for item in case.claim["items"] for reason in _item_reasons(item, rules)]
    reasons += [*_demand_reasons(case, rules), *_limit_reasons(case, rules), *_claim_reasons(case)]
    unique = tuple({(reason["code"], reason["text"]): reason for reason in reasons}.values())
    return Result(PERSON if unique else GRANT, unique, total(case.demand))
