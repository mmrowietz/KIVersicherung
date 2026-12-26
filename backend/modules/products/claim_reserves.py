"""Schadenreserven: Betrag je Schadenart, definiert von der Sparte und je Produktversion anpassbar."""
from dataclasses import dataclass
from decimal import Decimal

from .claim_rules import LATER_KINDS

# Verfahren, mit denen eine Reserve vor der Entscheidung geschätzt wird. Umgesetzt in modules/claims/reserves.py.
METHODS = ("flat",)


def _by_kind(amounts):
    result = dict(amounts)
    if len(result) != len(amounts) or any(
            not kind or not isinstance(amount, Decimal) or not amount.is_finite() or amount < 0
            or amount != amount.quantize(Decimal("0.01")) for kind, amount in amounts):
        raise ValueError("Je Schadenart wird genau ein nicht negativer Reservebetrag mit höchstens zwei Nachkommastellen benötigt.")
    return result


@dataclass(frozen=True)
class LineReserves:
    line_id: str
    version: str
    amounts: tuple[tuple[str, Decimal], ...]

    def __post_init__(self):
        if not self.line_id or not self.version or not _by_kind(self.amounts):
            raise ValueError("Sparte, Version und Reservebeträge werden benötigt.")


@dataclass(frozen=True)
class ReserveRules:
    version: str
    line: LineReserves
    overrides: tuple[tuple[str, Decimal], ...] = ()  # Abweichende Beträge dieser Produktversion
    method: str = "flat"

    def __post_init__(self):
        if not self.version or self.method not in METHODS:
            raise ValueError("Regelversion und bekanntes Reserveverfahren werden benötigt.")
        if not set(_by_kind(self.overrides)) <= set(dict(self.line.amounts)):
            raise ValueError("Abweichende Reserven sind nur für Schadenarten der Sparte möglich.")

    def amounts(self):
        """Wirksame Beträge je Schadenart nach Anwendung der Produktabweichungen."""
        return {**dict(self.line.amounts), **dict(self.overrides)}

    def amount(self, kind):
        """Betrag einer Schadenart. Ältere Versionen verwenden den der allgemeinen Art."""
        amounts = self.amounts()
        return amounts[kind if kind in amounts else LATER_KINDS[kind][1]]
