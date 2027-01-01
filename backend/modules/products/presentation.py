"""Hierarchische Produktansichten für öffentliche und technische Kataloge."""
from dataclasses import asdict
from datetime import date
from decimal import Decimal

from . import conditions, legal_minimum
from .catalog import NEW_BUSINESS_VERSIONS, VERSIONS, product_version
from .states import SUBJECTS


def _serializable(value):
    if isinstance(value, (date, Decimal)):
        return str(value)
    if isinstance(value, dict):
        return {key: _serializable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_serializable(item) for item in value]
    return value


def product_catalog(public=False, on_sale=NEW_BUSINESS_VERSIONS):
    """``on_sale`` nennt die Versionen mit gültiger Freigabe."""
    lines = {}
    for key, version in VERSIONS.items():
        available = key in NEW_BUSINESS_VERSIONS and key in on_sale
        if public and not available:
            continue
        line_id = version.acceptance_rules.line_id
        line = lines.setdefault(line_id, {"id": line_id, "name": version.product.line, "products": {}})
        product = line["products"].setdefault(version.product.id, {
            "id": version.product.id, "name": version.product.name, "versions": []})
        product["versions"].append({
            "version": version.version, "valid_from": str(version.valid_from),
            "valid_until": str(version.valid_until) if version.valid_until else None,
            "new_business": available,
            "offer_valid_days": version.offer_rules.valid_days if version.offer_rules else None,
            "contents": [content.detail() for content in version.contents],
            "conditions": conditions.describe(version),
        })
    for line in lines.values():
        line["products"] = list(line["products"].values())
    return list(lines.values())


def product_details(line, product, version):
    selected = product_version(product, version)
    if selected.acceptance_rules.line_id != line:
        raise ValueError("Produkt gehört nicht zur angegebenen Sparte.")
    return {**_serializable(asdict(selected)),
            "contents": [content.detail() for content in selected.contents],
            "general_exclusions": None if selected.general_exclusions is None else [item.describe() for item in selected.general_exclusions],
            "business_events": selected.business_events.describe() if selected.business_events else None,
            "legal_minimum": legal_minimum.describe(selected),
            "new_business": (product, version) in NEW_BUSINESS_VERSIONS}


def event_catalog():
    """Vorgangskatalog aller Produkte. Versionen mit gleichen Vorgängen stehen zusammen."""
    catalogs = []
    for version in VERSIONS.values():
        if version.business_events is None:
            continue
        product = {"line": version.product.line, "product_id": version.product.id, "product": version.product.name}
        described = version.business_events.describe()
        known = next((c for c in catalogs if c["product_id"] == product["product_id"] and c["catalog"] == described), None)
        if known:
            known["versions"].append(version.version)
        else:
            catalogs.append({**product, "versions": [version.version], "catalog": described})
    return {"subjects": [subject.describe() for subject in SUBJECTS.values()], "catalogs": catalogs}
