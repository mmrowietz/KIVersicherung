"""Beitrag eines Antrags zu seinem Beginn."""
from .age import with_age
from .catalog import calculate_version, product_version


def price(product_id, version, inputs, start):
    """Tariflich verwendete Eingaben und Beitrag mit Leistungen. Maßgeblich ist das Alter bei Beginn."""
    inputs = with_age(inputs, start)
    _, quote = calculate_version(product_id, version, inputs)
    quote["contents"] = [item.describe() for item in product_version(product_id, version).contents]
    return {key: inputs[key] for key in ("postal_code", "birth_date", "age", "family", "children")}, quote
