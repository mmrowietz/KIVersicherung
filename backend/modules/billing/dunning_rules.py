"""Versionierte Mahnstufen. Eigenes Modul, weil auch die Verrechnung wissen muss, welche Mahnung die letzte ist."""
from dataclasses import dataclass

from ..products.business_events import DELIVERY_DAYS


@dataclass(frozen=True)
class DunningRules:
    version: str
    deadlines: tuple[int, ...]  # Zahlungsfrist in Tagen je Stufe, die letzte einschließlich der Zeit bis zum Zugang


STATUTORY_DAYS = 14  # Mindestfrist ab Zugang der letzten Mahnung (§ 38 Abs. 1 VVG)
RULES = DunningRules("dunning-demo-v2", (14, STATUTORY_DAYS + DELIVERY_DAYS))
# Die zweite Mahnung nach v1 nennt keine Rechtsfolgen. Begonnene Verfahren erhalten deshalb eine dritte.
VERSIONS = {rules.version: rules for rules in (RULES, DunningRules("dunning-demo-v1", (14, *RULES.deadlines)))}
