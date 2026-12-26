"""Schadenarten einer Sparte und ihre Zuordnung zu den Leistungen einer Produktversion."""
from dataclasses import dataclass

# Ohne diese Vorgänge lässt sich ein Schaden nicht bearbeiten.
CLAIM_EVENTS = {"claim_report", "claim_item_report", "claim_reassignment", "claim_review", "claim_decision",
                "claim_payment_proposal", "claim_payment_approval", "claim_repayment", "claim_payment_rejection",
                "claim_supplement", "claim_note", "claim_defence", "claim_reclaim_waiver"}


@dataclass(frozen=True)
class ClaimKind:
    code: str
    label: str
    coverage_id: str  # Leistung, die für diese Schadenart gilt

    def __post_init__(self):
        if not self.code or not self.label or not self.coverage_id:
            raise ValueError("Kennung, Bezeichnung und Leistung einer Schadenart werden benötigt.")


@dataclass(frozen=True)
class ClaimRules:
    version: str
    kinds: tuple[ClaimKind, ...]

    def __post_init__(self):
        if not self.version or not self.kinds or len({kind.code for kind in self.kinds}) != len(self.kinds):
            raise ValueError("Regelversion und eindeutige Schadenarten werden benötigt.")

    def kind(self, code):
        for kind in self.kinds:
            if kind.code == code:
                return kind
        raise ValueError("Bitte eine Schadenart der Sparte auswählen.")
