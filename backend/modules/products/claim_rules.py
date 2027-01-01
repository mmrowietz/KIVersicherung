"""Schadenarten einer Sparte und ihre Zuordnung zu den Leistungen einer Produktversion."""
from dataclasses import dataclass

# Ohne diese Vorgänge lässt sich ein Schaden nicht bearbeiten.
CLAIM_EVENTS = {"claim_report", "claim_item_report", "claim_reassignment", "claim_review", "claim_decision",
                "claim_payment_proposal", "claim_payment_approval", "claim_repayment", "claim_payment_rejection",
                "claim_supplement", "claim_note", "claim_defence", "claim_reclaim_waiver",
                "claim_dialogue_answer", "claim_dialogue_completion", "claim_coverage_assignment", "claim_demand"}


# Mit gegliederten Leistungen eingeführt: Bezeichnung, allgemeine Art in älteren Versionen (None: dort nicht versichert), eigene Leistung.
LATER_KINDS = {
    "rental_damage": ("Schaden an gemieteten Räumen", "property_damage", "rental-damage"),
    "borrowed_item": ("Schaden an geliehenen Sachen", "property_damage", "borrowed-items"),
    "favour_damage": ("Schaden bei einer Gefälligkeit", "property_damage", "favours"),
    "work_key_loss": ("Verlust eines beruflichen Schlüssels", "key_loss", "work-key-loss"),
    "child_damage": ("Schaden durch ein kleines Kind", "property_damage", "young-children"),
    "bad_debt": ("Forderungsausfall", None, "bad-debt"),
}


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
        """Schadenart mit ihrer Leistung. Versionen ohne die genaue Art prüfen die allgemeine, die sie einschließt."""
        known = {kind.code: kind for kind in self.kinds}
        if code in known:
            return known[code]
        if code in LATER_KINDS:
            label, general, coverage_id = LATER_KINDS[code]
            return ClaimKind(code, label, known[general].coverage_id if general in known else coverage_id)
        raise ValueError("Bitte eine Schadenart der Sparte auswählen.")
