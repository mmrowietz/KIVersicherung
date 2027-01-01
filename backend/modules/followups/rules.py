"""Versionierte Regeln für Folgearbeiten. Keine lehnt etwas ab: Was eine Regel nicht zusagen kann, bleibt bei einer Person."""
from dataclasses import asdict, dataclass


class _Rules:
    def __post_init__(self):
        values = asdict(self)
        if not values.pop("version") or min(values.values()) < 1:
            raise ValueError("Regelversion und positive Werte werden benötigt.")


@dataclass(frozen=True)
class DeferralRules(_Rules):
    version: str
    max_days: int      # E44: längster Aufschub
    months: int        # E44: höchstens einmal in diesem Zeitraum je Vertrag


@dataclass(frozen=True)
class RecoveryProposalRules(_Rules):
    version: str
    minimum_cents: int  # Darunter lohnt das Verfahren nicht. Demo-Wert, nicht hergeleitet.
    grace_days: int     # So lange nach der letzten Mahnfrist wartet die Regel


@dataclass(frozen=True)
class RetryRules(_Rules):
    version: str
    after_days: int    # Ein weiterer Versuch so viele Tage nach dem letzten gescheiterten


@dataclass(frozen=True)
class ErasureLimits(_Rules):
    version: str
    max_units: int     # E39: Mehr Verträge, Anträge oder Kunden in einem Lauf brechen ihn ab. Demo-Wert.


ERASURE = ErasureLimits("loeschlauf-demo-v1", max_units=100)
DEFERRALS = DeferralRules("stundung-demo-v1", max_days=30, months=12)
RECOVERY_PROPOSALS = RecoveryProposalRules("klagevorschlag-demo-v1", minimum_cents=5000, grace_days=14)
RETRIES = RetryRules("wiederholung-demo-v1", after_days=3)
REMEDIES = "einspruch-abhilfe-demo-v1"
JUDGMENTS = "urteil-umsetzung-demo-v1"
REVIEWS = "pruefliste-demo-v2"
