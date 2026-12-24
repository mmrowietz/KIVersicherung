"""Schadenarten je Sparte. Ob eine Art versichert ist, folgt aus den Leistungen der Produktversion."""
from .claim_rules import ClaimKind

PRIVATE_LIABILITY_CLAIM_KINDS = (
    ClaimKind("property_damage", "Sachschaden", "private-liability"),
    ClaimKind("personal_injury", "Personenschaden", "private-liability"),
    ClaimKind("financial_loss", "Vermögensschaden", "private-liability"),
    ClaimKind("key_loss", "Schlüsselverlust", "key-loss"),
)
