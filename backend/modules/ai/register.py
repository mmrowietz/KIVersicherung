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


@dataclass(frozen=True)
class Path:
    id: str
    name: str
    place: str


APPLICATIONS = {item.id: item for item in (
    Application("legal-model-check", "Rechtsagent: Messung an Prüffällen", "public", measuring=True),
    Application("legal-prediction", "Urteilsvorhersage", "public", measuring=True),
    Application("legal-interpretation", "Rechtsagent: Interpretationen", "public"),
    Application("legal-review", "Rechtsagent: Prüfaufträge", "internal"),
)}
PATHS = {item.id: item for item in (
    Path("own", "Eigener Modellserver", "own"),
    Path("rented", "Gemieteter Modellserver", "rented"),
    Path("anthropic", "Anthropic, direkte Schnittstelle", "external"),
    Path("openai", "OpenAI, direkte Schnittstelle", "external"),
    Path("google", "Google, direkte Schnittstelle", "external"),
    Path("mistral", "Mistral, direkte Schnittstelle", "external"),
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
