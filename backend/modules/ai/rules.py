"""Zugangsregel: Darf diese Anwendung mit ihren Daten über diesen Weg ein Modell fragen?

Danach zählen der Schalter des Weges und das Monatsbudget. Grundlage sind die Entscheidungen E36, E53, E60 bis E62 und E64 in ``docs/externe-modelle-plan.md``. Was die Regel nicht kennt, ist verboten.
"""
from .register import PLACES, SWITCHES

RULESET = "modellzugang-v2"  # Jede Änderung der Regel braucht eine neue Version.
MONTHLY_LIMIT, HIGHEST_LIMIT = 25.0, 1000.0  # US-Dollar für alle externen Anbieter zusammen (E61), je Kalendermonat in UTC
_ALLOWED = {"public": ("own", "rented", "external"), "internal": ("own", "rented"), "customer": ("own",), "health": ()}
_REASONS = {
    "internal": "Interne Angaben dürfen erst hinaus, wenn der Weg dafür freigegeben ist.",
    "customer": "Kundendaten verlassen den eigenen Rechner nicht, solange die Datenschutzprüfung fehlt.",
    "health": "Gesundheitsdaten gehen an kein Modell.",
}


def refusal(application, path):
    """Grund, aus dem die Anfrage unterbleibt. Leer, wenn sie erlaubt ist."""
    if application.data_class not in _ALLOWED or path is None or path.place not in PLACES:
        return "Datenklasse oder Weg sind unbekannt."
    if path.place not in _ALLOWED[application.data_class]:
        return _REASONS.get(application.data_class, "Dieser Weg ist nicht erlaubt.")
    if path.place == "external" and not application.measuring:
        return "Externe Modelle arbeiten erst nach eigener Messung und Freigabe. Bis dahin dienen sie nur als Maßstab."
    return ""


def switched_off(switch, enabled):
    """Grund, wenn der Schalter des Weges aus ist, sonst leer."""
    return "" if enabled else f"„{SWITCHES[switch].name}“ ist im Technischen Arbeitsplatz unter KI-Modelle ausgeschaltet."


def over_budget(limit, spent, worst):
    """Grund, wenn der ungünstigste Fall nicht mehr in den Monat passt, sonst leer."""
    if round(spent + worst, 4) <= limit:
        return ""
    return f"Monatsbudget: {spent:.2f} von {limit:.2f} $ verbraucht oder vorgemerkt, die nächste Anfrage könnte bis zu {worst:.2f} $ kosten."


def check_limit(value):
    """Prüft eine neue Monatsgrenze. 0 sperrt alle externen Anfragen."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= HIGHEST_LIMIT or round(value, 2) != value:
        raise ValueError(f"Bitte einen Betrag von 0 bis {HIGHEST_LIMIT:.0f} US-Dollar mit höchstens zwei Nachkommastellen angeben.")
    return float(value)
