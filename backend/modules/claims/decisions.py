"""Entscheidungen je Teilschaden: Eingaben und Prüfregeln."""
from dataclasses import dataclass
from decimal import Decimal

from . import models, payments
from ..reasons import choices

OUTCOMES = {"full": "Leistung", "partial": "Teilleistung", "rejected": "Ablehnung", "closed": "Ohne Entscheidung geschlossen"}
PAYABLE = ("full", "partial")
_REQUIRED = {"position", "assessment_id", "outcome", "reason"}


@dataclass(frozen=True)
class Decision:
    """``assessment_id`` ist die Deckungsprüfung, die der entscheidenden Person angezeigt wurde. ``reason`` ist der fertige Wortlaut."""
    position: int
    assessment_id: int
    outcome: str
    reason: str | None
    amount: str | None = None
    choice: dict | None = None  # Wahl aus dem Begründungskatalog, bis sie zum Wortlaut wird
    payment: dict | None = None  # Empfänger, mit dem der Zahlungsvorschlag zugleich entsteht

    @classmethod
    def read(cls, values, own_reason=None):
        """``own_reason``: fester Wortlaut statt einer Wahl aus dem Katalog, etwa nach einem Einspruch."""
        required = _REQUIRED - {"reason"} if own_reason else _REQUIRED
        if not isinstance(values, dict) or not required <= set(values) <= required | {"amount", "payment"}:
            raise ValueError("Jede Entscheidung benötigt Teilschaden, Deckungsprüfung, Ergebnis und Begründung.")
        if type(values["position"]) is not int or type(values["assessment_id"]) is not int:
            raise ValueError("Teilschaden und Deckungsprüfung werden als Nummer angegeben.")
        outcome = values["outcome"]
        if not isinstance(outcome, str) or outcome not in OUTCOMES:
            raise ValueError("Das Ergebnis ist Leistung, Teilleistung, Ablehnung oder Schließen ohne Entscheidung.")
        amount = models.amount(values.get("amount"), "Der Betrag")
        if (outcome in PAYABLE) != (amount is not None) or (amount is not None and Decimal(amount) <= 0):
            raise ValueError("Ein Betrag über null gehört genau zu Leistung und Teilleistung.")
        payment = values.get("payment")
        if payment is not None:
            if outcome not in PAYABLE or not isinstance(payment, dict) or not {"recipient"} <= set(payment) <= {"recipient", "recipient_name"}:
                raise ValueError("Ein Empfänger gehört nur zu Leistung und Teilleistung.")
            payment = payments.recipient(payment["recipient"], payment.get("recipient_name"))
        return cls(values["position"], values["assessment_id"], outcome, own_reason, amount,
                   None if own_reason else choices.read(values["reason"]), payment)


def read_all(values):
    if not isinstance(values, list) or not 1 <= len(values) <= models.MAX_ITEMS:
        raise ValueError(f"Es werden 1 bis {models.MAX_ITEMS} Entscheidungen benötigt.")
    result = [Decision.read(value) for value in values]
    if len({decision.position for decision in result}) != len(result):
        raise ValueError("Je Teilschaden ist nur eine Entscheidung möglich.")
    return result


def known(items, decisions):
    """Nur vorhandene Teilschäden mit der Deckungsprüfung, die der Person vorlag."""
    by_position = {item["position"]: item for item in items}
    for decision in decisions:
        item = by_position.get(decision.position)
        if item is None:
            raise ValueError(f"Teilschaden Nr. {decision.position} gibt es nicht.")
        if item["assessment_id"] != decision.assessment_id:
            raise ValueError(f"Teilschaden Nr. {decision.position} wurde inzwischen neu geprüft. Bitte den Schaden neu öffnen.")
    return decisions


