"""Was die Adapter externer Anbieter gemeinsam haben."""
import importlib.util
import os
from collections.abc import Callable
from dataclasses import dataclass

EFFORT = "high"  # Gleicher Name bei allen Anbietern, aber nicht zwingend gleicher Aufwand
MAX_OUTPUT = 20_000  # Denken zählt zur Antwort und wird berechnet.


@dataclass(frozen=True)
class Provider:
    name: str
    url: str  # Feste Basisadresse, damit keine Umgebungsvariable des Pakets sie ändert
    package: str
    key: Callable  # Zugangsdaten, leer ohne Zugang
    access: str  # Hinweis, welche Angabe fehlt
    body: Callable
    send: Callable  # Übergibt die Anfrage dem offiziellen Paket: HTTP-Client, Adresse, Zugangsdaten, Anfrage
    usage: Callable  # Berechnete Tokens der Anfrage und der Antwort
    read: Callable  # Antworttext, sonst ``Unusable``

    @property
    def installed(self):
        """Die Pakete sind freiwillig. Gebraucht wird nur das eines eingerichteten Anbieters."""
        try:
            return importlib.util.find_spec(self.package) is not None
        except ModuleNotFoundError:
            return False


def secret(name):
    return os.environ.get(name, "").strip()
