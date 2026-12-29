"""Verlängerung befristeter Verträge einer Produktversion."""
from dataclasses import dataclass

MAX_YEARS = 1  # § 11 Abs. 1 VVG: Eine Verlängerung um mehr als ein Jahr ist insoweit unwirksam.
REVIEW_DAYS = (100, 365)  # Mindestens die Kündigungsfrist von drei Monaten, die Zeit bis zum Zugang und einige Tage zum Entscheiden


@dataclass(frozen=True)
class RenewalRules:
    """``review_days``: So lange vor dem Ende sucht eine Regel nach Gründen gegen die Verlängerung und legt sie einer Person vor."""
    version: str
    years: int = 1
    review_days: int = 130

    def __post_init__(self):
        if not self.version or type(self.years) is not int or not 1 <= self.years <= MAX_YEARS:
            raise ValueError("Regelversion und eine Verlängerung um höchstens ein Jahr werden benötigt (§ 11 Abs. 1 VVG).")
        if type(self.review_days) is not int or not REVIEW_DAYS[0] <= self.review_days <= REVIEW_DAYS[1]:
            raise ValueError(f"Die Prüfung beginnt {REVIEW_DAYS[0]} bis {REVIEW_DAYS[1]} Tage vor dem Vertragsende.")

    def describe(self):
        return {"version": self.version, "years": self.years, "review_days": self.review_days}
