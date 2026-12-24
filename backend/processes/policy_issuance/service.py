"""Fiktive lokale Antragsannahme mit eingefrorenem Tarifangebot."""
from ...database import applications
from ...modules.products.age import with_age
from ...modules.products.demo_tariff import DEMO_VERSION
from ...modules.products.catalog import calculate_version, new_business_version
from ...modules.customers.service import FIELDS, normalize


def submit(payload):
    if not isinstance(payload, dict):
        raise ValueError("Ein Antragsobjekt wird benötigt.")
    if set(payload) - {"product", "version", "inputs", "effective_at", "effective_until", "customer",
                     "payment_frequency"}:
        raise ValueError("Der Neuantrag enthält nicht vorgesehene Angaben.")
    if not isinstance(payload.get("customer"), dict) or set(payload["customer"]) - set(FIELDS):
        raise ValueError("Der Neuantrag enthält nicht vorgesehene Kundenangaben.")
    start = applications.effective_date(payload.get("effective_at"))
    selected = new_business_version(payload.get("product", DEMO_VERSION.product.id),
                                   payload.get("version", DEMO_VERSION.version))
    end = applications.effective_date(payload["effective_until"]) if payload.get("effective_until") else None
    if end is not None and end <= start:
        raise ValueError("Das fachliche Ende muss nach dem Beginn liegen.")
    if start < selected.valid_from.isoformat() or (
        selected.valid_until and start > selected.valid_until.isoformat()
    ):
        raise ValueError("Der Versicherungsbeginn liegt außerhalb der Tarifgültigkeit.")
    inputs = payload.get("inputs")
    customer = normalize(payload.get("customer"))
    if not isinstance(inputs, dict) or inputs.get("postal_code") != customer["postal_code"]:
        raise ValueError("Tarif-PLZ und Anschrift müssen übereinstimmen.")
    inputs = with_age(inputs, start)
    _, quote = calculate_version(selected.product.id, selected.version, inputs)
    quote["contents"] = [
        {"id": item.id, "title": item.title, "description": item.description,
         "limit": str(item.limit) if item.limit is not None else None}
        for item in selected.contents
    ]
    # Nur die tariflich verwendeten Eingaben übernehmen.
    inputs = {key: inputs[key] for key in ("postal_code", "birth_date", "age", "family", "children")}
    return applications.submit(inputs, quote, start, customer=customer, end=end,
                               payment_frequency=payload.get("payment_frequency", "yearly"))
