"""Zugangsregel: Darf diese Anwendung mit ihren Daten über diesen Weg ein Modell fragen?

Grundlage sind die Entscheidungen E36, E53, E60 und E62 in ``docs/externe-modelle-plan.md``. Was die Regel nicht kennt, ist verboten.
"""
from .register import PLACES

RULESET = "modellzugang-v1"  # Jede Änderung der Regel braucht eine neue Version.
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
