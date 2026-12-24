"""Versicherungsteuer einer Sparte: Sätze mit Gültigkeitsbeginn und Aufteilung von Bruttobeträgen."""
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


@dataclass(frozen=True)
class TaxRate:
    valid_from: date
    percent: Decimal

    def __post_init__(self):
        if type(self.valid_from) is not date or not isinstance(self.percent, Decimal) or not self.percent.is_finite() \
                or not 0 <= self.percent < 100:
            raise ValueError("Ein Steuersatz benötigt einen Gültigkeitsbeginn und einen Prozentsatz von 0 bis unter 100.")


@dataclass(frozen=True)
class LineTax:
    line_id: str
    version: str
    rates: tuple[TaxRate, ...]  # Aufsteigend, jeder Satz gilt bis zum nächsten

    def __post_init__(self):
        starts = [rate.valid_from for rate in self.rates]
        if not self.line_id or not self.version or not starts or starts != sorted(set(starts)):
            raise ValueError("Sparte, Version und zeitlich aufsteigende Steuersätze werden benötigt.")

    def percent_at(self, day):
        for rate in reversed(self.rates):
            if rate.valid_from <= day:
                return rate.percent
        raise ValueError("Für diesen Tag ist kein Versicherungsteuersatz hinterlegt.")


def included(gross, percent):
    """Im Bruttobetrag enthaltene Steuer."""
    return (Decimal(gross) * percent / (100 + percent)).quantize(CENT, rounding=ROUND_HALF_UP)
