"""Zugangsregel: Darf diese Anwendung mit ihren Daten über diesen Weg ein Modell fragen?

Danach zählen der Schalter des Weges und das Monatsbudget. Interne Angaben brauchen für externe Wege zusätzlich eine gültige Freigabe durch die Rolle legal, und jede Anwendung
arbeitet nur mit dem Modell, das ihr zugeordnet ist. Grundlage sind die Entscheidungen E36, E53, E60 bis E62 und E64 in ``docs/externe-modelle-plan.md``. Was die Regel nicht kennt, ist verboten.
"""
from datetime import date

from .register import PLACES, SWITCHES

RULESET = "modellzugang-v3"  # Jede Änderung der Regel braucht eine neue Version.
MONTHLY_LIMIT, HIGHEST_LIMIT = 25.0, 1000.0  # US-Dollar für alle externen Anbieter zusammen (E61), je Kalendermonat in UTC
_ALLOWED = {"public": ("own", "rented", "external"), "internal": ("own", "rented", "external"), "customer": ("own",), "health": ()}
_REASONS = {
    "customer": "Kundendaten verlassen den eigenen Rechner nicht, solange die Datenschutzprüfung fehlt.",
    "health": "Gesundheitsdaten gehen an kein Modell.",
}
RELEASABLE = {("internal", "external")}  # Datenklasse und Standort, die erst eine Freigabe öffnet (E62)
LONGEST_RELEASE = 183  # Tage. Danach ist der Weg neu zu prüfen.
PATH_STATES = {"none": "Nicht freigegeben", "released": "Freigegeben", "expired": "Abgelaufen", "revoked": "Widerrufen"}


def refusal(application, path):
    """Grund, aus dem die Anfrage unterbleibt. Leer, wenn sie erlaubt ist."""
    if application.data_class not in _ALLOWED or path is None or path.place not in PLACES:
        return "Datenklasse oder Weg sind unbekannt."
    if path.place not in _ALLOWED[application.data_class]:
        return _REASONS.get(application.data_class, "Dieser Weg ist nicht erlaubt.")
    if path.place == "external" and not application.measuring:
        return "Externe Modelle arbeiten erst nach eigener Messung und Freigabe. Bis dahin dienen sie nur als Maßstab."
    return ""


def needs_release(data_class, path):
    return (data_class, path.place) in RELEASABLE


def path_state(review, region, today):
    """Zustand eines Weges nach seiner neuesten Prüfung. Eine geänderte Region beendet die Freigabe wie der Ablauf der Frist."""
    if not review:
        return "none"
    if review["outcome"] == "revoked":
        return "revoked"
    return "released" if review["region"] == region and today <= review["valid_until"] else "expired"


def unreleased(state):
    """Grund, wenn der Weg nicht für die Datenklasse freigegeben ist, sonst leer."""
    return "" if state == "released" else f"Rechtsprüfung offen: Der Weg ist für interne Angaben nicht freigegeben ({PATH_STATES[state].lower()})."


def unassigned(assigned, wanted):
    """Grund, wenn der Anwendung kein oder ein anderes Modell zugeordnet ist, sonst leer. Beides sind Paare aus Weg und Modell."""
    if not assigned:
        return "Der Anwendung ist unter KI-Modelle im Technischen Arbeitsplatz kein Modell zugeordnet."
    return "" if assigned == wanted else f"Der Anwendung ist ein anderes Modell zugeordnet: {assigned[1]}."


def check_validity(value, today):
    """Prüft das Ende einer Freigabe."""
    try:
        days = (date.fromisoformat(value) - date.fromisoformat(today)).days
    except (TypeError, ValueError):
        raise ValueError("Bitte ein gültiges Datum für das Ende der Freigabe angeben.") from None
    if not 0 < days <= LONGEST_RELEASE:
        raise ValueError(f"Eine Freigabe gilt höchstens {LONGEST_RELEASE} Tage und endet frühestens morgen.")
    return date.fromisoformat(value).isoformat()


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
