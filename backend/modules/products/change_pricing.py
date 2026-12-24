"""Produktregeln für die Beitragswirkung von Bestandsänderungen."""
from dataclasses import dataclass

CHANGE_FIELDS = ("family", "children", "postal_code", "street", "house_number", "city", "birth_date", "holder", "renewal", "tariff",
                 "adjustment")


@dataclass(frozen=True)
class ChangePricingRules:
    version: str
    reprice_fields: tuple[str, ...]
    unchanged_price_fields: tuple[str, ...]

    def __post_init__(self):
        fields = self.reprice_fields + self.unchanged_price_fields
        if not self.version or len(set(fields)) != len(fields) or set(fields) != set(CHANGE_FIELDS):
            raise ValueError("Für jedes Änderungsmerkmal ist eine Beitragsregel erforderlich.")

    def evaluate(self, changed_fields):
        if not set(changed_fields) <= set(CHANGE_FIELDS):
            raise ValueError("Unbekanntes Änderungsmerkmal.")
        rated = sorted(set(changed_fields) & set(self.reprice_fields))
        if rated:
            return True, "Tarifrelevante Änderung: " + ", ".join(rated)
        return False, "Die geänderten Merkmale erfordern laut Produktregel keinen neuen Beitrag."
