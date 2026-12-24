"""Schadenarten und pauschale Reserven je Sparte. Ob eine Art versichert ist, folgt aus den Leistungen der Produktversion."""
from decimal import Decimal

from .claim_reserves import LineReserves
from .claim_rules import ClaimKind

PRIVATE_LIABILITY_CLAIM_KINDS = (
    ClaimKind("property_damage", "Sachschaden", "private-liability"),
    ClaimKind("personal_injury", "Personenschaden", "private-liability"),
    ClaimKind("financial_loss", "Vermögensschaden", "private-liability"),
    ClaimKind("key_loss", "Schlüsselverlust", "key-loss"),
)

# Fiktive Beträge in der Währung des Produkts.
PRIVATE_LIABILITY_RESERVES = LineReserves("privathaftpflicht", "phv-reserven-v1", (
    ("property_damage", Decimal("1500")),
    ("personal_injury", Decimal("10000")),
    ("financial_loss", Decimal("3000")),
    ("key_loss", Decimal("800")),
))
