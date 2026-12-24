"""Verlängerung befristeter Verträge einer Produktversion."""
from dataclasses import dataclass


@dataclass(frozen=True)
class RenewalRules:
    version: str
    years: int = 1

    def __post_init__(self):
        if not self.version or type(self.years) is not int or not 1 <= self.years <= 5:
            raise ValueError("Regelversion und eine Verlängerung um ein bis fünf Jahre werden benötigt.")

    def describe(self):
        return {"version": self.version, "years": self.years}
