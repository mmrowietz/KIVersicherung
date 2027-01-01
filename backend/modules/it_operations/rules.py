"""Fristen für Sicherungen und Notfallplan sowie Arten von Dienstleistern. Alle Fristen sind eigene Festlegungen, siehe docs/betrieb/it-betrieb.md."""
from datetime import date, timedelta

VERSION = "it-betrieb-demo-v1"
KEEP_DAYS = 14         # Gelöschte Kundendaten verschwinden damit spätestens nach 14 Tagen auch aus den Sicherungen
TEST_DAYS = 7
PLAN_YEARS = 1         # Art. 11 Abs. 6 DORA verlangt Tests mindestens jährlich, die Vorlage folgt diesem Takt
PLAN_NOTICE_DAYS = 60  # So lange vor Ablauf steht die neue Vorlage im Arbeitskorb

OUTSOURCING, ICT, NEITHER = "outsourcing", "ict", "none"
KINDS = {
    OUTSOURCING: ("Ausgliederung", "§ 32 VAG"),
    ICT: ("IKT-Dienstleistung", "Art. 28 DORA"),
    NEITHER: ("Weder noch", "Begründung nötig"),
}


def days_before(day, days):
    return str(date.fromisoformat(day) - timedelta(days=days))


def test_due(today, last_test):
    return last_test is None or last_test <= days_before(today, TEST_DAYS)


def plan_due(adopted_on):
    """Tag, bis zu dem der Notfallplan neu beschlossen sein soll."""
    day = date.fromisoformat(adopted_on)
    return str(day.replace(year=day.year + PLAN_YEARS) if (day.month, day.day) != (2, 29) else date(day.year + PLAN_YEARS, 2, 28))


def notice_needed(entry):
    """Wichtige Funktionen sind der Aufsicht anzuzeigen: § 47 Nr. 8 VAG und Art. 28 Abs. 3 DORA."""
    return entry["kind"] != NEITHER and bool(entry["important"]) and not entry["notified_on"]
