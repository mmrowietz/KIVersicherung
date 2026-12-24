"""Grenzen und Fristen für Beitragsanpassungen im Bestand einer Produktversion."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class PremiumAdjustmentRules:
    version: str
    max_percent: Decimal
    lead_days: int = 60  # So lange vor dem Anpassungstag entsteht die Mitteilung
    notice_days: int = 31  # Danach gilt die Anpassung erst ab dem folgenden Versicherungsjahr
    termination_months: int = 1  # Sonderkündigung ab der Mitteilung

    def __post_init__(self):
        if not self.version or not isinstance(self.max_percent, Decimal) or not 0 < self.max_percent <= 50:
            raise ValueError("Regelversion und ein Höchstsatz bis 50 Prozent werden benötigt.")
        # Das Sonderkündigungsrecht darf nicht über den Anpassungstag hinausreichen.
        if any(type(n) is not int for n in (self.lead_days, self.notice_days, self.termination_months)) \
                or not 1 <= self.termination_months or not 31 * self.termination_months <= self.notice_days <= self.lead_days <= 330:
            raise ValueError("Ungültige Fristen für die Beitragsanpassung.")

    def percent(self, value):
        """Geprüfter Prozentsatz mit zwei Nachkommastellen."""
        try:
            number = Decimal(value) if isinstance(value, str) else None
        except InvalidOperation:
            number = None
        if number is None or not number.is_finite() or number != number.quantize(Decimal("0.01")):
            raise ValueError("Der Prozentsatz benötigt eine Zahl mit höchstens zwei Nachkommastellen.")
        if not number or abs(number) > self.max_percent:
            raise ValueError(f"Der Prozentsatz darf nicht null sein und höchstens {self.max_percent} betragen.")
        return str(number.quantize(Decimal("0.01")))

    def describe(self):
        return {"version": self.version, "max_percent": str(self.max_percent), "lead_days": self.lead_days,
                "notice_days": self.notice_days, "termination_months": self.termination_months}
