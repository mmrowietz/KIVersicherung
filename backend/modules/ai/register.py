"""Verzeichnis der KI-Anwendungen mit ihrer Datenklasse und der Wege zu Modellen.

Die Datenklasse steht nur hier im Programmcode. Weder Einstellungen noch die Webapp können sie ändern. Eine neue Anwendung braucht
einen Eintrag, sonst bekommt sie keinen Zugang.
"""
from dataclasses import dataclass

DATA_CLASSES = {
    "public": "Veröffentlichte oder erfundene Texte",
    "internal": "Interne Angaben ohne Personenbezug",
    "customer": "Kundendaten",
    "health": "Gesundheitsdaten",
}
PLACES = {"own": "Eigener Rechner", "rented": "Gemieteter Rechner", "external": "Externer Anbieter"}


@dataclass(frozen=True)
class Application:
    id: str
    name: str
    data_class: str
    measuring: bool = False  # Misst Modelle an Testfällen und erzeugt keine Arbeitsergebnisse
    release_role: str = "legal"  # Rolle, die gemessene Modelle für diese Anwendung freigibt


@dataclass(frozen=True)
class Path:
    id: str
    name: str
    place: str
    region: str = ""  # Wo der Anbieter verarbeitet. Eine Freigabe gilt nur für diese Angabe.
    retention: str = ""
    notes: tuple[str, ...] = ()  # Offene Rechtsfragen und Einschränkungen


_TRANSFER = "Für Kundendaten offen: Auftragsverarbeitung, Übermittlung in Drittländer, Ausgliederung und Information der Kunden."
PATHS_CHECKED = "2026-12-31"  # Region, Aufbewahrung und Hinweise, Quellen in docs/plaene/externe-modelle-plan.md

APPLICATIONS = {item.id: item for item in (
    Application("legal-model-check", "Messung an Prüffällen", "public", measuring=True),
    Application("legal-prediction", "Urteilsvorhersage", "public", measuring=True),
    Application("case-generation", "Testfälle erzeugen", "public", measuring=True),
    Application("case-test", "Modelle an erzeugten Testfällen prüfen", "public", measuring=True),
    Application("legal-interpretation", "Rechtsagent: Interpretationen", "public"),
    Application("legal-review", "Rechtsagent: Prüfaufträge", "internal"),
    Application("claim-extraction", "Schadenauswertung: Angaben auslesen", "customer", release_role="management"),  # E13
    Application("claim-coverage", "Schadenauswertung: Deckung einschätzen", "customer", release_role="management"),
    Application("message-triage", "Post: Nachrichten einordnen", "customer", release_role="management"),
    Application("letter-reading", "Post: Schreiben auslesen", "customer", release_role="management"),
)}
PATHS = {item.id: item for item in (
    Path("own", "Eigener Modellserver", "own"),
    Path("rented", "Gemieteter Modellserver", "rented", notes=("Für Kundendaten fehlt die Prüfung von Standort und Vertrag des Rechners.",)),
    Path("anthropic", "Anthropic, direkte Schnittstelle", "external", "Weltweit oder USA, nicht auf die EU begrenzbar", "30 Tage bei Opus 5.6, Ausnahme nur auf Antrag",
         ("Verarbeitung in der EU nur über Google Cloud.", _TRANSFER)),
    Path("openai", "OpenAI, direkte Schnittstelle", "external", "Nicht auf die EU begrenzt", "Bis zu 30 Tage, Ausnahme nur auf Antrag",
         ("Verarbeitung in der EU nur mit eigenem EU-Projekt über den Vertrieb. Das Antwortschema ist davon ausgenommen.", _TRANSFER)),
    Path("google", "Google, direkte Schnittstelle", "external", "Nicht auf die EU begrenzt", "Begrenzte Zeit, ohne Zusage einer Frist",
         ("In der EU sind nur bezahlte Zugänge erlaubt.", _TRANSFER)),
    Path("mistral", "Mistral, direkte Schnittstelle", "external", "Nicht auf die EU begrenzt", "Verzicht auf Antrag",
         ("Die Nutzung zum Training ist im Konto abzuschalten.", "Verarbeitung in der EU nur über eine eigene Adresse, die nicht eingerichtet ist.", _TRANSFER)),
)}


@dataclass(frozen=True)
class Switch:
    id: str
    name: str
    places: tuple[str, ...]
    text: str


# Ohne gespeicherte Einstellung ist jeder Schalter aus (E64).
SWITCHES = {item.id: item for item in (
    Switch("external", "Externe KI-Anbieter", ("external",), "Schnittstellen von Anthropic, OpenAI, Google und Mistral"),
    Switch("own", "Eigener Modellserver", ("own", "rented"), "Selbst betriebenes Modell auf einem eigenen oder gemieteten Rechner"),
)}
SWITCH_OF = {place: item.id for item in SWITCHES.values() for place in item.places}
