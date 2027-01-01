"""Fiktive lokale Antragsannahme und Angebote mit festgehaltenem Beitrag."""
from ..portal_access import service as portal_access
from ...database import applications, product_approval_store
from ...database.calculation_history import record_calculation
from ...modules.products.demo_tariff import DEMO_VERSION
from ...modules.products.catalog import new_business_version
from ...modules.products.pricing import price
from ...modules.customers.service import FIELDS, normalize


def _offered(product, version, channel):
    """Produktversion für Neuanträge mit gültiger Freigabe für den Vertriebsweg (§ 23 VAG)."""
    selected = new_business_version(product, version)
    product_approval_store.require_on_sale(product, version, channel)
    return selected


def _terms(payload, channel):
    """Gewählte Produktversion mit geprüftem Beginn und Ende."""
    start = applications.effective_date(payload.get("effective_at"))
    selected = _offered(payload.get("product", DEMO_VERSION.product.id), payload.get("version", DEMO_VERSION.version), channel)
    end = applications.effective_date(payload["effective_until"]) if payload.get("effective_until") else None
    if end is not None and end <= start:
        raise ValueError("Das fachliche Ende muss nach dem Beginn liegen.")
    if start < applications.clock.today():
        raise ValueError("Der Versicherungsbeginn darf nicht in der Vergangenheit liegen.")
    if start < selected.valid_from.isoformat() or (
        selected.valid_until and start > selected.valid_until.isoformat()
    ):
        raise ValueError("Der Versicherungsbeginn liegt außerhalb der Tarifgültigkeit.")
    return selected, start, end


def _concluded(application, path=None):
    """Der Antrag ist gespeichert. Vertrag, Nachweis oder Ablehnung folgen nach Regeln."""
    status = portal_access.after(applications.conclude(application["id"]))
    return dict(application, **{key: status[key] for key in ("status", "reason", "customer_id", "policy_id")})


def _declared(existing_customer):
    if type(existing_customer) is not bool:
        raise ValueError("Bitte angeben, ob Sie bereits Kunde sind.")
    return existing_customer


def _consents(consents, channel):
    """Im öffentlichen Auftritt gehören Unterlagen und Zustimmungen zu jedem Antrag. Erfassen Mitarbeitende ihn, liegen sie dem Versicherungsschein bei."""
    if consents is None and channel == "public":
        raise ValueError("Bitte lassen Sie sich zuerst die Unterlagen zum Vertrag anzeigen.")
    return consents


def quote(payload, channel):
    """Beitrag vor dem Antrag. Mit Beginn zählt das Alter an diesem Tag, wie im Antrag, sonst das heutige."""
    required = {"product", "version", "inputs"}
    if not isinstance(payload, dict) or not required <= set(payload) <= {*required, "effective_at"}:
        raise ValueError("Produkt, Version und Tarifeingaben werden benötigt.")
    if "effective_at" in payload:
        selected, start, _ = _terms(payload, channel)
    else:
        selected, start = _offered(payload["product"], payload["version"], channel), applications.clock.today()
    inputs, report = price(selected.product.id, selected.version, payload["inputs"], start)
    return dict(report, calculation_id=record_calculation(inputs, report))


def information(payload, channel):
    """Unterlagen zum gewünschten Tarif, Beginn und Beitrag, bevor der Kunde den Antrag stellt."""
    fields = {"product", "version", "inputs", "effective_at", "payment_frequency"}
    if not isinstance(payload, dict) or not {"inputs", "effective_at"} <= set(payload) <= fields:
        raise ValueError("Die Angaben für die Unterlagen sind unvollständig oder nicht vorgesehen.")
    selected, start, end = _terms(payload, channel)
    inputs, quote = price(selected.product.id, selected.version, payload["inputs"], start)
    record_calculation(inputs, quote)
    return applications.provide_information(quote, start, end, payload.get("payment_frequency", "yearly"))


