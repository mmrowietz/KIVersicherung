"""Fiktive lokale Antragsannahme mit eingefrorenem Tarifangebot."""
from ...database import applications
from ...modules.products.demo_tariff import DEMO_VERSION, calculate_demo


def submit(payload):
    if not isinstance(payload, dict):
        raise ValueError("Ein Antragsobjekt wird benötigt.")
    start = applications.effective_date(payload.get("effective_at"))
    if start < DEMO_VERSION.valid_from.isoformat() or (
        DEMO_VERSION.valid_until and start > DEMO_VERSION.valid_until.isoformat()
    ):
        raise ValueError("Der Versicherungsbeginn liegt außerhalb der Tarifgültigkeit.")
    inputs = payload.get("inputs")
    quote = calculate_demo(inputs)
    quote["contents"] = [
        {"id": item.id, "title": item.title, "description": item.description,
         "limit": str(item.limit) if item.limit is not None else None}
        for item in DEMO_VERSION.contents
    ]
    # Nur die tariflich verwendeten Eingaben übernehmen.
    inputs = {key: inputs[key] for key in ("postal_code", "age", "family", "children")}
    return applications.submit(inputs, quote, start)
