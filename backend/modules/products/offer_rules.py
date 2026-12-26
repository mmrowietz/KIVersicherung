"""Gültigkeit von Angeboten einer Produktversion."""
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class OfferRules:
    version: str
    valid_days: int

    def __post_init__(self):
        if not self.version or type(self.valid_days) is not int or self.valid_days < 1:
            raise ValueError("Regelversion und positive Gültigkeit werden benötigt.")

    def valid_until(self, today, start):
        """Letzter Tag der Annahme. Danach begänne der Schutz rückwirkend oder das Angebot ist zu alt."""
        if start < today:
            raise ValueError("Der Versicherungsbeginn muss für ein Angebot ab heute liegen.")
        return min(str(date.fromisoformat(today) + timedelta(days=self.valid_days)), start)

    def describe(self):
        return {"version": self.version, "valid_days": self.valid_days}
