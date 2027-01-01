"""Merkmale, Einstufung und Fristen eines Vorfalls.

Schwellen: Art. 1 bis 9 der Delegierten Verordnung (EU) 2024/1772. Fristen: Art. 5 der Delegierten Verordnung (EU) 2025/301, Art. 33 und 34 DSGVO.
Beide Verordnungen wurden am 1. Januar 2027 auf EUR-Lex gelesen und fehlen noch in der Rechtsdatenbank.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from ..policies.periods import months_later
from ...database.clock import BUSINESS_ZONE

VERSION = "vorfaelle-demo-v1"
LAW, OWN = "law", "own"
FINANCE, PRIVACY = "Finanzaufsicht (BaFin)", "Datenschutzaufsicht"
MALICIOUS, CRITICAL, CUSTOMER_FINANCES = "malicious_access", "critical_service", "customer_finances"

CRITERIA = {  # Merkmal: Text und Fundstelle in der Verordnung (EU) 2024/1772
    MALICIOUS: ("Jemand ist böswillig und unbefugt in Systeme eingedrungen, dabei können Daten verloren gegangen sein.", "Art. 8 Abs. 1 Buchst. a, Art. 9 Abs. 5 Buchst. b"),
    CRITICAL: ("Betroffen sind Dienste, die wichtige Aufgaben stützen oder der Aufsicht unterliegen, etwa Portal, Zahlungen oder Schäden.", "Art. 6"),
    "clients": ("Mehr als 10 Prozent der Nutzer des Dienstes, mehr als 100.000 Kunden oder mehr als 10 Prozent der täglichen Vorgänge sind betroffen.", "Art. 9 Abs. 1"),
    "reputation": ("Der Ruf ist betroffen: Medien berichten, Kunden beschweren sich wiederholt, Kunden gehen verloren oder Pflichten sind nicht erfüllbar.", "Art. 9 Abs. 2"),
    "duration": ("Der Vorfall dauert länger als 24 Stunden, oder ein wichtiger Dienst fällt länger als 2 Stunden aus.", "Art. 9 Abs. 3"),
    "countries": ("Zwei oder mehr Mitgliedstaaten der EU sind betroffen.", "Art. 9 Abs. 4"),
    "data": ("Daten sind nicht verfügbar, verfälscht oder offengelegt, und das schadet dem Betrieb oder den Pflichten gegenüber der Aufsicht.", "Art. 9 Abs. 5 Buchst. a"),
    "costs": ("Kosten und Verluste liegen voraussichtlich über 100.000 Euro.", "Art. 9 Abs. 6"),
    CUSTOMER_FINANCES: ("Finanzielle Interessen von Kunden sind betroffen. Dann sind sie zu unterrichten.", "Art. 19 Abs. 3 DORA"),
}
_THRESHOLDS = ("clients", "reputation", "duration", "countries", "data", "costs")

RISKS = {"no_data": "Keine personenbezogenen Daten betroffen", "none": "Voraussichtlich kein Risiko für Betroffene", "risk": "Risiko für Betroffene",
         "high": "Hohes Risiko für Betroffene"}
WAIVERS = {"protected": ("Daten waren für Unbefugte unlesbar, etwa verschlüsselt", "Art. 34 Abs. 3 Buchst. a DSGVO"),
           "averted": ("Spätere Maßnahmen haben das hohe Risiko beseitigt", "Art. 34 Abs. 3 Buchst. b DSGVO"),
           "public": ("Aufwand unverhältnismäßig, stattdessen öffentliche Bekanntmachung", "Art. 34 Abs. 3 Buchst. c DSGVO")}

ASSESSMENT, INITIAL, INTERMEDIATE, FINAL = "assessment", "initial", "intermediate", "final"
RECLASSIFICATION, DATA_BREACH, LETTERS = "reclassification", "data_breach", "letters"
REPORTS = {INITIAL: ("Erstmeldung", FINANCE), INTERMEDIATE: ("Zwischenmeldung", FINANCE), FINAL: ("Abschlussmeldung", FINANCE),
           RECLASSIFICATION: ("Mitteilung über die Herabstufung", FINANCE), DATA_BREACH: ("Meldung der Datenpanne", PRIVACY)}
_FIRST, _KNOWN, _NEXT, _BREACH, _OWN = timedelta(hours=4), timedelta(hours=24), timedelta(hours=72), timedelta(hours=72), timedelta(hours=24)
SHARES = ((1, 3), (2, 3), (5, 6))  # Erinnerung nach diesem Teil der Frist, bei 72 Stunden also nach 24, 48 und 60
RECURRING_MONTHS = 6

# Auffällige Anmeldungen: eigene Grenze. Je Konto zählt die Anmeldung höchstens fünf Fehlversuche in 15 Minuten.
LOGIN_WINDOW, LOGIN_FAILURES = timedelta(hours=1), 30


@dataclass(frozen=True)
class Duty:
    """Was als Nächstes bis wann zu tun ist."""
    code: str
    label: str
    started_at: str
    due_at: str
    basis: str
    source: str = LAW


def propose(criteria):
    """Vorschlag, ob der Vorfall schwerwiegend ist, und die Gründe (Art. 8 Abs. 1)."""
    criteria, reached = set(criteria), sum(code in criteria for code in _THRESHOLDS)
    if MALICIOUS in criteria:
        return True, "Ein böswilliger, unbefugter Zugriff mit möglichem Datenverlust genügt allein."
    if CRITICAL not in criteria:
        return False, "Es ist kein Dienst betroffen, der wichtige Aufgaben stützt."
    if reached >= 2:
        return True, f"Ein wichtiger Dienst ist betroffen und {reached} Schwellen sind erreicht. Zwei genügen."
    return False, f"Ein wichtiger Dienst ist betroffen, aber nur {reached} von mindestens zwei Schwellen {'ist' if reached == 1 else 'sind'} erreicht."


def _moment(stamp):
    return datetime.fromisoformat(stamp)


def _stamp(moment):
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


def month_after(stamp):
    """Gleiche Uhrzeit einen Monat später, in deutscher Zeit."""
    local = _moment(stamp).astimezone(BUSINESS_ZONE)
    return _stamp(datetime.combine(months_later(date(local.year, local.month, local.day), 1), local.time(), BUSINESS_ZONE))


def _after(stamp, span):
    return _stamp(_moment(stamp) + span)


def classified_at(assessments):
    """Beginn der laufenden Einstufung als schwerwiegend oder ``None``. Eine spätere Fassung mit gleichem Ergebnis verschiebt ihn nicht."""
    since = None
    for item in assessments:
        since = (since or item["recorded_at"]) if item["major"] else None
    return since


def initial_due(known_at, classified):
    """4 Stunden nach der Einstufung, spätestens 24 Stunden nach Kenntnis. Wird erst danach eingestuft, zählen nur die 4 Stunden (Art. 5 Abs. 1 und 2)."""
    latest, after = _moment(known_at) + _KNOWN, _moment(classified) + _FIRST
    return _stamp(after if _moment(classified) > latest else min(latest, after))


def letters_needed(assessment):
    return assessment["risk"] == "high" or bool(assessment["major"]) and CUSTOMER_FINANCES in assessment["criteria"]


def waiver_allowed(assessment):
    """Die Ausnahmen gelten nur für die DSGVO, nicht für die Unterrichtung nach DORA."""
    return assessment["risk"] == "high" and not (assessment["major"] and CUSTOMER_FINANCES in assessment["criteria"])


def _finance(known_at, assessments, sent):
    latest, last = assessments[-1], lambda code: next((item for item in reversed(sent) if item["report"] == code), None)
    if last(FINAL):
        return
    if not latest["major"]:
        if last(INITIAL) and (last(RECLASSIFICATION) is None or last(RECLASSIFICATION)["recorded_at"] < last(INITIAL)["recorded_at"]):
            yield Duty(RECLASSIFICATION, "Herabstufung mitteilen", latest["recorded_at"], _after(latest["recorded_at"], _OWN), "Eigene Vorgabe: 24 Stunden nach der Herabstufung", OWN)
        return
    classified = classified_at(assessments)
    if not last(INITIAL) or last(RECLASSIFICATION) and last(RECLASSIFICATION)["recorded_at"] > last(INITIAL)["recorded_at"]:
        due = initial_due(known_at, classified)
        yield Duty(INITIAL, "Erstmeldung abgeben", known_at, due, "Art. 5 VO (EU) 2025/301: 4 Stunden nach der Einstufung, spätestens 24 Stunden nach Kenntnis")
    elif not last(INTERMEDIATE) or last(INTERMEDIATE)["recorded_at"] < last(INITIAL)["recorded_at"]:
        start = last(INITIAL)["submitted_at"]
        yield Duty(INTERMEDIATE, "Zwischenmeldung abgeben", start, _after(start, _NEXT), "Art. 5 VO (EU) 2025/301: 72 Stunden nach der Erstmeldung")
    else:
        start = last(INTERMEDIATE)["submitted_at"]
        yield Duty(FINAL, "Abschlussmeldung abgeben", start, month_after(start), "Art. 5 VO (EU) 2025/301: ein Monat nach der letzten Zwischenmeldung")


def duties(known_at, assessments, sent, letters_done):
    """Alle offenen Pflichten, die früheste zuerst. ``assessments`` und ``sent`` sind nach Erfassung geordnet."""
    if not assessments:
        return [Duty(ASSESSMENT, "Vorfall einstufen", known_at, _after(known_at, _KNOWN), "Art. 5 VO (EU) 2025/301: Die Erstmeldung ist spätestens 24 Stunden nach Kenntnis fällig")]
    latest, found = assessments[-1], []
    found += _finance(known_at, assessments, sent)
    if latest["risk"] in ("risk", "high") and not any(item["report"] == DATA_BREACH for item in sent):
        found.append(Duty(DATA_BREACH, "Datenpanne melden", known_at, _after(known_at, _BREACH), "Art. 33 DSGVO: 72 Stunden nach Kenntnis"))
    if letters_needed(latest) and not letters_done:
        found.append(Duty(LETTERS, "Betroffene Kunden unterrichten", latest["recorded_at"], _after(latest["recorded_at"], _OWN),
                          "Art. 34 DSGVO, Art. 19 Abs. 3 DORA: unverzüglich. Eigene Vorgabe: 24 Stunden nach der Einstufung", OWN))
    return sorted(found, key=lambda duty: duty.due_at)


def possible(known_at, assessments, sent):
    """Meldungen, die sich jetzt eintragen lassen: die fälligen und Ergänzungen zu schon abgegebenen."""
    codes = {item["report"] for item in sent}
    due = {duty.code for duty in duties(known_at, assessments, sent, True)} if assessments else set()
    if FINAL in due:
        due.add(INTERMEDIATE)
    if DATA_BREACH in codes:
        due.add(DATA_BREACH)
    return [code for code in REPORTS if code in due]


def reminder_step(duty, now):
    """Nummer der letzten erreichten Erinnerung oder 0."""
    start, span, moment = _moment(duty.started_at), _moment(duty.due_at) - _moment(duty.started_at), _moment(now)
    return sum(moment >= start + span * part / whole for part, whole in SHARES)
