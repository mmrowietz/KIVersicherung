"""Regeln für Angebote. Der Stand folgt aus Annahme und Gültigkeit und wird nicht gespeichert."""
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class OfferRules:
    version: str
    valid_days: int

    def __post_init__(self):
        if not self.version or self.valid_days < 1:
            raise ValueError("Regelversion und positive Gültigkeit werden benötigt.")

    def valid_until(self, today, start):
        """Letzter Tag der Annahme. Danach begänne der Schutz rückwirkend oder das Angebot ist zu alt."""
        if start < today:
            raise ValueError("Der Versicherungsbeginn muss für ein Angebot ab heute liegen.")
        return min(str(date.fromisoformat(today) + timedelta(days=self.valid_days)), start)


RULES = OfferRules("offer-demo-v1", valid_days=30)
STATES = {"open": "Offen", "accepted": "Angenommen", "expired": "Abgelaufen"}


def state(offer, today):
    return "accepted" if offer["application_id"] else "expired" if offer["valid_until"] < today else "open"