def offer_information(offer_id):
    found = applications.get_offer(offer_id)
    applications.require_open(found)
    return applications.provide_information(found["quote"], found["effective_at"], found["effective_until"], found["payment_frequency"])


def submit(payload, channel="internal"):
    if not isinstance(payload, dict):
        raise ValueError("Ein Antragsobjekt wird benötigt.")
    if set(payload) - {"product", "version", "inputs", "effective_at", "effective_until", "customer",
                     "payment_frequency", "existing_customer", "consents"}:
        raise ValueError("Der Neuantrag enthält nicht vorgesehene Angaben.")
    if not isinstance(payload.get("customer"), dict) or set(payload["customer"]) - set(FIELDS):
        raise ValueError("Der Neuantrag enthält nicht vorgesehene Kundenangaben.")
    selected, start, end = _terms(payload, channel)
    inputs = payload.get("inputs")
    customer = normalize(payload.get("customer"))
    if not isinstance(inputs, dict) or inputs.get("postal_code") != customer["postal_code"]:
        raise ValueError("Tarif-PLZ und Anschrift müssen übereinstimmen.")
    inputs, quote = price(selected.product.id, selected.version, inputs, start)
    return _concluded(applications.submit(
        inputs, quote, start, customer=customer, end=end, payment_frequency=payload.get("payment_frequency", "yearly"), channel=channel,
        existing_customer=_declared(payload.get("existing_customer", False)), consents=_consents(payload.get("consents"), channel)))


def offer(payload, channel, actor=None):
    """Speichert Angaben und Beitrag als Angebot. Es entsteht weder ein Kunde noch ein Antrag."""
    optional = {"product", "version", "payment_frequency", *(("effective_until",) if channel == "internal" else ())}
    if not isinstance(payload, dict) or not {"inputs", "effective_at"} <= set(payload) <= {"inputs", "effective_at", *optional}:
        raise ValueError("Die Angaben zum Angebot sind unvollständig oder nicht vorgesehen.")
    selected, start, end = _terms(payload, channel)
    inputs, quote = price(selected.product.id, selected.version, payload["inputs"], start)
    outcome, reason, _ = selected.acceptance_rules.evaluate(inputs)
    if outcome != "accepted":
        raise ValueError(f"Für diese Angaben ist kein Angebot möglich. {reason}")
    return applications.create_offer(inputs, quote, start, end=end, payment_frequency=payload.get("payment_frequency", "yearly"),
                                     channel=channel, actor=actor)


def accept_offer(offer_id, customer, existing_customer=False, channel="internal", consents=None):
    """Überführt ein Angebot mit unveränderten Angaben und Beitrag in einen Antrag."""
    if not isinstance(customer, dict) or set(customer) != set(FIELDS) - {"postal_code"}:
        raise ValueError("Zum Antrag fehlen Angaben zur Person oder es sind nicht vorgesehene enthalten.")
    found = applications.get_offer(offer_id)
    applications.require_open(found)
    return _concluded(applications.submit(found["inputs"], found["quote"], found["effective_at"], end=found["effective_until"],
                               customer=normalize(dict(customer, postal_code=found["inputs"]["postal_code"])),
                               payment_frequency=found["payment_frequency"], offer_id=offer_id, channel=channel,
                               existing_customer=_declared(existing_customer), consents=_consents(consents, channel)))


def resolve_identity(application_id, candidate_index, create_new):
    """Einzelfall: Mitarbeitende ordnen zu, danach läuft der Abschluss weiter."""
    result = applications.resolve_identity_choice(application_id, candidate_index, create_new)
    return dict(result, **portal_access.after(applications.conclude(application_id)))


def issue(application_id):
    return portal_access.after(applications.issue_by_staff(application_id))


def confirm_by_code(application_id, code, effective_at):
    return portal_access.after(applications.confirm_by_code(application_id, code, effective_at))


def confirm_by_account(application_id, customer_id, effective_at):
    return portal_access.after(applications.confirm_by_account(application_id, customer_id, effective_at))
