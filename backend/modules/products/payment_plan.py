"""Zahlweisen einer Produktversion mit ihrem Zuschlag in Prozent."""
from dataclasses import dataclass
from decimal import Decimal

FREQUENCIES = {"yearly": 1, "quarterly": 4, "monthly": 12}  # Raten je Versicherungsjahr


@dataclass(frozen=True)
class PaymentPlanRules:
    version: str
    surcharges: tuple[tuple[str, Decimal], ...]

    def __post_init__(self):
        names = [name for name, _ in self.surcharges]
        if not self.version or "yearly" not in names or len(set(names)) != len(names) or set(names) - set(FREQUENCIES):
            raise ValueError("Zahlweisen müssen bekannt und eindeutig sein und die jährliche Zahlung enthalten.")
        if any(not isinstance(value, Decimal) or not value.is_finite() or value < 0 for _, value in self.surcharges):
            raise ValueError("Der Zuschlag muss ein nichtnegativer Prozentsatz sein.")

    def surcharge(self, frequency):
        for name, value in self.surcharges:
            if name == frequency:
                return value
        raise ValueError("Diese Zahlweise bietet das Produkt nicht an.")

    def describe(self):
        return {"version": self.version,
                "options": [{"frequency": name, "installments": FREQUENCIES[name], "surcharge_percent": str(value)}
                            for name, value in self.surcharges]}
