"""Regel zu falschen Angaben im Antrag (§§ 19 bis 22 VVG) und zur Gefahrerhöhung (§§ 23 bis 27 VVG).

Sie rechnet Fristen, prüft Voraussetzungen und nennt die zulässigen Folgen je Verschulden. Das Verschulden bewertet eine Person.
Das Modul kennt weder Datenbank noch Uhr.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from ..policies.periods import month_after_receipt, months_later
from ..products.business_events import DELIVERY_DAYS

VERSION = "anzeigepflicht-demo-v1"
STATEMENT, INCREASE = "false_statement", "risk_increase"
KINDS = {STATEMENT: "Falsche Angabe im Antrag", INCREASE: "Gefahrerhöhung nach Vertragsschluss"}
CAUSES = {"own": "Der Kunde hat sie selbst vorgenommen oder gestattet (§ 23 Abs. 1 VVG)",
          "external": "Ohne seinen Willen eingetreten oder erst später von ihm erkannt (§ 23 Abs. 2 und 3 VVG)"}
FIELDS = {"birth_date": "Geburtsdatum", "family": "Familienstand", "children": "Kinderzahl"}  # Danach fragt der Antrag in Textform
INCREASE_FIELDS = ("family", "children")
FAULTS = {"none": "Nicht zu vertreten", "slight": "Einfache Fahrlässigkeit", "gross": "Grobe Fahrlässigkeit", "intent": "Vorsatz",
          "fraud": "Arglistige Täuschung"}
WAIVE, ADJUST, NOTICE, NOW, RESCIND, CONTEST = "waive", "adjust", "terminate_notice", "terminate_now", "rescind", "contest"
MEASURES = {WAIVE: "Keine Folgen", ADJUST: "Vertrag anpassen", NOTICE: "Mit einer Frist von einem Monat kündigen",
            NOW: "Ohne Frist kündigen", RESCIND: "Vom Vertrag zurücktreten", CONTEST: "Wegen arglistiger Täuschung anfechten"}
POSITIONS = {"confirmed": "Die Feststellung stimmt", "disputed": "Die Feststellung stimmt nicht"}
OUTCOMES = {"no_right": "Kein Recht des Versicherers", "expired": "Frist abgelaufen", "waived": "Keine Folgen", "adjusted": "Vertrag angepasst",
            "terminated": "Gekündigt", "rescinded": "Zurückgetreten", "contested": "Angefochten"}
RESULT_OF = {WAIVE: "waived", ADJUST: "adjusted", NOTICE: "terminated", NOW: "terminated", RESCIND: "rescinded", CONTEST: "contested"}
ANSWER_DAYS, LEAST_ANSWER_DAYS = 14, 7  # Zeit des Kunden für seine Antwort, ab dem angenommenen Zugang
DECISION_DAYS = 3  # So viele Tage bleiben einer Person nach dem Ende der Anhörung
NOTICE_THRESHOLD = Decimal(10)  # Ab mehr als 10 Prozent darf der Kunde kündigen (§ 19 Abs. 6, § 25 Abs. 2 VVG)
YEARS, YEARS_INTENT = 5, 10  # § 21 Abs. 3 VVG, § 124 Abs. 3 BGB
MAX_TEXT = 1000
NOTICE_RULESETS = ("pre-contract-demo-v2",)  # Fassungen der Unterlagen vor dem Antrag mit gesondertem Hinweis nach § 19 Abs. 5 VVG


@dataclass(frozen=True)
class Finding:
    """Was die Regel vor jeder Bewertung feststellt."""
    concluded_on: str          # Tag des Vertragsschlusses
    notified: bool             # Gesonderter Hinweis nach § 19 Abs. 5 VVG liegt vor
    insurable: bool            # Die Annahmeregeln dieser Zeit hätten den Vertrag mit den richtigen Angaben zugelassen
    acceptance_reason: str
    premium_before: str
    premium_after: str | None  # ``None``: Der Tarif bietet dafür keinen Beitrag
    currency: str

    @property
    def increase(self):
        """Erhöhung in Prozent. Ohne Beitrag im Tarif ``None``."""
        return None if self.premium_after is None else (Decimal(self.premium_after) / Decimal(self.premium_before) - 1) * 100

    @property
    def material(self):
        return not self.insurable or self.increase is None or self.increase > 0


@dataclass(frozen=True)
class Option:
    measure: str
    basis: str
    act_until: str | None = None  # Letzter Tag für die Absendung, ``None`` ohne Frist
    written: bool = False         # Schriftform: eigenhändige Unterschrift (§ 21 Abs. 1 VVG, § 126 BGB)
    retroactive: bool = False     # Anpassung ab Beginn oder ab der Erhöhung statt ab der laufenden Versicherungsperiode


def _day(value):
    return date.fromisoformat(value)


def faults(kind):
    """Arglist gibt es nur bei Angaben im Antrag."""
    return {code: label for code, label in FAULTS.items() if kind == STATEMENT or code != "fraud"}


def due_on(known_on):
    """Letzter Tag der Monatsfrist (§ 21 Abs. 1, § 24 Abs. 3 VVG). Ein Wochenende verlängert sie hier bewusst nicht."""
    return str(months_later(_day(known_on), 1))


def contest_until(known_on, concluded_on):
    """Ein Jahr ab Entdeckung, höchstens zehn Jahre nach der Erklärung (§ 124 BGB)."""
    return str(min(months_later(_day(known_on), 12), months_later(_day(concluded_on), 12 * YEARS_INTENT)))


def sent_until(last_day):
    """Letzter Tag für die Absendung, damit das Schreiben rechtzeitig zugeht."""
    return str(_day(last_day) - timedelta(days=DELIVERY_DAYS))


def limits(kind, known_on, finding, fault=None):
    """Letzter Tag für den Zugang: Monatsfrist, begrenzt durch fünf oder zehn Jahre seit Vertragsschluss (§ 21 Abs. 3 VVG)."""
    end = due_on(known_on)
    if kind == STATEMENT:
        end = min(end, str(months_later(_day(finding.concluded_on), 12 * (YEARS_INTENT if fault in (None, "intent", "fraud") else YEARS))))
    return end


def _statement_options(known_on, finding, fault):
    month = lambda: sent_until(limits(STATEMENT, known_on, finding, fault))
    if fault == "fraud":
        yield Option(CONTEST, "§ 22 VVG, §§ 123, 124 BGB", sent_until(contest_until(known_on, finding.concluded_on)))
    if not finding.notified or not finding.material or known_on <= finding.concluded_on:
        return
    if fault in ("intent", "fraud"):
        yield Option(RESCIND, "§ 19 Abs. 2 VVG", month(), written=True)
    elif finding.insurable:
        yield Option(ADJUST, "§ 19 Abs. 4 VVG", month(), written=True, retroactive=fault != "none")
    elif fault == "gross":
        yield Option(RESCIND, "§ 19 Abs. 2 VVG", month(), written=True)
    else:
        yield Option(NOTICE, "§ 19 Abs. 3 VVG", month(), written=True)


def _increase_options(cause, known_on, finding, fault):
    if not finding.material or cause == "own" and fault == "none":
        return
    end = sent_until(limits(INCREASE, known_on, finding, fault))
    if finding.insurable:
        yield Option(ADJUST, "§ 25 Abs. 1 VVG", end, retroactive=True)
    if cause == "own" and fault in ("gross", "intent", "fraud"):
        yield Option(NOW, "§ 24 Abs. 1 VVG", end)
    else:
        yield Option(NOTICE, "§ 24 Abs. 1 VVG" if cause == "own" else "§ 24 Abs. 2 VVG", end)


def options(kind, cause, known_on, finding, fault, today):
    """Zulässige Folgen, die mildeste zuerst. Abgelaufene Rechte fehlen, auf Folgen verzichten geht immer."""
    found = _statement_options(known_on, finding, fault) if kind == STATEMENT else _increase_options(cause, known_on, finding, fault)
    return (Option(WAIVE, ""), *sorted((item for item in found if today <= item.act_until), key=lambda item: tuple(MEASURES).index(item.measure)))


def deadlines(kind, known_on, finding, deception):
    """Letzte Tage für die Absendung, je Recht einer, die früheste zuerst. Leer: Es gibt von Anfang an kein Recht."""
    days = []
    if finding.material and (kind == INCREASE or finding.notified and known_on > finding.concluded_on):
        days.append(sent_until(limits(kind, known_on, finding)))
    if kind == STATEMENT and deception and known_on > finding.concluded_on:
        days.append(sent_until(contest_until(known_on, finding.concluded_on)))
    return sorted(days)


def obstacle(kind, known_on, finding, deception):
    """Warum der Fall ohne Anhörung endet, sonst ``None``."""
    if kind == STATEMENT and deception and known_on > finding.concluded_on:
        return None
    if not finding.material:
        return "Die richtige Angabe führt nicht zu einem höheren Beitrag und nicht zu einer Ablehnung. " + (
            "Die Erhöhung ist unerheblich (§ 27 VVG)." if kind == INCREASE else "Sie war für den Vertrag nicht erheblich (§ 19 Abs. 1 VVG).")
    if kind == STATEMENT and known_on <= finding.concluded_on:
        return "Der Umstand war schon beim Vertragsschluss bekannt (§ 19 Abs. 5 VVG)."
    if kind == STATEMENT and not finding.notified:
        return "Der Kunde wurde vor dem Antrag nicht gesondert auf die Folgen falscher Angaben hingewiesen (§ 19 Abs. 5 VVG)."
    return None


def answer_until(days, today):
    """Ende der Anhörung, so dass danach noch Zeit zum Entscheiden bleibt. ``None``: Dafür reicht die Zeit bei keinem Recht."""
    received = _day(today) + timedelta(days=DELIVERY_DAYS)
    for last in days:
        end = min(received + timedelta(days=ANSWER_DAYS), _day(last) - timedelta(days=DECISION_DAYS))
        if end >= received + timedelta(days=LEAST_ANSWER_DAYS):
            return str(end)
    return None


def contract_day(measure, today):
    """Erster Tag ohne Vertrag: mit dem angenommenen Zugang, bei einer Frist einen Monat danach. Der Beitrag steht dem Versicherer bis dahin zu (§ 39 Abs. 1 VVG)."""
    received = _day(today) + timedelta(days=DELIVERY_DAYS)
    return str(months_later(received, 1) if measure == NOTICE else received)


def may_terminate(before, after):
    """Darf der Kunde nach der Anpassung ohne Frist kündigen (§ 19 Abs. 6, § 25 Abs. 2 VVG)?"""
    return (Decimal(after) / Decimal(before) - 1) * 100 > NOTICE_THRESHOLD


def terminable_until(today):
    """Letzter Tag dieser Kündigung: ein Monat nach dem angenommenen Zugang der Mitteilung."""
    return str(month_after_receipt(_day(today) + timedelta(days=DELIVERY_DAYS)))
