"""Schadenreserve je Teilschaden: der Betrag, mit dem der Versicherer voraussichtlich noch rechnen muss.

Vor der Entscheidung schätzt ein Verfahren der Produktversion den Betrag, danach gilt der entschiedene.
Ein neues Verfahren, etwa ein statistisches Modell, wird hier ergänzt und in der Produktversion ausgewählt.
"""
from decimal import Decimal

BASES = {"estimate": "Geschätzt", "decision": "Entschiedene Leistung abzüglich Zahlungen", "no_benefit": "Keine Leistung vorgesehen",
         "not_insured": "Kein Versicherungsschutz"}


def _flat(rules, item):
    return rules.amounts()[item["damage_kind"]]


ESTIMATORS = {"flat": _flat}


def _amount_and_basis(rules, item):
    if item["decision"]:
        return (Decimal(item["payable"]), "decision") if item["decision"]["amount"] else (Decimal(0), "no_benefit")
    if item["outcome"] != "insured":
        return Decimal(0), "not_insured"
    estimate = ESTIMATORS[rules.method](rules, item)
    if item["coverage_limit"] is not None:
        estimate = min(estimate, Decimal(item["coverage_limit"]))
    return max(estimate - Decimal(item["paid"]), Decimal(0)), "estimate"


def required(rules, item):
    """Reserve nach heutigem Stand des Teilschadens, mit Grundlage, Verfahren und Regelversion."""
    amount, basis = _amount_and_basis(rules, item)
    return {"amount": str(amount.quantize(Decimal("0.01"))), "currency": item["currency"], "basis": basis,
            "method": rules.method, "ruleset": rules.version}
