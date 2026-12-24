"""Entscheidungen je Teilschaden: Eingaben und Prüfregeln."""
from dataclasses import dataclass
from decimal import Decimal

from . import models

OUTCOMES = {"full": "Leistung", "partial": "Teilleistung", "rejected": "Ablehnung", "closed": "Ohne Entscheidung geschlossen"}
PAYABLE = ("full", "partial")
_REQUIRED = {"position", "assessment_id", "outcome", "reason"}


@dataclass(frozen=True)
class Decision:
    """``assessment_id`` ist die Deckungsprüfung, die der entscheidenden Person angezeigt wurde."""
    position: int
    assessment_id: int
    outcome: str
    reason: str
    amount: str | None = None

    @classmethod
    def read(cls, values):
        if not isinstance(values, dict) or not _REQUIRED <= set(values) <= _REQUIRED | {"amount"}:
            raise ValueError("Jede Entscheidung benötigt Teilschaden, Deckungsprüfung, Ergebnis und Begründung.")
        if type(values["position"]) is not int or type(values["assessment_id"]) is not int:
            raise ValueError("Teilschaden und Deckungsprüfung werden als Nummer angegeben.")
        outcome = values["outcome"]
        if not isinstance(outcome, str) or outcome not in OUTCOMES:
            raise ValueError("Das Ergebnis ist Leistung, Teilleistung, Ablehnung oder Schließen ohne Entscheidung.")
        amount = models.amount(values.get("amount"), "Der Betrag")
        if (outcome in PAYABLE) != (amount is not None) or (amount is not None and Decimal(amount) <= 0):
            raise ValueError("Ein Betrag über null gehört genau zu Leistung und Teilleistung.")
        return cls(values["position"], values["assessment_id"], outcome,
                   models.text(values["reason"], "Eine Begründung", models.MAX_ITEM, required=True), amount)


def read_all(values):
    if not isinstance(values, list) or not 1 <= len(values) <= models.MAX_ITEMS:
        raise ValueError(f"Es werden 1 bis {models.MAX_ITEMS} Entscheidungen benötigt.")
    result = [Decision.read(value) for value in values]
    if len({decision.position for decision in result}) != len(result):
        raise ValueError("Je Teilschaden ist nur eine Entscheidung möglich.")
    return result


def check(items, decisions):
    """Prüft neue Entscheidungen gegen alle Teilschäden des Schadens und ihre geltenden Entscheidungen."""
    by_position = {item["position"]: item for item in items}
    for decision in decisions:
        item = by_position.get(decision.position)
        if item is None:
            raise ValueError(f"Teilschaden Nr. {decision.position} gibt es nicht.")
        if item["assessment_id"] != decision.assessment_id:
            raise ValueError(f"Teilschaden Nr. {decision.position} wurde inzwischen neu geprüft. Bitte den Schaden neu öffnen.")
        if decision.outcome in PAYABLE and item["outcome"] != "insured":
            raise ValueError(f"Für Teilschaden Nr. {decision.position} bestand kein Versicherungsschutz. Eine Leistung ist nicht möglich.")
        known = item["decision"]
        if known and (known["outcome"], known["amount"], known["reason"]) == (decision.outcome, decision.amount, decision.reason):
            raise ValueError(f"Diese Entscheidung zu Teilschaden Nr. {decision.position} ist bereits gespeichert.")
    _check_limits(items, {decision.position: decision.amount for decision in decisions})


def _check_limits(items, new):
    """Die Leistungsgrenze gilt je Schaden und Leistungsart, über alle Teilschäden zusammen."""
    totals, limits = {}, {}
    for item in items:
        amount = new[item["position"]] if item["position"] in new else (item["decision"] or {}).get("amount")
        if amount is not None:
            totals[item["coverage_id"]] = totals.get(item["coverage_id"], Decimal(0)) + Decimal(amount)
            limits[item["coverage_id"]] = (item["coverage_limit"], item["currency"])
    for coverage_id, total in totals.items():
        limit, currency = limits[coverage_id]
        if limit is not None and total > Decimal(limit):
            raise ValueError(f"Die Leistungen von zusammen {total} {currency} überschreiten die Leistungsgrenze von {limit} {currency} je Schaden.")
