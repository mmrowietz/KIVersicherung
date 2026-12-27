"""Schadenreserve je Teilschaden: der Betrag, mit dem der Versicherer voraussichtlich noch rechnen muss.

Vor der Entscheidung schätzt ein Verfahren der Produktversion den Betrag, danach gilt der entschiedene.
Ein neues Verfahren, etwa ein statistisches Modell, wird hier ergänzt und in der Produktversion ausgewählt.
"""
from decimal import Decimal

BASES = {"estimate": "Geschätzt", "decision": "Entschiedene Leistung abzüglich Zahlungen", "no_benefit": "Keine Leistung vorgesehen",
         "not_insured": "Kein Versicherungsschutz"}


def _flat(rules, item):
    return rules.amount(item["damage_kind"])


ESTIMATORS = {"flat": _flat}


def _estimate(rules, item):
    estimate = ESTIMATORS[rules.method](rules, item)
    if item["coverage_limit"] is not None:
        estimate = min(estimate, Decimal(item["coverage_limit"]))
    return max(estimate - Decimal(item["paid"]), Decimal(0))


def _amount_and_basis(rules, item):
    """Solange der Kunde wegen des Teilschadens verklagt ist, bleibt mindestens die Schätzung stehen, auch nach einer Ablehnung."""
    if item["decision"]:
        amount, basis = (Decimal(item["payable"]), "decision") if item["decision"]["amount"] else (Decimal(0), "no_benefit")
        estimate = _estimate(rules, item) if item["defended"] and item["outcome"] == "insured" else Decimal(0)
        return (estimate, "estimate") if estimate > amount else (amount, basis)
    if item["outcome"] != "insured":
        return Decimal(0), "not_insured"
    # Ein gewährter, noch nicht gezahlter Abschlag ist mindestens zu erwarten.
    return max(_estimate(rules, item), Decimal(item.get("payable") or 0)), "estimate"


def required(rules, item):
    """Reserve nach heutigem Stand des Teilschadens, mit Grundlage, Verfahren und Regelversion."""
    amount, basis = _amount_and_basis(rules, item)
    return {"amount": str(amount.quantize(Decimal("0.01"))), "currency": item["currency"], "basis": basis,
            "method": rules.method, "ruleset": rules.version}
