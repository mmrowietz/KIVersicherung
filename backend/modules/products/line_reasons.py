"""Spartenkataloge für Beendigungsgründe."""
from .termination_reasons import LineReasonCatalog, ReasonOption

PRIVATE_LIABILITY_REASONS = LineReasonCatalog(
    "privathaftpflicht", "phv-gruende-v1",
    cancellation=(
        ReasonOption("customer_request", "Kundenwunsch"),
        ReasonOption("replacement_contract", "Ersatzvertrag"),
        ReasonOption("duplicate_contract", "Doppelvertrag"),
    ),
    withdrawal=(
        ReasonOption("customer_request", "Kundenwunsch"),
        ReasonOption("duplicate_application", "Doppelter Antrag"),
        ReasonOption("incorrect_application", "Fehlerhafter Antrag"),
    ),
)
