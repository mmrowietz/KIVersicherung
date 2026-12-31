"""Gemeinsame Sprache des Modellzugangs. Das Modul kennt weder Netz noch Datenbank.

Eine Anfrage hat ``messages`` (zuerst die Anweisung mit der Rolle ``system``) und ``schema`` für die Antwort. Das Schema enthält nie
Kundendaten, denn Anbieter speichern es getrennt von der Anfrage. Ein Modell nennt ``label``, ``path`` (Kennung in ``register.PATHS``)
und ``prices``. Ein Adapter bietet ``check(model)`` und ``ask(model, request)``.
"""
import json
from dataclasses import dataclass


class ModelUnavailable(Exception):
    """Das Modell antwortet nicht oder lehnt ab. Ein späterer Versuch kann gelingen. ``cost``: Betrag, der trotzdem angefallen sein kann."""

    def __init__(self, text="", cost=0.0):
        super().__init__(text)
        self.cost = cost


class NotSent(ModelUnavailable):
    """Der Adapter hat die Anfrage nicht abgeschickt, etwa wegen der Kostengrenze."""


class NotAllowed(ModelUnavailable):
    """Die Zugangsregel verbietet diese Anfrage. Es wurde nichts gesendet."""


class Unusable(ValueError):
    """Das Modell hat geantwortet, aber nicht verwertbar. Der Aufwand zählt trotzdem."""

    def __init__(self, text, usage=(0, 0, 0)):
        super().__init__(text)
        self.usage = usage


class ModelSettings(ValueError):
    """Die Einstellungen sind unvollständig oder unsicher."""


@dataclass(frozen=True)
class Answer:
    content: object  # Gelesenes JSON
    usage: tuple[int, int, int]  # Tokens der Anfrage und der Antwort, Dauer in Millisekunden
    served: str = ""  # Modell, das der Server als Absender nennt


def read(text, usage, served=""):
    try:
        return Answer(json.loads(text), usage, served[:200] if isinstance(served, str) else "")
    except (TypeError, ValueError):
        raise Unusable("Die Antwort des Modells ist kein gültiges JSON.", usage) from None


def cost(prices, prompt_tokens, completion_tokens):
    """Kosten in US-Dollar. ``prices`` nennt den Preis je Million Tokens für Anfrage und Antwort."""
    return round((prompt_tokens * prices[0] + completion_tokens * prices[1]) / 1_000_000, 4)
