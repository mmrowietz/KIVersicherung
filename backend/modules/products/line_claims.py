"""Schadenarten und pauschale Reserven je Sparte. Ob eine Art versichert ist, folgt aus den Leistungen der Produktversion."""
from decimal import Decimal

from .claim_reserves import LineReserves
from .claim_rules import LATER_KINDS, ClaimKind

PRIVATE_LIABILITY_CLAIM_KINDS = (
    ClaimKind("property_damage", "Sachschaden", "private-liability"),
    ClaimKind("personal_injury", "Personenschaden", "private-liability"),
    ClaimKind("financial_loss", "Vermögensschaden", "private-liability"),
    ClaimKind("key_loss", "Schlüsselverlust", "key-loss"),
)

# Schadenarten für gegliederte Leistungen. Bestehende Kennungen behalten ihre Bedeutung.
PRIVATE_LIABILITY_DETAILED_KINDS = (
    ClaimKind("property_damage", "Sachschaden", "property-damage"),
    ClaimKind("personal_injury", "Personenschaden", "personal-injury"),
    ClaimKind("financial_loss", "Vermögensschaden", "financial-loss"),
    ClaimKind("key_loss", "Schlüsselverlust", "key-loss"),
    *(ClaimKind(code, label, coverage_id) for code, (label, _, coverage_id) in LATER_KINDS.items()),
)

# Fiktive Beträge in der Währung des Produkts.
PRIVATE_LIABILITY_RESERVES = LineReserves("privathaftpflicht", "phv-reserven-v1", (
    ("property_damage", Decimal("1500")),
    ("personal_injury", Decimal("10000")),
    ("financial_loss", Decimal("3000")),
    ("key_loss", Decimal("800")),
))

PRIVATE_LIABILITY_DETAILED_RESERVES = LineReserves("privathaftpflicht", "phv-reserven-v2", (
    *PRIVATE_LIABILITY_RESERVES.amounts,
    ("rental_damage", Decimal("1500")),
    ("borrowed_item", Decimal("500")),
    ("favour_damage", Decimal("1000")),
    ("work_key_loss", Decimal("1500")),
    ("child_damage", Decimal("800")),
    ("bad_debt", Decimal("5000")),
))
