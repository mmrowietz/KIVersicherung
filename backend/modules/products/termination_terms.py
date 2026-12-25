"""Fiktive, produktversionsbezogene Fristen für Bestands- und Antragsprozesse."""
from dataclasses import dataclass
from datetime import date, timedelta

from ...database.clock import business_day


@dataclass(frozen=True)
class TerminationTerms:
    version: str
    application_withdrawal_days: int
    cancellation_notice_days: int
    cancellation_backdating_days: int

    def __post_init__(self):
        days = (self.application_withdrawal_days, self.cancellation_notice_days,
                self.cancellation_backdating_days)
        if not self.version or any(type(n) is not int or not 0 <= n <= 3650 for n in days):
            raise ValueError("Ungültige Produktfristen.")

    def withdrawal_deadline(self, submitted_at):
        return date.fromisoformat(business_day(submitted_at)) + timedelta(days=self.application_withdrawal_days)

    def cancellation_allowed(self, received_at, effective):
        received, target = date.fromisoformat(business_day(received_at)), date.fromisoformat(effective)
        if target < received:
            allowed = (received - target).days <= self.cancellation_backdating_days
        else:
            allowed = (target - received).days >= self.cancellation_notice_days
        return allowed
