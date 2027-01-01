"""Was die Leitung zu einer Produktversion sieht: Leistungen, Tarif, Regeln und die automatische Prüfung des Tarifs.

Die Prüfsumme umfasst genau diese Angaben. Ändert sich eine davon, ist es ein anderes Produkt und braucht eine neue Freigabe.
"""
import hashlib
import json
from dataclasses import asdict
from datetime import date
from decimal import Decimal
from functools import lru_cache
from itertools import product as combinations

from ..products import legal_minimum
from ..products.catalog import product_version

JUMP = Decimal("0.30")  # Größter Unterschied zwischen benachbarten Gruppen ohne Hinweis
ORDERED = {"age_band": "Altersgruppen", "children": "Kinderzahl", "postal_group": "Regionen"}


def _plain(value):
    if isinstance(value, (date, Decimal)):
        return str(value)
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    return [_plain(item) for item in value] if isinstance(value, (tuple, list)) else value


@lru_cache(maxsize=None)
def _facts(product, version):
    item = product_version(product, version)
    described = lambda rules: rules.describe() if rules else None
    return json.dumps(_plain({
        "name": item.product.name, "line": item.product.line, "valid_from": item.valid_from, "valid_until": item.valid_until,
        "contents": [content.detail() for content in item.contents],
        "general_exclusions": [exclusion.describe() for exclusion in item.general_exclusions or ()],
        "premium": asdict(item.premium_model), "acceptance": asdict(item.acceptance_rules), "termination": asdict(item.termination_terms),
        "payment": item.payment_plan_rules.describe(), "renewal": described(item.renewal_rules), "adjustment": described(item.adjustment_rules),
        "offer": described(item.offer_rules)}), ensure_ascii=False, sort_keys=True)


def facts(product, version):
    return json.loads(_facts(product, version))


def fingerprint(product, version):
    return hashlib.sha256(_facts(product, version).encode()).hexdigest()


def excluded_by_rules(product, version):
    """Vorschlag für „Für wen das Produkt nicht passt“ aus den Annahmeregeln."""
    rules = product_version(product, version).acceptance_rules
    return " ".join(dict.fromkeys([rule.reason for rule in rules.rules if rule.outcome == "rejected"] + [rules.default_reason]))


def _check(code, label, actual, met):
    return {"code": code, "label": label, "actual": actual, "met": met}


@lru_cache(maxsize=None)
def _tariff(product, version):
    item = product_version(product, version)
    model = item.premium_model
    minimum = legal_minimum.checks(item)
    tables = {table.parameter: table.values for term in (model.damage_cost, model.fixed_cost) for table in term.factors}
    names = list(tables)
    premiums = [model.calculate(dict(zip(names, keys))) for keys in combinations(*([key for key, _ in tables[name]] for name in names))]
    lowest, highest = (f"{value:.2f}" for value in (min(premiums), max(premiums)))
    result = [
        _check("legal_minimum", "Gesetzliche Mindestanforderungen", f"{sum(check.met for check in minimum)} von {len(minimum)} erfüllt", all(check.met for check in minimum)),
        _check("positive", "Beitrag in jeder Kombination über null", f"{lowest} bis {highest} {model.currency} im Jahr, {len(premiums)} Kombinationen", min(premiums) > 0)]
    first = {name: tables[name][0][0] for name in names}
    for name, label in ORDERED.items():
        if name not in tables:
            continue
        steps = [model.calculate(first | {name: key}) for key, _ in tables[name]]
        jump = max((abs(b - a) / a for a, b in zip(steps, steps[1:]) if a), default=Decimal(0))
        result.append(_check(f"jump_{name}", f"Größter Sprung zwischen benachbarten Gruppen: {label}", f"{jump * 100:.0f} %, Hinweis ab {JUMP * 100:.0f} %", jump <= JUMP))
    return tuple(result), "age_band" in tables


def tariff_checks(product, version):
    return [dict(check) for check in _tariff(product, version)[0]]


def uses_age(product, version):
    """Unterschiede nach dem Alter brauchen eine anerkannte Kalkulation (§ 20 Abs. 2 AGG)."""
    return _tariff(product, version)[1]
