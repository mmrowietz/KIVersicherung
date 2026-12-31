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
)}
