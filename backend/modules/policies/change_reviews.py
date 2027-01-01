"""Geprüfte Vertragsänderungen mit Ergebnis, auch abgelehnte. Eine Tabelle für alle Arten, geschlüsselt wie ``change_types``.

Welche Angaben eine Art braucht, prüft die Datenbank. Leser wählen immer eine Art, sonst sehen sie alle.
"""
from dataclasses import dataclass

from ...database.store import encode
from .change_types import INSURER_TERMINATIONS

_NUMBER = "COALESCE(former_id, id) AS id"  # Übernommene Zeilen behalten ihre frühere Nummer.
_TIMES = ("technical_valid_from", "technical_valid_to", "business_valid_from", "business_valid_to")
_KIND = f"""CASE WHEN change_code = 'application_withdrawal' THEN 'application_withdrawal'
    WHEN change_code = 'cancellation_withdrawal' THEN 'cancellation_withdrawal'
    WHEN change_code IN ({', '.join(repr(code) for code in INSURER_TERMINATIONS)}) THEN 'insurer_cancellation'
    ELSE 'cancellation' END AS kind"""


@dataclass(frozen=True)
class ReviewType:
    """``fields`` sind die Angaben, die Schnittstellen und Auskunft zu dieser Art liefern."""
    codes: tuple
    fields: tuple

    @property
    def condition(self):
        return f"change_code IN ({', '.join(repr(code) for code in self.codes)})"

    @property
    def columns(self):
        return ", ".join(self.fields)

    @property
    def rows(self):
        """Ersatz für einen Tabellennamen in ``FROM`` und ``JOIN``."""
        return f"(SELECT {self.columns} FROM change_reviews WHERE {self.condition})"


HOLDER = ReviewType(("policyholder_change", "policyholder_death_continuation"), (
    _NUMBER, "policy_id", "previous_customer_id", "customer_id", "change_id", "outcome", "decision_reason", "ruleset", "details",
    "reason", "recorded_by", "recorded_at", "effective_at", *_TIMES))
TARIFF = ReviewType(("tariff_change",), (
    _NUMBER, "policy_id", "customer_id", "change_id", "product_id", "previous_version", "tariff_version", "previous_premium",
    "premium", "currency", "outcome", "decision_reason", "ruleset", "acceptance_ruleset", "details", "reason", "recorded_by",
    "recorded_at", "effective_at", *_TIMES))
RENEWAL = ReviewType(("contract_renewal",), (
    _NUMBER, "policy_id", "customer_id", "change_id", "outcome", "decision_reason", "ruleset", "acceptance_ruleset", "details",
    "renewed_until", "recorded_at", "effective_at", *_TIMES))
ADJUSTMENT = ReviewType(("premium_adjustment",), (
    _NUMBER, "adjustment_id", "policy_id", "customer_id", "change_id", "outcome", "decision_reason", "previous_premium",
    "premium", "currency", "terminable_until", "ruleset", "recorded_at", "effective_at", *_TIMES))
TERMINATION = ReviewType(
    ("customer_cancellation", "special_cancellation", *INSURER_TERMINATIONS, "application_withdrawal", "customer_after_claim", "cancellation_withdrawal",
     "customer_after_disclosure", "risk_lapsed", "double_insurance"), (
        "request_id AS id", "application_id", "policy_id", _KIND, "recorded_at", "effective_at", "deadline", "ruleset", "outcome",
        "decision_reason AS reason", "reason AS request_reason", "reason_code", "reason_catalog_version",
        "line_reason_catalog_version", *_TIMES, "recorded_by"))
TYPES = (HOLDER, TARIFF, RENEWAL, ADJUSTMENT, TERMINATION)


def record(db, change_code, outcome, decision_reason, ruleset, recorded, effective, *, details=None, **values):
    """Speichert eine Prüfung. ``values`` sind Spalten von ``change_reviews``, die nur einzelne Arten haben."""
    values.update(change_code=change_code, outcome=outcome, decision_reason=decision_reason, ruleset=ruleset,
                  details=None if details is None else encode(details), recorded_at=recorded, effective_at=effective)
    db.execute(f"INSERT INTO change_reviews ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))
