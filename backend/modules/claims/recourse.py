"""Regel für den Rückgriff bei Dritten, siehe docs/schaden/rueckgriff.md. Das Modul kennt weder Datenbank noch Uhr.

Grundlage ist der Übergang der Ansprüche des Kunden nach § 86 VVG, bei mehreren Schädigern meist der Ausgleich nach Köpfen (§ 426 BGB).
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_DOWN, Decimal

from . import models

ACTOR = "Rückgriffsregel"  # Ein eigener Name, damit jede Forderung der Regel erkennbar bleibt
KINDS = {"person": "Privatperson", "company": "Unternehmen", "insurer": "Versicherer"}
RELATIONS = {"none": "Keine", "household": "Lebt mit dem Kunden in einem Haushalt", "insured": "Mitversichert", "unknown": "Nicht bekannt"}
LIABLE = {"yes": "Ja", "no": "Nein", "unknown": "Nicht geklärt"}
ANSWERS = {"accepted": "Anerkannt", "disputed": "Bestritten"}
RECEIPTS = {"payment": "Zahlung", "waiver": "Verzicht"}
STATES = {"open": "Anspruch ist zu prüfen", "demanded": "Gefordert", "disputed": "Bestritten", "settled": "Erledigt", "dropped": "Nicht weiterverfolgt"}
LIVE = ("open", "demanded", "disputed")
EXCLUDED = ("household", "insured")  # § 86 Abs. 3 VVG. Die Ausnahme bei Vorsatz nutzt die App nicht.
MAX_PARTIES = 10
ADDRESS = ("street", "postal_code", "city")
CUSTOMER_FIELDS = ("kind", "name", *ADDRESS, "relation", "facts")
ZERO = Decimal("0.00")


@dataclass(frozen=True)
class RecourseRules:
    version: str
    minimum: Decimal   # Kleinere Beträge kosten mehr, als sie bringen
    due_days: int      # Zahlungsfrist einer Forderung

    def __post_init__(self):
        if not self.version or self.minimum <= 0 or self.due_days < 1:
            raise ValueError("Regelversion, Untergrenze und Zahlungsfrist werden benötigt.")

    def due_on(self, today):
        return str(date.fromisoformat(today) + timedelta(days=self.due_days))


RULES = RecourseRules("rueckgriff-demo-v1", Decimal("50"), 30)


def _choice(value, known, label):
    if not isinstance(value, str) or value not in known:
        raise ValueError(f"{label} ist auszuwählen.")
    return value


def read_party(values, by_customer):
    """Geprüfte Angaben zu einem Beteiligten. Über die Mithaftung urteilt nur die Schadenbearbeitung."""
    fields = set(CUSTOMER_FIELDS) | (set() if by_customer else {"liable"})
    if not isinstance(values, dict) or set(values) != fields:
        raise ValueError("Die Angaben zum Beteiligten sind unvollständig oder enthalten unbekannte Angaben.")
    result = {"kind": _choice(values["kind"], KINDS, "Die Art des Beteiligten"), "name": models.text(values["name"], "Der Name", models.MAX_SHORT, required=True),
              **{key: models.text(values[key], "Die Anschrift", models.MAX_SHORT) or None for key in ADDRESS},
              "relation": _choice(values["relation"], RELATIONS, "Die Beziehung zum Kunden"), "facts": models.text(values["facts"], "Die Beobachtung", models.MAX_ITEM, required=True),
              "liable": "unknown" if by_customer else _choice(values["liable"], LIABLE, "Die Mithaftung")}
    if len({result[key] is None for key in ADDRESS}) != 1:
        raise ValueError("Bitte die Anschrift vollständig angeben oder ganz weglassen.")
    return result


def excluded(party):
    """Gegen diese Person ist kein Rückgriff möglich oder begründet."""
    return party["relation"] in EXCLUDED or party["liable"] == "no"


def default_share(parties, only_titles):
    """Anteil in Prozent: nach Köpfen zwischen dem Kunden und allen möglichen Mithaftenden. Beim Forderungsausfall schuldet der Dritte alles."""
    return 100 if only_titles else max(1, 100 // (1 + sum(not excluded(party) for party in parties)))


def share_of(paid, share):
    return (Decimal(paid) * share / 100).quantize(ZERO, ROUND_DOWN)


@dataclass(frozen=True)
class Facts:
    """Was die Regel über die Zahlungen zu einem Schaden weiß."""
    paid: Decimal                 # Alle Leistungen abzüglich Rückzahlungen
    only_titles: bool = False     # Alles Gezahlte ist Forderungsausfall
    other_causer: bool = False    # Nach dem Schadendialog hat eine andere Person den Schaden verursacht
    customer_part: bool = False   # Selbstbeteiligung oder Teilleistung
    contested: bool = False       # Einspruch oder Verfahren zum Schaden
    expired: bool = False         # Der Anspruch ist nach vorsichtiger Rechnung verjährt


@dataclass(frozen=True)
class Finding:
    outcome: str  # none, person, demand
    reasons: tuple[str, ...]


def assess(party, facts, share, rules=RULES):
    """Ergebnis zu einem Beteiligten mit allen Gründen, aus denen die Regel nicht selbst fordert."""
    if party["relation"] in EXCLUDED:
        return Finding("none", (f"{RELATIONS[party['relation']]}: Der Rückgriff ist gesperrt (§ 86 Abs. 3 VVG).",))
    if party["liable"] == "no":
        return Finding("none", ("Nach der Akte haftet der Beteiligte nicht mit.",))
    if (amount := share_of(facts.paid, share)) < rules.minimum:
        return Finding("none", (f"Der mögliche Betrag von {amount} EUR liegt unter der Grenze von {rules.minimum} EUR.",))
    doubts = [text for holds, text in (
        (party["kind"] == "person", "Der Beteiligte ist eine Privatperson. Darüber entscheidet die Rolle legal."),
        (party["liable"] == "unknown", "Die Mithaftung ist nicht geklärt."),
        (party["relation"] == "unknown", "Die Beziehung zum Kunden ist nicht bekannt."),
        (party["street"] is None, "Die Anschrift fehlt."),
        (facts.customer_part, "Der Kunde trägt einen Teil selbst. Seine Ansprüche gehen vor (§ 86 Abs. 1 VVG)."),
        (facts.contested, "Zum Schaden läuft ein Einspruch oder Verfahren."),
        (facts.expired, "Der Anspruch ist nach vorsichtiger Rechnung verjährt.")) if holds]
    return Finding("person", tuple(doubts)) if doubts else Finding("demand", ("Mithaftung, Beziehung und Anschrift sind geklärt.",))


def read_share(value):
    if type(value) is not int or not 1 <= value <= 100:
        raise ValueError("Der Anteil ist eine ganze Zahl von 1 bis 100 Prozent.")
    return value


LETTER_VERSION = "rueckgriff-schreiben-demo-v1"


def letter(number, claim, party, customer_name, paid, share, amount, currency, due_on, reason):
    """Text der Forderung mit den Angaben nach Art. 14 DSGVO. Er nennt nur, was der Dritte zur Prüfung braucht. Vor einem echten Betrieb rechtlich zu prüfen."""
    return "\n".join((
        party["name"], party["street"], f"{party['postal_code']} {party['city']}", "", f"Rückgriff {number}", "", "Guten Tag,", "",
        f"wir haben zu einem Schaden vom {claim['occurred_on']} Leistungen für {customer_name} erbracht. Nach unserer Kenntnis haften Sie für diesen Schaden mit.",
        "Soweit wir gezahlt haben, sind die Ansprüche unseres Kunden auf uns übergegangen (§ 86 VVG).", "",
        f"Gezahlt: {paid} {currency}", f"Ihr Anteil: {share} %", f"Wir fordern: {amount} {currency}, zahlbar bis {due_on}", "", "Begründung:", reason, "",
        "Sind Sie anderer Ansicht, teilen Sie uns das bitte mit. Leben Sie mit unserem Kunden in einem Haushalt, sagen Sie uns das bitte ebenfalls. Dann fordern wir nichts.",
        "Sind Sie versichert, geben Sie dieses Schreiben bitte an Ihren Versicherer weiter.", "",
        "Hinweise zum Datenschutz (Art. 14 DSGVO)",
        "Verantwortlich ist der Absender dieses Schreibens. Dort erreichen Sie auch den Datenschutzbeauftragten.",
        "Wir verarbeiten Ihren Namen, Ihre Anschrift und Angaben zu Ihrer Beteiligung am Schaden. Sie stammen aus der Schadenmeldung und unserer Prüfung.",
        "Zweck ist, übergegangene Ansprüche geltend zu machen. Grundlage ist unser berechtigtes Interesse daran (Art. 6 Abs. 1 Buchst. f DSGVO).",
        "Empfänger können Gerichte, Rechtsanwälte und beteiligte Versicherer sein. Wir löschen die Angaben mit der Schadenakte, nach dem Ende der gesetzlichen Aufbewahrungsfristen.",
        "Sie haben das Recht auf Auskunft, Berichtigung, Löschung, Einschränkung und Widerspruch. Beschweren können Sie sich bei einer Datenschutzaufsicht.",
        "", f"Fassung dieses Schreibens: {LETTER_VERSION}"))
