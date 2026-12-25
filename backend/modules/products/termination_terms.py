"""Fiktive, produktversionsbezogene Fristen für Bestands- und Antragsprozesse."""
from dataclasses import dataclass
from datetime import date, timedelta

from ..policies.periods import months_later, next_working_day
from ...database.clock import business_day

LONGEST_MONTHS = 12  # Danach erlischt der Widerruf auch ohne vollständige Unterlagen, wenn der Kunde belehrt wurde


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

    def withdrawal_deadline(self, concluded, documents=None, instructed=None):
        """Letzter Tag für den Widerruf eines Vertrags (§ 8 VVG), ``None`` ohne nachgewiesene Belehrung.

        ``concluded`` ist der Tag des Vertragsschlusses, ``documents`` und ``instructed`` der Zugang der Unterlagen
        und der Belehrung. Tag des Zugangs und des Vertragsschlusses zählen nicht mit.
        """
        if instructed is None:
            return None
        days = timedelta(days=self.application_withdrawal_days)
        longest = months_later(concluded, LONGEST_MONTHS) + days
        if documents is None:
            return longest
        # Wer erst spät belehrt wird, hat trotzdem die volle Frist.
        return min(next_working_day(max(concluded, documents, instructed) + days), max(longest, next_working_day(instructed + days)))

    def transfer_possible_from(self, submitted_at):
        """Letzter Tag nach dem Antrag, an dem der Vertrag noch nicht auf eine andere Person übergehen kann."""
        return date.fromisoformat(business_day(submitted_at)) + timedelta(days=self.application_withdrawal_days)

    def cancellation_allowed(self, received_at, effective):
        received, target = date.fromisoformat(business_day(received_at)), date.fromisoformat(effective)
        if target < received:
            allowed = (received - target).days <= self.cancellation_backdating_days
        else:
            allowed = (target - received).days >= self.cancellation_notice_days
        return allowed
