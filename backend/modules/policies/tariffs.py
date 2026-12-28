"""Produktversion eines Vertrags im Zeitverlauf. Sie folgt aus dem Vertragsstand, nicht aus dem Antrag."""
import json
from decimal import ROUND_HALF_UP, Decimal

from ...database import application_calculations
from ..products.catalog import calculate_version, product_version


def version_of(snapshot, quote):
    """Produktversion eines Vertragsstands. ``quote`` ist die Berechnung bei Vertragsschluss."""
    return product_version(quote["product"], snapshot.get("tariff_version") or quote["version"])


def calculation(db, snapshot):
    """Berechnung, deren Beitrag für einen Vertragsstand gilt."""
    if snapshot.get("policy_calculation_id"):
        return application_calculations.unpack(db.execute(
            "SELECT * FROM policy_premium_calculations WHERE id = ?", (snapshot["policy_calculation_id"],)).fetchone())
    return application_calculations.by_id(db, snapshot["calculation_id"])


def adjustment_entry(adjustment):
    """Angaben einer Beitragsanpassung, die der Vertragsstand mitführt."""
    return {"id": adjustment["id"], "product_id": adjustment["product_id"],
            "product_version": adjustment["product_version"], "percent": adjustment["percent"]}


def matches(version, adjustment):
    return (version.product.id, version.version) == (adjustment["product_id"], adjustment["product_version"])


def price(version, inputs, adjustments=()):
    """Tarifbeitrag samt den Anpassungen dieses Tarifs. Gerundet wird erst das Ergebnis."""
    _, result = calculate_version(version.product.id, version.version, inputs)
    factor = None
    for adjustment in adjustments:
        if matches(version, adjustment):
            factor = (factor or Decimal(1)) * (1 + Decimal(adjustment["percent"]) / 100)
    if factor is None:
        return result
    premium = (Decimal(result["damage_cost"]) + Decimal(result["fixed_cost"])) * factor
    return dict(result, premium=str(premium.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)), adjustment_factor=str(factor))


def has_price(version, state):
    """Bietet der Tarif für die Merkmale dieses Vertragsstands einen Beitrag?"""
    try:
        calculate_version(version.product.id, version.version, {field: state["risk_" + field] for field in ("postal_code", "age", "family", "children")})
    except ValueError:
        return False
    return True


def at(db, policy_id, day):
    """Geltende Produktversion. Vor dem Beginn zählt der erste Stand, nach dem Ende der letzte."""
    issue = db.execute("""
        SELECT snapshot FROM policy_versions WHERE policy_id = ? AND change_key = 'issue' ORDER BY recorded_at DESC, id DESC LIMIT 1
    """, (policy_id,)).fetchone()
    if issue is None:
        raise ValueError("Police nicht gefunden.")
    first = json.loads(issue["snapshot"])
    quote = first.get("quote") or (
        application_calculations.by_id(db, first["calculation_id"]) if "calculation_id" in first else
        application_calculations.latest(db, first["application_id"]))["quote"]
    row = db.execute("""
        SELECT v.snapshot FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from <= ?
        ORDER BY i.business_valid_from DESC LIMIT 1
    """, (policy_id, day)).fetchone()
    return version_of(json.loads(row["snapshot"]) if row else first, quote)
