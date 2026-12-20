"""Fiktive lokale Antragsannahme mit eingefrorenem Tarifangebot."""
from ...database import applications
from ...modules.products.demo_tariff import DEMO_VERSION, calculate_demo
from ...modules.customers.service import normalize


def submit(payload):
    if not isinstance(payload, dict):
        raise ValueError("Ein Antragsobjekt wird benötigt.")
    start = applications.effective_date(payload.get("effective_at"))
    end = applications.effective_date(payload["effective_until"]) if payload.get("effective_until") else None
    if end is not None and end <= start:
        raise ValueError("Das fachliche Ende muss nach dem Beginn liegen.")
    if start < DEMO_VERSION.valid_from.isoformat() or (
        DEMO_VERSION.valid_until and start > DEMO_VERSION.valid_until.isoformat()
    ):
        raise ValueError("Der Versicherungsbeginn liegt außerhalb der Tarifgültigkeit.")
    inputs = payload.get("inputs")
    customer = normalize(payload.get("customer"))
    if not isinstance(inputs, dict) or inputs.get("postal_code") != customer["postal_code"]:
        raise ValueError("Tarif-PLZ und Anschrift müssen übereinstimmen.")
    quote = calculate_demo(inputs)
    quote["contents"] = [
        {"id": item.id, "title": item.title, "description": item.description,
         "limit": str(item.limit) if item.limit is not None else None}
        for item in DEMO_VERSION.contents
    ]
    # Nur die tariflich verwendeten Eingaben übernehmen.
    inputs = {key: inputs[key] for key in ("postal_code", "age", "family", "children")}
    return applications.submit(inputs, quote, start, customer=customer, end=end)
