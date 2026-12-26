"""Auflösung unveränderlicher Produktversionen für historische Anträge."""
from .demo_tariff import DEMO_VERSION, DETAILED_DEMO_VERSION, EXTENDED_DEMO_VERSION, LEGACY_DEMO_VERSION, calculate_demo
from .business_events import EFFECTIVE_RULES
from .tariff_change import check_targets
from dataclasses import asdict

VERSIONS = {(p.product.id, p.version): p for p in (LEGACY_DEMO_VERSION, DEMO_VERSION, EXTENDED_DEMO_VERSION, DETAILED_DEMO_VERSION)}
check_targets(VERSIONS)
CALCULATORS = {key: calculate_demo for key in VERSIONS}
NEW_BUSINESS_VERSIONS = {(p.product.id, p.version) for p in (DEMO_VERSION, EXTENDED_DEMO_VERSION, DETAILED_DEMO_VERSION)}


def product_version(product, version):
    try:
        return VERSIONS[(product, version)]
    except (KeyError, TypeError):
        raise ValueError("Unbekannte Produktversion oder fehlende Prüfregeln.") from None


def version_rules():
    return [{"product": p.product.id, "name": p.product.name, "version": p.version,
             "new_business": (p.product.id, p.version) in NEW_BUSINESS_VERSIONS,
             "acceptance_rules": asdict(p.acceptance_rules),
             "change_pricing_rules": asdict(p.change_pricing_rules),
             "termination_terms": asdict(p.termination_terms),
             "cancellation_rule": EFFECTIVE_RULES[p.business_events.resolve("customer_cancellation", "customer").effective_rule],
             "payment_plan_rules": p.payment_plan_rules.describe(),
             "renewal_rules": p.renewal_rules.describe() if p.renewal_rules else None,
             "offer_rules": p.offer_rules.describe() if p.offer_rules else None,
             "tariff_change_rules": asdict(p.tariff_change_rules) if p.tariff_change_rules else None,
             "adjustment_rules": p.adjustment_rules.describe() if p.adjustment_rules else None,
             "termination_reasons": {
                 "version": p.termination_reasons.version, "line_id": p.termination_reasons.line.line_id,
                 "line_version": p.termination_reasons.line.version,
                 **{kind: [asdict(o) for o in p.termination_reasons.options(kind)]
                    for kind in ("cancellation", "withdrawal")},
             }} for p in VERSIONS.values()]


def calculate_version(product, version, inputs):
    selected = product_version(product, version)
    calculator = CALCULATORS.get((product, version))
    if calculator is None:
        raise ValueError("Für dieses Produkt fehlt eine Beitragsfunktion.")
    return selected, calculator(inputs, selected)


def new_business_version(product, version):
    if not isinstance(product, str) or not isinstance(version, str) or (product, version) not in NEW_BUSINESS_VERSIONS:
        raise ValueError("Diese Produktversion ist für Neuanträge nicht verfügbar.")
    return product_version(product, version)
