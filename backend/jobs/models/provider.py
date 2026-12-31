"""Was die Adapter externer Anbieter gemeinsam haben."""
import os
from collections.abc import Callable
from dataclasses import dataclass

EFFORT = "high"  # Gleicher Name bei beiden Anbietern, aber nicht zwingend gleicher Aufwand
MAX_OUTPUT = 20_000  # Denken zählt bei beiden Anbietern zur Antwort und wird berechnet.


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    headers: Callable  # Kopfzeilen mit Zugangsdaten, leer ohne Zugang
    access: str  # Hinweis, welche Angabe fehlt
    body: Callable
    read: Callable  # Antworttext, sonst ``Unusable``


def secret(name):
    return os.environ.get(name, "").strip()
