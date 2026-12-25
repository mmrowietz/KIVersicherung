"""Eingaben zu Schäden und ihre Prüfung."""
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from ...database.clock import business_day

CHANNELS = ("customer", "internal")
MAX_DESCRIPTION = 4000
MAX_ITEM = 1000
MAX_SHORT = 200
MAX_ITEMS = 20
_AMOUNT = re.compile(r"[0-9]{1,9}(\.[0-9]{1,2})?")


def text(value, label, limit, *, required=False):
    if value is not None and not isinstance(value, str):
        raise ValueError(f"{label} muss ein Text sein.")
    value = (value or "").strip()
    if required and not value:
        raise ValueError(f"{label} wird benötigt.")
    if len(value) > limit:
        raise ValueError(f"{label} darf höchstens {limit} Zeichen enthalten.")
    return value or None


def loss_day(value, recorded):
    """Geprüfter Schadentag, höchstens der Tag der Erfassung."""
    try:
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except ValueError:
        raise ValueError("Der Schadentag wird im Format JJJJ-MM-TT benötigt.") from None
    if value > business_day(recorded):
        raise ValueError("Der Schadentag darf nicht in der Zukunft liegen.")
    return value


def amount(value, label):
    if value in (None, ""):
        return None
    if not isinstance(value, str) or not _AMOUNT.fullmatch(value):
        raise ValueError(f"{label} benötigt eine Zahl mit höchstens zwei Nachkommastellen.")
    return str(Decimal(value).quantize(Decimal("0.01")))


@dataclass(frozen=True)
class Item:
    """Angaben zu einem Teilschaden, wie sie gemacht wurden."""
    damage_kind: str
    description: str
    claimant: str | None = None
    estimated_amount: str | None = None

    @classmethod
    def read(cls, values):
        if not isinstance(values, dict) or not {"damage_kind", "description"} <= set(values) <= set(cls.__dataclass_fields__):
            raise ValueError("Jeder Teilschaden benötigt eine Schadenart und eine Beschreibung.")
        return cls(text(values["damage_kind"], "Die Schadenart", MAX_SHORT, required=True),
                   text(values["description"], "Die Beschreibung eines Teilschadens", MAX_ITEM, required=True),
                   text(values.get("claimant"), "Die Angabe zu Geschädigten", MAX_SHORT), amount(values.get("estimated_amount"), "Die geschätzte Höhe"))


@dataclass(frozen=True)
class Report:
    """Angaben einer Schadenmeldung: das Ereignis und mindestens ein Teilschaden."""
    occurred_on: str
    description: str
    items: tuple[Item, ...]
    location: str | None = None

    @classmethod
    def read(cls, recorded, occurred_on, description, items, location=None):
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_ITEMS:
            raise ValueError(f"Eine Meldung enthält 1 bis {MAX_ITEMS} Teilschäden.")
        items = tuple(Item.read(item) for item in items)
        if len(set(items)) != len(items):
            raise ValueError("Zwei Teilschäden haben dieselben Angaben.")
        return cls(loss_day(occurred_on, recorded), text(description, "Eine Beschreibung", MAX_DESCRIPTION, required=True), items,
                   text(location, "Der Ort", MAX_SHORT))