def check(items, decisions):
    """Prüft neue Entscheidungen gegen alle Teilschäden des Schadens und ihre geltenden Entscheidungen."""
    by_position = {item["position"]: item for item in items}
    for decision in known(items, decisions):
        item = by_position[decision.position]
        if decision.outcome in PAYABLE and item["outcome"] != "insured":
            raise ValueError(f"Für Teilschaden Nr. {decision.position} bestand kein Versicherungsschutz. Eine Leistung ist nicht möglich.")
        if decision.outcome in PAYABLE and item["finding"]["outcome"] == "review":
            raise ValueError(f"Für Teilschaden Nr. {decision.position} ist noch offen, welche Leistung gilt. Bitte zuerst die Zuordnung bestätigen.")
        current = item["decision"]
        if current and (current["outcome"], current["amount"], current["reason"]) == (decision.outcome, decision.amount, decision.reason):
            raise ValueError(f"Diese Entscheidung zu Teilschaden Nr. {decision.position} ist bereits gespeichert.")
    check_limits(items, {decision.position: decision.amount for decision in decisions})


def _granted(item):
    """Betrag der geltenden Entscheidung oder des Abschlags."""
    return (item["decision"] or item["advance"] or {}).get("amount")


def _exhausted(items, concerned, amounts):
    """Ist eine Leistungsgrenze der betroffenen Teilschäden mit diesen Beträgen erreicht? Übrige Teilschäden zählen mit."""
    for part in concerned:
        used = sum(Decimal(amounts.get(item["position"]) or _granted(item) or 0)
                   for item in items if item["coverage_id"] == part["coverage_id"])
        if part["coverage_limit"] is not None and used >= Decimal(part["coverage_limit"]):
            return True
    return False


def for_judgment(items, linked, amounts, due, reason, *, partial=False):
    """Entscheidungen zu einem Urteil, Anerkenntnis oder Vergleich mit der geschädigten Person.

    ``linked`` sind die betroffenen Teilschäden, ``amounts`` nennt je Nummer die Leistung insgesamt, ``due`` den festgestellten Betrag
    einschließlich bereits gezahlter Beträge. Weniger ist nur zulässig, wenn die Leistungsgrenze erreicht ist.
    """
    concerned = [item for item in items if item["id"] in linked and item["outcome"] == "insured"]
    if not concerned:
        return []  # Der Versicherungsschutz ist nach neuer Zuordnung entfallen, eine Leistung ist nicht möglich.
    if not isinstance(amounts, dict) or set(amounts) != {str(item["position"]) for item in concerned}:
        raise ValueError("Bitte für jeden betroffenen Teilschaden mit Versicherungsschutz die Leistung angeben, ohne Leistung 0.")
    chosen = {int(position): models.amount(value, "Die Leistung") or "0.00" for position, value in amounts.items()}
    total, owed = sum(map(Decimal, chosen.values())), Decimal(due or 0)
    if total > owed:
        raise ValueError(f"Die Leistungen von zusammen {total} übersteigen den festgestellten Betrag von {owed}.")
    if total < owed and not _exhausted(items, concerned, chosen):
        raise ValueError(f"Die Leistungen von zusammen {total} erreichen den festgestellten Betrag von {owed} nicht. Weniger ist nur bei erreichter Leistungsgrenze zulässig.")
    result = []
    for item in concerned:
        amount = chosen[item["position"]] if Decimal(chosen[item["position"]]) else None
        if item["decision"] is None or item["decision"]["amount"] != amount:
            outcome = "rejected" if amount is None else "partial" if partial or total < owed else "full"
            result.append(Decision(item["position"], item["assessment_id"], outcome, reason, amount))
    return result


def check_limits(items, new):
    """Die Leistungsgrenze gilt je Schaden und Leistungsart, über alle Teilschäden zusammen."""
    totals, limits = {}, {}
    for item in items:
        amount = new[item["position"]] if item["position"] in new else _granted(item)
        if amount is not None:
            totals[item["coverage_id"]] = totals.get(item["coverage_id"], Decimal(0)) + Decimal(amount)
            limits[item["coverage_id"]] = (item["coverage_limit"], item["currency"])
    for coverage_id, total in totals.items():
        limit, currency = limits[coverage_id]
        if limit is not None and total > Decimal(limit):
            raise ValueError(f"Die Leistungen von zusammen {total} {currency} überschreiten die Leistungsgrenze von {limit} {currency} je Schaden.")
