"""Eingaben zu Schäden und ihre Prüfung."""
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

CHANNELS = ("customer", "internal")
MAX_DESCRIPTION = 4000
MAX_SHORT = 200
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
    """Der Kalendertag vor Ort kann dem UTC-Tag der Erfassung voraus sein."""
    try:
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except ValueError:
        raise ValueError("Der Schadentag wird im Format JJJJ-MM-TT benötigt.") from None
    if value > max(recorded[:10], date.today().isoformat()):
        raise ValueError("Der Schadentag darf nicht in der Zukunft liegen.")
    return value


def _estimate(value):
    if value in (None, ""):
        return None
    if not isinstance(value, str) or not _AMOUNT.fullmatch(value):
        raise ValueError("Die geschätzte Höhe ist ein Betrag mit höchstens zwei Nachkommastellen.")
    return str(Decimal(value).quantize(Decimal("0.01")))


@dataclass(frozen=True)
class Report:
    """Angaben einer Schadenmeldung, wie sie gemacht wurden."""
    occurred_on: str
    damage_kind: str
    description: str
    location: str | None = None
    claimant: str | None = None
    estimated_amount: str | None = None

    @classmethod
    def read(cls, recorded, occurred_on, damage_kind, description, location=None, claimant=None, estimated_amount=None):
        return cls(loss_day(occurred_on, recorded), text(damage_kind, "Die Schadenart", MAX_SHORT, required=True),
                   text(description, "Eine Beschreibung", MAX_DESCRIPTION, required=True),
                   text(location, "Der Ort", MAX_SHORT), text(claimant, "Die Angabe zu Geschädigten", MAX_SHORT),
                   _estimate(estimated_amount))
