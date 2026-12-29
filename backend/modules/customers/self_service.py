"""Versionierte Regeln für das, was Kunden zu ihren Daten selbst erledigen. Was eine Regel nicht zusagen kann, entscheidet eine Person."""
from dataclasses import asdict, dataclass

from .service import FIELDS


class _Rules:
    def __post_init__(self):
        values = asdict(self)
        if not values.pop("version") or min(values.values(), default=1) < 1:
            raise ValueError("Regelversion und positive Werte werden benötigt.")


@dataclass(frozen=True)
class RequestRules(_Rules):
    version: str


@dataclass(frozen=True)
class BirthDateRules(_Rules):
    version: str
    equal_parts: int  # So viele von Tag, Monat und Jahr müssen gleich bleiben. Demo-Wert, nicht hergeleitet.
    corrections: int  # So oft berichtigt die Regel je Kunde

    def same_person(self, known, new):
        """Ein Tippfehler ändert wenig. Vertauschte Tage und Monate zählen als solcher."""
        first, second = known.split("-"), new.split("-")
        return sum(a == b for a, b in zip(first, second)) >= self.equal_parts or [first[0], first[2], first[1]] == second


@dataclass(frozen=True)
class DuplicateRules(_Rules):
    version: str


REQUESTS = RequestRules("eigene-daten-demo-v1")
BIRTH_DATES = BirthDateRules("geburtsdatum-demo-v1", equal_parts=2, corrections=1)
DUPLICATES = DuplicateRules("dubletten-demo-v1")

# Gründe nach Art. 18 Abs. 1 DSGVO in der Sprache des Kunden
RESTRICTION_GROUNDS = {
    "accuracy": "Meine Daten sind falsch und Sie prüfen das noch",
    "unlawful": "Sie dürfen meine Daten nicht verarbeiten, sollen sie aber auch nicht löschen",
    "claims": "Ich brauche die Daten für eigene Ansprüche",
    "objection": "Ich habe der Verarbeitung widersprochen",
}


def same_identity(first, second):
    """Gleicher Name und gleiche Anschrift. Das Geburtsdatum vergleicht der Aufrufer."""
    return all(first[field].casefold() == second[field].casefold() for field in FIELDS if field != "email")
