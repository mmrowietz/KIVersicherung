"""Fiktive lokale Antragsannahme und Angebote mit festgehaltenem Beitrag."""
from ...database import applications
from ...modules.products.age import with_age
from ...modules.products.demo_tariff import DEMO_VERSION
from ...modules.products.catalog import calculate_version, new_business_version
from ...modules.customers.service import FIELDS, normalize


def _terms(payload):
    """Gewählte Produktversion mit geprüftem Beginn und Ende."""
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
    return selected, start, end


def _price(selected, inputs, start):
    """Tariflich verwendete Eingaben und Beitrag mit Leistungen."""
    inputs = with_age(inputs, start)
    _, quote = calculate_version(selected.product.id, selected.version, inputs)
    quote["contents"] = [item.describe() for item in selected.contents]
    return {key: inputs[key] for key in ("postal_code", "birth_date", "age", "family", "children")}, quote


def submit(payload):
    if not isinstance(payload, dict):
        raise ValueError("Ein Antragsobjekt wird benötigt.")
    if set(payload) - {"product", "version", "inputs", "effective_at", "effective_until", "customer",
                     "payment_frequency"}:
        raise ValueError("Der Neuantrag enthält nicht vorgesehene Angaben.")
    if not isinstance(payload.get("customer"), dict) or set(payload["customer"]) - set(FIELDS):
        raise ValueError("Der Neuantrag enthält nicht vorgesehene Kundenangaben.")
    selected, start, end = _terms(payload)
    inputs = payload.get("inputs")
    customer = normalize(payload.get("customer"))
    if not isinstance(inputs, dict) or inputs.get("postal_code") != customer["postal_code"]:
        raise ValueError("Tarif-PLZ und Anschrift müssen übereinstimmen.")
    inputs, quote = _price(selected, inputs, start)
    return applications.submit(inputs, quote, start, customer=customer, end=end,
                               payment_frequency=payload.get("payment_frequency", "yearly"))


def offer(payload, channel, actor=None):
    """Speichert Angaben und Beitrag als Angebot. Es entsteht weder ein Kunde noch ein Antrag."""
    optional = {"product", "version", "payment_frequency", *(("effective_until",) if channel == "internal" else ())}
    if not isinstance(payload, dict) or not {"inputs", "effective_at"} <= set(payload) <= {"inputs", "effective_at", *optional}:
        raise ValueError("Die Angaben zum Angebot sind unvollständig oder nicht vorgesehen.")
    selected, start, end = _terms(payload)
    inputs, quote = _price(selected, payload["inputs"], start)
    outcome, reason, _ = selected.acceptance_rules.evaluate(inputs)
    if outcome != "accepted":
        raise ValueError(f"Für diese Angaben ist kein Angebot möglich. {reason}")
    return applications.create_offer(inputs, quote, start, end=end, payment_frequency=payload.get("payment_frequency", "yearly"),
                                     channel=channel, actor=actor)


def accept_offer(offer_id, customer):
    """Überführt ein Angebot mit unveränderten Angaben und Beitrag in einen Antrag."""
    if not isinstance(customer, dict) or set(customer) != set(FIELDS) - {"postal_code"}:
        raise ValueError("Zum Antrag fehlen Angaben zur Person oder es sind nicht vorgesehene enthalten.")
    found = applications.get_offer(offer_id)
    applications.require_open(found)
    return applications.submit(found["inputs"], found["quote"], found["effective_at"], end=found["effective_until"],
                               customer=normalize(dict(customer, postal_code=found["inputs"]["postal_code"])),
                               payment_frequency=found["payment_frequency"], offer_id=offer_id)
