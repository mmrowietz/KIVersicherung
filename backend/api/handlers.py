"""Behandlungen der freigegebenen Routen. Jede erhält die Anfrage und liefert ein JSON-Objekt oder eine Datei."""
from dataclasses import dataclass
from datetime import date, timedelta
from urllib.parse import unquote

from .. import project_status
from ..auth import service as auth
from ..automation.store import history
from ..database import ai_store, analysis_store, annuity_store, applications, claim_analysis_store, clock, cross_test_store, disclosure_store, experiment_store, expert_store, health_store, injury_store, large_loss_store, personnel_store, explorer, governance_store, incident_store, it_store, legal_store, market_store, measurement_store, oversight_store, report_store, worklist_store, privacy_record_store, recourse_store, product_approval_store
from ..database.bank_store import UnknownEntry
from ..database.calculation_history import record_calculation
from ..database.sanctions_store import UnknownHit
from ..database.specifications.catalog import specification_catalog
from ..database.store import open_store
from ..jobs import case_sets, claim_analysis, cross_test, erasure, legal_agent, legal_daily, legal_opinions, market_fetch, market_register, measurements, model_choices, readings, rulesets, waiting
from ..jobs.models import external, own_server
from ..modules.ai.contract import ModelSettings
from ..modules.ai.cross_test import CASES, FAULTY, SAMPLE_MINIMUM, SAMPLE_SHARE
from ..modules.ai.register import APPLICATIONS, DATA_CLASSES, PATHS, PATHS_CHECKED, SWITCHES
from ..modules.ai.rules import HIGHEST_LIMIT, LONGEST_RELEASE, PATH_STATES
from ..modules.billing import dunning, payments
from ..modules.billing import service as billing
from ..modules.catalog import module_catalog
from ..modules.claims.repository import UnknownClaim
from ..modules.customers import identity as customer_identity
from ..modules.customers.conversations import UnknownConversation
from ..modules.disputes.journal import UnknownDispute
from ..modules.disputes.proceedings import UnknownProceeding
from ..modules.disputes.recoveries import UnknownRecovery
from ..modules.customers import repository as customer_repository
from ..modules.documents import file_checks, pdf
from ..modules.documents.attachments import DamagedFile, UnknownFile
from ..modules.documents import service as documents
from ..modules.market import comparison as market_comparison
from ..modules.market import page_text
from ..modules.market.lines import LINES as MARKET_LINES
from ..modules.market.providers import FOUND as MARKET_FOUND
from ..modules.market.register_file import ACCESS as MARKET_ACCESS
from ..modules.market.topics import TOPICS as MARKET_TOPICS
from ..modules.oversight.register import AGENT
from ..modules.policies import holders
from ..modules.products.age import with_age
from ..modules.law_compliance_reporting.legal import classifications, generated_cases, interpretations, position_repository, positions, reviews, updates
from ..modules.law_compliance_reporting.legal.register import POSITION_SOURCES, SOURCES
from ..modules.law_compliance_reporting.assessment import RULES, RULESET_ID, assess as run_assessment
from ..modules.products.catalog import version_rules
from ..modules.products.demo_tariff import calculate_demo
from ..modules.governance.register import OWN_FLOW
from ..modules.products.presentation import product_catalog, product_details as details_of
from ..processes import opinions, review_subjects, staff_reviews, termination_reviews
from ..processes.catalog import process_catalog
from ..processes.event_catalog import event_catalog
from ..processes.policy_issuance import service as issuance


@dataclass
class Request:
    params: list
    query: dict
    body: object = None
    user: dict | None = None
    viewer: str | None = None  # Kunde im Kundenbereich. Er sieht nur Unterlagen aus seiner Zeit.
    session: str | None = None  # Kennung der Sitzung im Kundenbereich, an ihr hängt der zweite Faktor.

    def first(self, name, default=None):
        return self.query.get(name, [default])[0]

    def data(self, message):
        if not isinstance(self.body, dict):
            raise ValueError(message)
        return self.body


@dataclass(frozen=True)
class Download:
    content: bytes
    media_type: str
    name: str  # Nur Buchstaben, Ziffern, Punkt und Bindestrich


@dataclass(frozen=True)
class Upload:
    name: str
    content: bytes


class NotFound(Exception):
    pass


class Forbidden(Exception):
    """Angemeldet, aber ohne die nötige Rolle."""


class Unavailable(Exception):
    pass


def health(request):
    return {"status": "ok", "service": "KIVersicherung"}


def public_catalog(request):
    return {"lines": product_catalog(public=True, on_sale=product_approval_store.on_sale("public"))}


def full_catalog(request):
    return {"lines": product_catalog(on_sale=product_approval_store.on_sale())}


def product_details(request):
    try:
        return {"product": details_of(*request.params)}
    except ValueError as error:
        raise NotFound(str(error)) from None


def product_versions(request):
    return {"versions": version_rules()}


def quote(request):
    return issuance.quote(request.body, "public")


def demo_premium(request):
    inputs = with_age(request.body, clock.today())
    report = calculate_demo(inputs)
    product_approval_store.require_on_sale(report["product"], report["version"])
    report["calculation_id"] = record_calculation(inputs, report)
    return report


def application(request):
    return issuance.submit(request.body)


def public_application(request):
    """Die Antwort verrät weder Kundendatensätze noch das Ergebnis der Identitätsprüfung."""
    return _received(issuance.submit(request.body, "public"))


RECEIVED = ("Ihr Antrag ist eingegangen. Das Ergebnis senden wir per Post. Für Bestandskunden kann ein Nachweis nötig sein: Sie erhalten dann "
            "einen Code an die Anschrift, die wir gespeichert haben, und geben ihn unter „Antrag bestätigen“ ein. Mit Kundenkonto "
            "ordnen Sie den Antrag stattdessen im Kundenportal unter „Meine Daten“ zu.")


def confirm_application(request):
    """Auch nach einem gültigen Code nennt die öffentliche Antwort kein Ergebnis."""
    payload = _fields(request, ("code",), ("effective_at",))
    result = issuance.confirm_by_code(request.params[0], payload["code"], payload.get("effective_at"))
    if result["status"] == "confirm_start":
        return result
    return {"status": "received", "message": "Vielen Dank, Ihre Bestätigung ist gespeichert. Das Ergebnis senden wir per Post."}


def confirm_own_application(request):
    result = issuance.confirm_by_account(request.params[0], request.viewer, _fields(request, (), ("effective_at",)).get("effective_at"))
    return {key: value for key, value in result.items() if key not in ("customer_id", "application_id")}


def application_letters(request):
    return {"letters": applications.application_letters(request.params[0])}


def _received(created):
    return {"reference": created["id"], "status": "received",
            **{key: created["quote"][key] for key in ("premium", "currency", "period")},
            "message": RECEIVED}


def _offer_terms(offer):
    """Öffentliche Sicht. Nach Annahme oder Ablauf nennt sie keine Angaben mehr, das Geburtsdatum nie."""
    shown = {"reference": offer["id"], "status": offer["status"], "status_label": offer["status_label"]}
    if offer["status"] != "open":
        return shown
    return {**shown, **{key: offer[key] for key in ("effective_at", "valid_until", "payment_frequency")},
            **{key: offer["inputs"][key] for key in ("postal_code", "age", "family", "children")},
            **{key: offer["quote"][key] for key in ("product", "version", "premium", "currency", "period", "contents")}}


def _known_offer(action, *args):
    try:
        return action(*args)
    except applications.UnknownOffer as error:
        raise NotFound(str(error)) from None


def _accept_offer(request, channel):
    payload = _fields(request, ("customer",), ("existing_customer", "consents"))
    return _known_offer(issuance.accept_offer, request.params[0], payload["customer"], payload.get("existing_customer", False), channel,
                        payload.get("consents"))


def application_information(request):
    return issuance.information(request.body, "public")


def offer_information(request):
    _fields(request, ())
    return _known_offer(issuance.offer_information, request.params[0])


def public_offer(request):
    return _offer_terms(issuance.offer(request.body, "public"))


def public_offer_details(request):
    return _offer_terms(_known_offer(applications.get_offer, request.params[0]))


def accept_public_offer(request):
    return _received(_accept_offer(request, "public"))


def offers(request):
    return applications.list_offers()


def offer(request):
    return issuance.offer(request.body, "internal", request.user["username"])


def accept_offer(request):
    return _accept_offer(request, "internal")


def request_access_code(request):
    payload = _fields(request, ("contract_number", "last_name"))
    return applications.request_code(payload["contract_number"], payload["last_name"])


def activate_access(request):
    payload = _fields(request, ("contract_number", "code"), ("username", "password"))
    return applications.activate(payload["contract_number"], payload["code"], payload.get("username"), payload.get("password"))


def link_contract(request):
    payload = _fields(request, ("contract_number", "code"))
    return applications.link_contract(request.viewer, payload["contract_number"], payload["code"])


def _wanted(request, *more):
    return _fields(request, ("enabled", *more))


def own_mail_settings(request):
    return {"mail": applications.mail_settings(request.viewer)}


def change_own_mail_settings(request):
    return {"mail": applications.change_mail_settings(request.viewer, **_wanted(request), actor=request.user["username"])}


def request_mail_code(request):
    _fields(request, ())
    return {"mail": applications.request_mail_code(request.viewer, request.user["username"])}


def confirm_mail_address(request):
    return {"mail": applications.confirm_mail_address(request.viewer, _fields(request, ("code",))["code"], request.user["username"])}


def record_mail_return(request):
    return {"mail": applications.record_mail_return(_fields(request, ("mail_id",))["mail_id"], request.user["username"], customer_id=request.params[0])}


def customer_mail_settings(request):
    return {"mail": applications.mail_settings(request.params[0], internal=True)}


def change_customer_mail_settings(request):
    return {"mail": applications.change_mail_settings(request.params[0], **_wanted(request, "reason"), actor=request.user["username"], internal=True)}


def own_instant_decision(request):
    return {"consent": applications.instant_decision(request.viewer)}


def change_own_instant_decision(request):
    return {"consent": applications.change_instant_decision(request.viewer, **_fields(request, ("granted",), ("notice_version",)), actor=request.user["username"])}


def change_claim_instant_decision(request):
    return _claim(applications.change_claim_instant_decision, request.params[0], **_fields(request, ("granted",), ("notice_version",)),
                  actor=request.user["username"], customer_id=request.viewer)


def customer_instant_decision(request):
    return {"consent": applications.instant_decision(request.params[0], internal=True)}


def withdraw_instant_decision(request):
    return {"consent": applications.withdraw_instant_decision(request.params[0], _fields(request, ("reason",))["reason"], request.user["username"])}


def customer_portal_access(request):
    return applications.access_overview(request.params[0])


def applications_(request):
    return {"applications": applications.list_applications()}


def issue(request):
    return issuance.issue(request.params[0])


def revoke(request):
    return applications.revoke_application(request.params[0],
                                           request.data("Ein Widerrufsobjekt wird benötigt.").get("reason"),
                                           actor=request.user["username"])


def public_withdrawal(request):
    return applications.declare_withdrawal(request.body)


def supplement_withdrawal(request):
    try:
        return applications.supplement_withdrawal(request.params[0], request.body)
    except applications.UnknownDeclaration as error:
        raise NotFound(str(error)) from None


def withdrawals(request):
    return applications.list_withdrawals()


def policy_withdrawal(request):
    _versions(request.params[0])
    return {"withdrawal": applications.policy_withdrawal(request.params[0], request.viewer)}


def withdraw_contract(request):
    if request.body != {}:
        raise ValueError("Der Widerruf benötigt keine weiteren Angaben.")
    return {"withdrawal": applications.withdraw_own_contract(request.params[0], request.viewer, request.user["username"])}


def name_refund_account(request):
    payload = _payload(request, ("account_holder", "iban"))
    return {"refund": _announced(request, "bank_account", lambda: applications.name_refund_account(
        request.params[0], request.viewer, payload["account_holder"], payload["iban"], request.user["username"]))}


def assign(request):
    payload = request.data("Ein Kundenobjekt wird benötigt.")
    if set(payload) - {"customer"}:
        raise ValueError("Kunden-ID und Begründung werden bei der Zuordnung nicht vorgegeben.")
    return applications.assign_legacy(request.params[0], payload.get("customer"))


def identity(request):
    return applications.identity_details(request.params[0])


def resolve_identity(request):
    payload = request.data("Eine Identitätsentscheidung wird benötigt.")
    if set(payload) - {"candidate_index", "create_new"}:
        raise ValueError("Bitte nur einen vorgeschlagenen Kandidaten oder die Neuanlage auswählen.")
    return issuance.resolve_identity(request.params[0], payload.get("candidate_index"), payload.get("create_new", False))


def decisions(request):
    return {"decisions": applications.decision_history(request.params[0])}


def calculations(request):
    return {"calculations": applications.calculation_history(request.params[0])}


def terminations(request):
    return {"terminations": applications.termination_history(request.params[0])}


def policies(request):
    return {"policies": applications.list_policies(request.first("customer_id"), request.first("effective_at"))}


def own_policies(request):
    return {"policies": applications.list_policies(request.user["customer_id"], request.first("effective_at"))}


def _versions(policy_id):
    versions = applications.policy_history(policy_id)
    if not versions:
        raise NotFound("Police nicht gefunden.")
    return versions


def policy_history(request):
    _versions(request.params[0])
    return {"versions": applications.policy_history(request.params[0], customer_id=request.viewer)}


def policy_intervals(request):
    _versions(request.params[0])
    return {"intervals": applications.policy_intervals(request.params[0], customer_id=request.viewer)}


def policy_changes(request):
    _versions(request.params[0])
    return applications.policy_changes(request.params[0], customer_id=request.viewer)


def policy_at(request):
    _versions(request.params[0])
    return {"policy": applications.policy_at(request.params[0], request.first("effective_at"),
                                             request.first("known_at"), customer_id=request.viewer)}


def _own_records(request, load):
    with open_store() as db:
        return [row for row in load(db, request.params[0])
                if request.viewer is None or holders.same(db, row["customer_id"], request.viewer)]


def policy_invoices(request):
    _versions(request.params[0])
    return {"invoices": _own_records(request, billing.list_invoices)}


def policy_account(request):
    _versions(request.params[0])
    return {"account": applications.policy_account(request.params[0], customer_id=request.first("customer_id"))}


def policy_own_account(request):
    current = applications.policy_account(request.params[0], customer_id=request.viewer)
    del current["parties"]  # Andere Versicherungsnehmer des Vertrags bleiben verborgen.
    return {"account": dict(payments.customer_view(current), dunning=dunning.customer_view(current["dunning"]))}


def _payload(request, required, optional=()):
    payload = request.data("Angaben zum Vorgang werden benötigt.")
    if not set(required) <= set(payload) <= {*required, *optional}:
        raise ValueError("Die Angaben sind unvollständig oder enthalten unbekannte Angaben.")
    _versions(request.params[0])
    return payload


def record_payment(request):
    payload = _payload(request, ("amount", "effective_at"), ("invoice_id", "reference", "customer_id"))
    return {"payment": applications.record_payment(
        request.params[0], payload["amount"], payload["effective_at"], request.user["username"],
        payload.get("invoice_id"), payload.get("reference"), customer_id=payload.get("customer_id"))}


def record_payout(request):
    payload = _payload(request, ("amount", "effective_at", "reason"), ("customer_id",))
    return {"payment": applications.record_payout(
        request.params[0], payload["amount"], payload["effective_at"], request.user["username"], payload["reason"],
        customer_id=payload.get("customer_id"))}


def change_holder(request):
    payload = _payload(request, ("effective_at", "family", "children", "reason"),
                       ("customer_id", "customer", "create_new", "birth_date"))
    return {"holder": applications.change_holder(
        request.params[0], payload.pop("effective_at"), actor=request.user["username"], **payload)}


def policy_holders(request):
    _versions(request.params[0])
    return applications.policy_holders(request.params[0])


def reverse_payment(request):
    payload = _payload(request, ("kind", "effective_at", "reason"))
    return {"payment": applications.reverse_payment(
        request.params[0], request.params[1], payload["kind"], payload["effective_at"], request.user["username"],
        payload["reason"])}


def change_payment_frequency(request):
    payload = _payload(request, ("frequency",), ("reason",))
    return applications.change_payment_frequency(request.params[0], payload["frequency"], request.user["username"],
                                                 payload.get("reason"))


def request_payment_deferral(request):
    payload = _payload(request, ("until",))
    return {"deferral": applications.request_payment_deferral(request.params[0], payload["until"], request.user["username"],
                                                              customer_id=request.user["customer_id"])}


def grant_mandate(request):
    payload = _payload(request, ("account_holder", "iban"))
    return {"mandate": _announced(request, "bank_account", lambda: applications.grant_mandate(
        request.params[0], payload["account_holder"], payload["iban"], request.user["username"]))}


def revoke_mandate(request):
    payload = _payload(request, (), ("reason",))
    return {"mandate": applications.revoke_mandate(request.params[0], request.user["username"], payload.get("reason"))}


def place_dunning_hold(request):
    payload = _payload(request, ("reason",), ("last_day",))
    return {"hold": applications.place_dunning_hold(
        request.params[0], payload["reason"], request.user["username"], payload.get("last_day"))}


def release_dunning_hold(request):
    payload = _payload(request, ("reason",))
    return {"hold": applications.release_dunning_hold(
        request.params[0], payload["reason"], request.user["username"])}


def _visible_documents(request):
    _versions(request.params[0])
    return [d for d in _own_records(request, documents.list_documents)
            if request.viewer is None or d["kind"] not in documents.INTERNAL_KINDS]


def policy_documents(request):
    found, states = _visible_documents(request), applications.document_deliveries(request.params[0])
    if request.viewer is not None:
        applications.open_documents(request.params[0], {d["id"] for d in found})
    return {"documents": [dict(d, delivery=_delivery(states.get(d["id"]), request.viewer)) for d in found]}


def _delivery(state, viewer):
    """Kunden sehen nur eine erfolgte Zustellung, keine internen Zwischenstände."""
    if state is None or viewer is None:
        return state
    return {key: state[key] for key in ("channel_label", "delivered_on")} if state["state"] == "delivered" else None


def event_reviews(request):
    return applications.list_reviews()


def close_event_review(request):
    review_id = _number(request, "Eintrag der Prüfliste nicht gefunden.")
    try:
        return applications.close_review(review_id, _fields(request, ("reason",))["reason"], request.user["username"])
    except applications.UnknownReview as error:
        raise NotFound(str(error)) from None


def deliveries(request):
    return applications.list_deliveries()


def _decide_delivery(request, decide):
    delivery_id = _number(request, "Versandauftrag nicht gefunden.")
    try:
        return decide(delivery_id, _fields(request, ("reason",))["reason"], request.user["username"])
    except applications.UnknownDelivery as error:
        raise NotFound(str(error)) from None


def retry_delivery(request):
    return _decide_delivery(request, applications.retry_delivery)


def close_delivery(request):
    return _decide_delivery(request, applications.close_delivery)


def policy_document_pdf(request):
    document = next((d for d in _visible_documents(request) if d["id"] == request.params[1]), None)
    if document is None:
        raise NotFound("Dokument nicht gefunden.")
    try:
        download = Download(pdf.render(document), "application/pdf", pdf.file_name(document))
    except pdf.PdfUnavailable as error:
        raise Unavailable(str(error)) from None
    if request.viewer is not None:
        applications.open_documents(request.params[0], {document["id"]})
    return download


def cancel(request):
    payload = request.data("Ein Stornoobjekt wird benötigt.")
    return applications.cancel(request.params[0], payload.get("effective_at"), reason=payload.get("reason"),
                               customer_id=request.viewer)


def change_policy(request):
    payload = request.data("Eine Vertragsänderung wird benötigt.")
    return applications.change_policy(request.params[0], payload.get("changes"), payload.get("effective_at"),
                                      payload.get("reason"), customer_id=request.viewer)


def policy_conditions(request):
    _versions(request.params[0])
    return {"conditions": applications.policy_conditions(request.params[0], request.first("effective_at"), customer_id=request.viewer)}


def policy_tariff(request):
    _versions(request.params[0])
    return {"tariff": applications.tariff_options(request.params[0], request.first("effective_at"), customer_id=request.viewer)}


def change_tariff(request):
    payload = _payload(request, ("version", "effective_at", "expected_premium"), ("reason",))
    return {"tariff": applications.change_tariff(
        request.params[0], payload["version"], payload["effective_at"], payload["expected_premium"],
        request.user["username"], payload.get("reason"), customer_id=request.viewer)}


def cancel_after_increase(request):
    _fields(request, ())
    return applications.cancel_after_increase(request.params[0], customer_id=request.viewer)


def cancel_after_claim(request):
    return applications.cancel_after_claim(request.params[0], _fields(request, ("effective_at",))["effective_at"],
                                           customer_id=request.viewer, actor=request.user["username"])


def policy_disclosure(request):
    return disclosure_store.own_cases(request.params[0], request.viewer)


def cancel_after_disclosure(request):
    _fields(request, ())
    return disclosure_store.terminate_after_adjustment(request.params[0], request.user["username"], customer_id=request.viewer)


def report_risk_end(request):
    values = _fields(request, ("kind", "facts"))
    return {"report": disclosure_store.report_risk_end(request.params[0], values["kind"], values["facts"], request.user["username"], customer_id=request.viewer)}


def _injury(action, *values):
    """Unbekanntes meldet 404, eine verweigerte Gesundheitsakte 403."""
    try:
        return action(*values)
    except (UnknownClaim, annuity_store.UnknownAnnuity, expert_store.UnknownExpert, health_store.UnknownCase) as error:
        raise NotFound(str(error)) from None
    except health_store.Refused as error:
        raise Forbidden(str(error)) from None


def injuries(request):
    roles = set(request.user["roles"])
    return injury_store.overview(request.user["username"], bool(roles & {"management", "audit", "legal"})) | {"can_decide": _leads(request), "user": request.user["username"]}


def injury_claim(request):
    return {"claim": _injury(injury_store.of_claim, request.params[0], request.user["username"]), "can_decide": _leads(request), "user": request.user["username"]}


def _injury_claim(request, action, *values):
    _injury(action, request.params[0], *values)
    return injury_claim(request)


def admit_health_staff(request):
    _require_management(request)
    values = _fields(request, ("person", "outcome", "reason"))
    health_store.admit(values["person"], values["outcome"], values["reason"], request.user["username"], injury_store.suitable())
    return injuries(request)


def admit_expert(request):
    _require_management(request)
    values = _fields(request, ("name", "field", "contact", "iban", "qualification", "independence", "privacy"))
    expert_store.admit(**values, actor=request.user["username"])
    return injuries(request)


def end_expert(request):
    _require_management(request)
    _injury(expert_store.end, _number(request, "Sachverständige Stelle nicht gefunden."), _fields(request, ("reason",))["reason"], request.user["username"])
    return injuries(request)


def submit_large_loss(request):
    values = _fields(request, ("up_to", "reason"))
    return _injury_claim(request, large_loss_store.submit, values["up_to"], values["reason"], request.user["username"])


def propose_annuity(request):
    names = ("position", "recipient_name", "iban", "monthly", "starts_on", "ends_on", "reason")
    values = _fields(request, names)
    return _injury_claim(request, annuity_store.propose, *(values[name] for name in names), request.user["username"])


def _annuity(request, action, *values):
    item = _injury(action, _number(request, "Rente nicht gefunden."), *values)
    return {"claim_id": item["claim_id"]}


def change_annuity(request):
    names = ("kind", "reason", "monthly", "iban", "starts_on", "ends_on")
    values = _fields(request, names)
    return _annuity(request, lambda number: annuity_store.change(number, values["kind"], values["reason"], request.user["username"], *(values[name] for name in names[2:])))


def confirm_annuity_reserve(request):
    values = _fields(request, ("amount", "note"))
    return _annuity(request, annuity_store.confirm_reserve, values["amount"], values["note"], request.user["username"])


def decide_annuity(request):
    values = _fields(request, ("decision_id", "outcome", "reason"))
    return _annuity(request, annuity_store.decide, values["decision_id"], values["outcome"], values["reason"], request.user["username"])


def review_annuity(request):
    values = _fields(request, ("alive_on", "outcome", "reason", "next_on"))
    return _annuity(request, annuity_store.review, values["alive_on"], values["outcome"], values["reason"], values["next_on"], request.user["username"])


_COMMISSION = ("field", "questions", "facts", "fee", "due_on", "documents")


def preview_commission(request):
    values = _fields(request, ("position", *_COMMISSION))
    return _injury(expert_store.preview, request.params[0], values["position"], {name: values[name] for name in _COMMISSION}, request.user["username"])


def commission_expert(request):
    values = _fields(request, ("position", *_COMMISSION, "sha256"))
    return _injury_claim(request, expert_store.commission, values["position"], {name: values[name] for name in _COMMISSION}, values["sha256"], request.user["username"])


def record_expert_result(request):
    values = _fields(request, ("outcome", "finding", "summary"))
    return {"claim_id": _injury(expert_store.record_result, _number(request, "Auftrag nicht gefunden."), values["outcome"], values["finding"], values["summary"], request.user["username"])}


def record_expert_invoice(request):
    values = _fields(request, ("number", "amount"))
    return {"claim_id": _injury(expert_store.record_invoice, _number(request, "Auftrag nicht gefunden."), values["number"], values["amount"], request.user["username"])}


def _position(request):
    value = request.params[1]
    if not value.isascii() or not value.isdigit() or len(value) > 4:
        raise ValueError("Gesundheitsakte nicht gefunden.")
    return int(value)


def health_file(request):
    """Nur Zuständige. Jeder Aufruf steht im Protokoll."""
    return {"file": _injury(health_store.read, request.params[0], _position(request), request.user["username"])}


def _health(request, action, *values):
    _injury(action, request.params[0], _position(request), *values, request.user["username"])
    return {"claim_id": request.params[0]}


def open_health_case(request):
    _fields(request, ())
    return _health(request, health_store.open_case)


def add_health_entry(request):
    values = _fields(request, ("kind", "content"))
    return _health(request, health_store.add_entry, values["kind"], values["content"])


def add_health_consent(request):
    names = ("scope", "source", "informed_on", "given_on")
    values = _fields(request, names)
    return _health(request, health_store.add_consent, *(values[name] for name in names))


def withdraw_health_consent(request):
    values = _fields(request, ("consent_id", "reason"))
    return _health(request, health_store.withdraw_consent, values["consent_id"], values["reason"])


def change_health_members(request):
    """Die Geschäftsleitung kann Zuständige eintragen, ohne selbst zuständig zu sein. Lesen kann sie dadurch nichts."""
    values, actor = _fields(request, ("person", "outcome", "reason")), request.user["username"]
    _injury(lambda: health_store.set_member(request.params[0], _position(request), values["person"], values["outcome"], values["reason"], actor, management=_leads(request)))
    return {"claim_id": request.params[0]}


def attach_health_document(request):
    """Der letzte Teil des Pfads nennt die Einwilligung, ``0`` steht für eine Unterlage der verletzten Person selbst."""
    consent = request.params[2]
    if not consent.isascii() or not consent.isdigit() or len(consent) > 18:
        raise ValueError("Diese Einwilligung gibt es nicht.")
    return _health(request, health_store.add_document, int(consent) or None, request.body.name, request.body.content)


def health_document(request):
    return Download(*_injury(health_store.download, request.params[0], _position(request), request.params[2], request.user["username"]))


def _disclosure(action, request, *values, **options):
    try:
        return action(_number(request, "Fall nicht gefunden."), *values, **options)
    except disclosure_store.UnknownCase as error:
        raise NotFound(str(error)) from None


def answer_disclosure(request):
    values = _fields(request, ("position", "content"))
    return {"case": _disclosure(disclosure_store.answer, request, values["position"], values["content"], request.user["username"], customer_id=request.user["customer_id"])}


def disclosure_cases(request):
    return disclosure_store.overview()


def open_disclosure_case(request):
    values = _fields(request, ("policy_id", "case"))
    return {"case": disclosure_store.open_case(values["policy_id"], values["case"], request.user["username"])}


def disclosure_case(request):
    return {"case": _disclosure(disclosure_store.details, request)}


def record_disclosure_answer(request):
    values = _fields(request, ("position", "content"))
    return {"case": _disclosure(disclosure_store.answer, request, values["position"], values["content"], request.user["username"])}


def decide_disclosure_case(request):
    values = _fields(request, ("fault", "measure", "reason"))
    return {"case": _disclosure(disclosure_store.decide, request, values["fault"], values["measure"], values["reason"], request.user["username"])}


def sign_disclosure_letter(request):
    return {"case": _disclosure(disclosure_store.sign, request, _fields(request, ("sha256",))["sha256"], request.user["username"])}


def premium_adjustments(request):
    return {"adjustments": applications.list_adjustments(), "can_approve": _leads(request)}


def preview_adjustment(request):
    payload = _fields(request, ("product", "version", "percent", "effective_from", "reason"))
    return {"adjustment": applications.preview_adjustment(**payload, actor=request.user["username"])}


def _adjustment_id(request):
    return _number(request, "Beitragsanpassung nicht gefunden.")


def adjustment_details(request):
    return {"adjustment": applications.adjustment_details(_adjustment_id(request))}


def _leads(request):
    return "management" in request.user["roles"]


def _require_management(request):
    if not _leads(request):
        raise Forbidden("Das ist der Geschäftsleitung vorbehalten.")


def approve_adjustment(request):
    _require_management(request)
    _fields(request, ())
    return {"adjustment": applications.approve_adjustment(_adjustment_id(request), request.user["username"])}


def reject_adjustment(request):
    return {"adjustment": applications.reject_adjustment(
        _adjustment_id(request), _fields(request, ("reason",))["reason"], request.user["username"])}


def _released_opinions():
    return {item["code"] for item in _opinions()["opinions"] if item["state"]["id"] == "released"}


def _agent_model():
    """Modell des KI-Agenten und Anfragen ohne Antwort in den letzten 30 Tagen."""
    found, since = legal_agent.status(), clock.day_start((date.fromisoformat(clock.today()) - timedelta(days=30)).isoformat())
    return {"model": found["model"], "hint": found["hint"], "failures": ai_store.failures(tuple(legal_agent.APPLICATIONS.values()), since)}


def oversight(request):
    found = oversight_store.overview(rulesets.current())
    held = waiting.counts([item["code"] for item in found["processes"] if item["state"] != "running"])
    for item in found["processes"]:
        responsible = [person["name"] for person in (item["owner"] or {}).values()]
        item["waiting"] = held.get(item["code"])
        item["ai"] = _agent_model() if item["code"] == AGENT else None
        item["can_control"] = _leads(request) or request.user["username"] in responsible
    return found | {"can_assign": _leads(request)}


def _oversee(action, *values):
    try:
        return action(*values)
    except oversight_store.UnknownProcess as error:
        raise NotFound(str(error)) from None
    except oversight_store.NotResponsible as error:
        raise Forbidden(str(error)) from None


def assign_process_owner(request):
    _require_management(request)
    values = _fields(request, ("owner", "deputy"))
    return {"process": _oversee(oversight_store.assign_owner, request.params[0], values["owner"], values["deputy"], request.user["username"])}


def _switch_process(request, state):
    reason = _fields(request, ("reason",))["reason"]
    return {"process": _oversee(oversight_store.switch, request.params[0], state, reason, request.user["username"], _leads(request), rulesets.current())}


def pause_process(request):
    return _switch_process(request, "paused")


def resume_process(request):
    return _switch_process(request, "running")


def release_process_rules(request):
    values = _fields(request, ("ruleset", "test"), ("impact",))
    return {"process": _oversee(oversight_store.release_rules, request.params[0], values["ruleset"], values["test"], values.get("impact"),
                                request.user["username"], _leads(request), rulesets.current(), _released_opinions())}


def review_process_sample(request):
    values = _fields(request, ("outcome",), ("note",))
    return {"sample": _oversee(oversight_store.review_sample, _number(request, "Stichprobe nicht gefunden."), values["outcome"], values.get("note"), request.user["username"])}


def _governance(action, *values):
    try:
        return action(*values)
    except governance_store.UnknownResolution as error:
        raise NotFound(str(error)) from None


def _resolution_id(request):
    return _number(request, "Beschluss nicht gefunden.")


def governance(request):
    return governance_store.overview() | {"can_decide": _leads(request)}


def propose_resolution(request):
    payload = request.data("Angaben zum Beschluss werden benötigt.")
    if payload.get("kind") in OWN_FLOW:
        raise ValueError("Für diese Entscheidung gibt es einen eigenen Ablauf.")
    return {"resolution": governance_store.propose(payload, request.user["username"])}


def vote_resolution(request):
    _require_management(request)
    values = _fields(request, ("outcome",), ("reason",))
    return {"resolution": _governance(governance_store.vote, _resolution_id(request), values["outcome"], values.get("reason"), request.user["username"])}


def notify_resolution(request):
    values = _fields(request, ("submitted_on",), ("reference",))
    return {"resolution": _governance(governance_store.notify, _resolution_id(request), values["submitted_on"], values.get("reference"), request.user["username"])}


def _incident(action, request, *values):
    try:
        return {"incident": action(_number(request, "Vorfall nicht gefunden."), *values)}
    except incident_store.UnknownIncident as error:
        raise NotFound(str(error)) from None


def it_operations(request):
    return it_store.overview()


def assess_provider(request):
    return {"provider": it_store.record_provider(request.data("Angaben zum Dienstleister werden benötigt."), request.user["username"])}


def data_protection(request):
    return privacy_record_store.overview(request.user["username"])


def save_privacy_document(request):
    return {"document": privacy_record_store.save(request.data("Angaben zum Nachweis werden benötigt."), request.user["username"])}


def advise_privacy_document(request):
    values = _fields(request, ("text",), ())
    return {"document": privacy_record_store.advise(_number(request, "Dokument nicht gefunden."), values["text"], request.user["username"])}


def submit_privacy_document(request):
    return {"resolution": privacy_record_store.submit(_number(request, "Dokument nicht gefunden."), request.user["username"])}


def product_approvals(request):
    return product_approval_store.overview(request.user["username"]) | {"can_stop": _leads(request)}


def save_product_dossier(request):
    return {"dossier": product_approval_store.save(request.data("Angaben zum Produkt werden benötigt."), request.user["username"])}


def _dossier(action, request, *values):
    try:
        return action(_number(request, "Unterlagen nicht gefunden."), *values, request.user["username"])
    except product_approval_store.UnknownDossier as error:
        raise NotFound(str(error)) from None


def give_product_opinion(request):
    values = _fields(request, ("outcome", "text"))
    return {"dossier": _dossier(product_approval_store.give_opinion, request, values["outcome"], values["text"])}


def submit_product_dossier(request):
    _fields(request, ())
    return {"resolution": _dossier(product_approval_store.submit, request)}


def stop_product_sale(request):
    _require_management(request)
    values = _fields(request, ("product", "version", "reason"))
    return {"version": product_approval_store.stop(values["product"], values["version"], values["reason"], request.user["username"])}


def incidents(request):
    return incident_store.overview()


def incident_details(request):
    return _incident(incident_store.details, request)


def report_incident(request):
    values = _fields(request, ("title", "description", "known_at"), ("occurred_at",))
    return {"incident": incident_store.report(values["title"], values["description"], values["known_at"], values.get("occurred_at"), request.user["username"])}


def assess_incident(request):
    values = _fields(request, ("criteria", "major", "risk", "reason"))
    return _incident(incident_store.assess, request, values["criteria"], values["major"], values["risk"], values["reason"], request.user["username"])


def add_incident_measure(request):
    return _incident(incident_store.add_measure, request, _fields(request, ("text",))["text"], request.user["username"])


def submit_incident_report(request):
    values = _fields(request, ("report", "submitted_at", "content"), ("reference", "late_reason"))
    return _incident(incident_store.submit, request, values["report"], values["submitted_at"], values["content"], values.get("reference"), values.get("late_reason"),
                     request.user["username"])


def notify_incident_customers(request):
    values = _fields(request, ("recipients", "what", "consequences", "measures", "advice"))
    return _incident(incident_store.notify_customers, request, values.pop("recipients"), values, request.user["username"])


def waive_incident_notice(request):
    values = _fields(request, ("ground", "reason"))
    return _incident(incident_store.waive_notice, request, values["ground"], values["reason"], request.user["username"])


def close_incident(request):
    return _incident(incident_store.close, request, _fields(request, ("cause",))["cause"], request.user["username"])


def _report(action, *values):
    try:
        return action(*values)
    except report_store.UnknownReport as error:
        raise NotFound(str(error)) from None


def _report_id(request):
    return _number(request, "Bericht nicht gefunden.")


def reports(request):
    return report_store.overview() | {"can_decide": _leads(request)}


def report_details(request):
    return {"report": _report(report_store.details, _report_id(request)), "can_decide": _leads(request)}


def recheck_report(request):
    return {"check": _report(report_store.recheck, _report_id(request))}


def report_csv(request):
    name, content = _report(report_store.csv_file, _report_id(request))
    return Download(content, "text/csv; charset=utf-8", name)


def create_report(request):
    return {"report": report_store.create(_fields(request, ("quarter",))["quarter"], request.user["username"])}


def approve_report(request):
    _require_management(request)
    _fields(request, ())
    return {"report": _report(report_store.decide, _report_id(request), "approved", None, request.user["username"])}


def return_report(request):
    _require_management(request)
    return {"report": _report(report_store.decide, _report_id(request), "returned", _fields(request, ("reason",))["reason"], request.user["username"])}


def worklist(request):
    return worklist_store.overview() | {"can_assign": _leads(request)}


def assign_worklist_deputy(request):
    _require_management(request)
    values = _fields(request, ("deputy",))
    try:
        return worklist_store.assign_deputy(request.params[0], values["deputy"], request.user["username"]) | {"can_assign": True}
    except worklist_store.UnknownKind as error:
        raise NotFound(str(error)) from None


def _claim(load, *args, **options):
    """Fremde und unbekannte Schäden sind nicht unterscheidbar."""
    try:
        return {"claim": load(*args, **options)}
    except UnknownClaim as error:
        raise NotFound(str(error)) from None


def claims(request):
    return dict(applications.list_claims(request.first("search")), damage_kinds=applications.damage_kinds())


def own_claims(request):
    return {"claims": applications.own_claims(request.viewer), "damage_kinds": applications.damage_kinds()}


def report_claim(request):
    # Eine Einwilligung kann nur der Kunde selbst erteilen.
    own = () if request.viewer is None else ("instant_decision", "notice_version")
    details = _fields(request, ("policy_id", "occurred_on", "description", "items"), ("location", *own))
    choice = {name: details.pop(name) for name in own if name in details}
    return {"claim": applications.report_claim(details.pop("policy_id"), details, request.user["username"],
                                               customer_id=request.viewer, **choice)}


def claim_details(request):
    return _claim(applications.claim_details, request.params[0], customer_id=request.viewer)


def supplement_claim(request):
    return _claim(applications.supplement_claim, request.params[0], _fields(request, ("description",))["description"],
                  request.user["username"], customer_id=request.viewer)


def add_claim_item(request):
    return _claim(applications.add_claim_item, request.params[0], request.body, request.user["username"], customer_id=request.viewer)


def add_claim_note(request):
    return _claim(applications.add_claim_note, request.params[0], _fields(request, ("text",))["text"], request.user["username"])


def assign_claim(request):
    return _claim(applications.assign_claim, request.params[0], actor=request.user["username"],
                  **_fields(request, ("policy_id", "occurred_on", "reason"), ("damage_kinds",)))


def answer_claim_question(request):
    return _claim(applications.answer_claim_question, request.params[0], actor=request.user["username"], customer_id=request.viewer,
                  **_fields(request, ("position", "question", "answer"), ("text",)))


def complete_claim_dialogue(request):
    return _claim(applications.complete_claim_dialogue, request.params[0], actor=request.user["username"], customer_id=request.viewer,
                  **_fields(request, ("position",), ("text",)))


def confirm_claim_demand(request):
    return _claim(applications.confirm_claim_demand, request.params[0], request.data("Angaben zur Forderung werden benötigt."), request.user["username"], customer_id=request.viewer)


def review_claim_hint(request):
    return _claim(applications.review_claim_hint, *request.params[:2], actor=request.user["username"], **_fields(request, ("outcome", "reason"), ("hearing",)))


def report_own_claim_party(request):
    return _claim(recourse_store.report_party, request.params[0], request.data("Angaben zum Beteiligten werden benötigt."), request.user["username"], customer_id=request.viewer)


def report_claim_party(request):
    """``party_id`` nennt den Beteiligten, den diese Fassung berichtigt."""
    values = dict(request.data("Angaben zum Beteiligten werden benötigt."))
    party_id = values.pop("party_id", None)
    if party_id is not None and type(party_id) is not int:
        raise ValueError("Diesen Beteiligten gibt es nicht.")
    return _claim(recourse_store.report_party, request.params[0], values, request.user["username"], party_id=party_id)


def _recourse(request, action, *values):
    try:
        found = action(_number(request, "Rückgriff nicht gefunden."), *values)
    except recourse_store.UnknownCase as error:
        raise NotFound(str(error)) from None
    return {"case": found, "can_decide": _is_legal(request)}


def _require_recourse_lawyer(request):
    if not _is_legal(request):
        raise Forbidden("Über einen Rückgriff entscheidet die Rolle legal.")


def recourse_cases(request):
    return recourse_store.overview() | {"hints": applications.hint_quality(), "can_decide": _is_legal(request), "can_switch": _leads(request)}


def switch_claim_hint(request):
    _require_management(request)
    values = _fields(request, ("active", "reason"))
    applications.switch_hint(request.params[0], values["active"], values["reason"], request.user["username"])
    return recourse_cases(request)


def recourse_case(request):
    return _recourse(request, recourse_store.details)


def demand_recourse(request):
    _require_recourse_lawyer(request)
    values = _fields(request, ("share", "customer_first", "reason"))
    return _recourse(request, recourse_store.demand, values["share"], values["customer_first"], values["reason"], request.user["username"])


def drop_recourse(request):
    _require_recourse_lawyer(request)
    return _recourse(request, recourse_store.drop, _fields(request, ("reason",))["reason"], request.user["username"])


def answer_recourse(request):
    values = _fields(request, ("outcome", "content", "received_on"))
    return _recourse(request, recourse_store.answer, values["outcome"], values["content"], values["received_on"], request.user["username"])


def receive_recourse(request):
    """Einen Eingang hält jedes interne Konto fest, einen Verzicht nur die Rolle ``legal``."""
    values = _fields(request, ("kind", "amount", "reason"))
    if values["kind"] == "waiver":
        _require_recourse_lawyer(request)
    return _recourse(request, recourse_store.receive, values["kind"], values["amount"], values["reason"], request.user["username"])


def confirm_claim_coverage(request):
    return _claim(applications.confirm_claim_coverage, request.params[0], actor=request.user["username"],
                  **_fields(request, ("position", "assessment_id", "coverages", "reason")))


def claim_analysis_view(request):
    """Auswertung eines Schadens mit KI. Nur in der internen Steuerung."""
    try:
        return {"analysis": claim_analysis_store.view(request.params[0], request.user["username"]) | claim_analysis.status()}
    except UnknownClaim as error:
        raise NotFound(str(error)) from None


def start_claim_analysis(request):
    try:
        claim_analysis.start(request.params[0], _fields(request, ("invented",))["invented"], request.user["username"])
    except UnknownClaim as error:
        raise NotFound(str(error)) from None
    return claim_analysis_view(request)


def review_claim_analysis(request):
    values = _fields(request, ("finding_id", "outcome"), ("value", "reason"))
    try:
        claim_analysis_store.review(request.params[0], values["finding_id"], values["outcome"], values.get("value"), values.get("reason"), request.user["username"])
    except UnknownClaim as error:
        raise NotFound(str(error)) from None
    return claim_analysis_view(request)


def start_claim_review(request):
    _fields(request, ())
    return _claim(applications.start_claim_review, request.params[0], request.user["username"])


def decide_claim(request):
    return _claim(applications.decide_claim, request.params[0], actor=request.user["username"], **_fields(request, ("items", "preparation")))


def request_claim_advance(request):
    _fields(request, ())
    return _claim(applications.request_claim_advance, request.params[0], request.user["username"], customer_id=request.viewer)


def answer_claim_advance(request):
    return _claim(applications.answer_claim_advance, request.params[0], actor=request.user["username"],
                  **_fields(request, ("request_id", "outcome", "reason", "preparation"), ("items", "ground")))


def propose_claim_payment(request):
    return _claim(applications.propose_claim_payment, request.params[0], actor=request.user["username"],
                  **_fields(request, ("position", "decision_id", "recipient"), ("recipient_name",)))


def approve_claim_payment(request):
    _fields(request, ())
    return _claim(applications.approve_claim_payment, *request.params, request.user["username"])


def reject_claim_payment(request):
    return _claim(applications.reject_claim_payment, *request.params, _fields(request, ("reason",))["reason"], request.user["username"])


def record_claim_repayment(request):
    return _claim(applications.record_claim_repayment, request.params[0], actor=request.user["username"],
                  **_fields(request, ("position", "amount")))


def _conversation(load, *args, **options):
    """Fremde und unbekannte Anliegen sind nicht unterscheidbar."""
    try:
        return {"conversation": load(*args, **options)}
    except UnknownConversation as error:
        raise NotFound(str(error)) from None


def conversations(request):
    return applications.own_conversations(request.viewer) if request.viewer else applications.list_conversations()


def conversation_topics(request):
    return {"topics": applications.conversation_topics(request.params[0])}


def start_conversation(request):
    fields = ("topic", "subject", "content")
    details = _fields(request, fields if request.viewer else ("customer_id", *fields))
    return {"conversation": applications.start_conversation(request.viewer or details["customer_id"], *(details[name] for name in fields),
                                                            request.user["username"], by_customer=request.viewer is not None)}


def conversation_details(request):
    return _conversation(applications.conversation_details, request.params[0], customer_id=request.viewer)


def send_message(request):
    return _conversation(applications.send_message, request.params[0], _fields(request, ("content",))["content"],
                         request.user["username"], customer_id=request.viewer)


def read_conversation(request):
    _fields(request, ())
    return _conversation(applications.read_conversation, request.params[0], request.user["username"], request.viewer)


def note_conversation(request):
    return _conversation(applications.note_conversation, request.params[0], _fields(request, ("content",))["content"], request.user["username"])


def assign_conversation(request):
    return _conversation(applications.assign_conversation, request.params[0], _fields(request, ("assignee",))["assignee"], request.user["username"])


def close_conversation(request):
    return _conversation(applications.close_conversation, request.params[0], _fields(request, ("reason",))["reason"], request.user["username"])


def review_message(request):
    values = _fields(request, ("matters",), ("reason",))
    return _conversation(applications.review_message, request.params[0], values["matters"], values.get("reason"), request.user["username"])


def reading_status(request):
    """Ob eine KI gerade Nachrichten einordnen und Schreiben auslesen kann."""
    return {"readings": readings.status()}


def start_message_triage(request):
    invented = _fields(request, ("invented",))["invented"]
    _conversation(lambda number: readings.start("message-triage", number, invented, request.user["username"]), request.params[0])
    return conversation_details(request)


def _dispute(load, *args, **options):
    """Fremde und unbekannte Einsprüche sind nicht unterscheidbar."""
    try:
        return {"dispute": load(*args, **options)}
    except (UnknownDispute, UnknownProceeding, UnknownRecovery) as error:
        raise NotFound(str(error)) from None


# Wie und wann ein Schreiben einging, geben nur Mitarbeitende an. Im Portal zählt der Moment des Absendens.
_INTAKE = ("channel", "received_on")


def disputes(request):
    return applications.own_disputes(request.viewer) if request.viewer else applications.list_disputes()


def disputable_decisions(request):
    return applications.disputable_decisions(customer_id=request.params[0])


def disputable_application(request):
    return applications.disputable_decisions(application_id=request.params[0])


def file_dispute(request):
    details = _fields(request, ("decision", "content", *(() if request.viewer else _INTAKE)), () if request.viewer else ("customer_id", "application_id"))
    content, decision = details.pop("content"), details.pop("decision")
    if request.viewer:
        details = {"customer_id": request.viewer, "by_customer": True}
    return {"dispute": applications.file_dispute(decision, content, request.user["username"], **details)}


def dispute_details(request):
    return _dispute(applications.dispute_details, request.params[0], customer_id=request.viewer)


def supplement_dispute(request):
    details = _fields(request, ("content", *(() if request.viewer else _INTAKE)))
    return _dispute(applications.supplement_dispute, request.params[0], details.pop("content"), request.user["username"],
                    customer_id=request.viewer, **details)


def withdraw_dispute(request):
    return _dispute(applications.withdraw_dispute, request.params[0], request.user["username"], customer_id=request.viewer,
                    **_fields(request, () if request.viewer else _INTAKE))


def assign_dispute(request):
    return _dispute(applications.assign_dispute, request.params[0], _fields(request, ("assignee",))["assignee"], request.user["username"])


def question_dispute(request):
    return _dispute(applications.question_dispute, request.params[0], _fields(request, ("content",))["content"], request.user["username"])


def extend_dispute(request):
    details = _fields(request, ("due_on", "content"))
    return _dispute(applications.extend_dispute, request.params[0], details["due_on"], details["content"], request.user["username"])


def assess_dispute(request):
    return _dispute(applications.assess_dispute, request.params[0], _fields(request, ("assessment",))["assessment"], request.user["username"])


def decide_dispute(request):
    details = _fields(request, ("outcome", "content"), ("remedy", "agreed_on", "agreed_channel"))
    return _dispute(applications.decide_dispute, request.params[0], details.pop("outcome"), details.pop("content"), request.user["username"], **details)


def _file(run, *args, **options):
    """Eine Forderungssache nennt ihren Weg, eine Schadenakte Teilschäden, eine Einspruchsakte die bestrittene Entscheidung."""
    found = _dispute(run, *args, **options)["dispute"]
    return {"recovery" if "route" in found else "claim" if "items" in found else "dispute": found}


def _proceeding(run, request, required, optional=()):
    """Vorgang zu einem Verfahren. Die Antwort ist immer die ganze Akte des Einspruchs, Schadens oder der Forderungssache."""
    return _file(run, request.params[0], **_fields(request, required, optional), actor=request.user["username"])


def open_defence(request):
    return _claim(applications.open_defence, request.params[0], actor=request.user["username"], **_fields(
        request, ("body", "subject", "received_on", "claimant", "positions"), ("reference", "claimed_amount")))


def _bank_view(request, **more):
    return applications.bank_overview() | {"can_decide": _is_legal(request)} | more


def bank(request):
    return _bank_view(request)


def import_bank_statement(request):
    return _bank_view(request, result=applications.import_statement(request.body.content, request.user["username"]))


def _bank_change(run, request, required, *first):
    """Die Antwort ist immer der ganze Stand, damit die Seite nichts Veraltetes zeigt."""
    try:
        run(*first, **_fields(request, required), actor=request.user["username"])
    except (UnknownEntry, UnknownHit) as error:
        raise NotFound(str(error)) from None
    return _bank_view(request)


def assign_bank_entry(request):
    return _bank_change(applications.assign_entry, request, ("number", "reason"), _key(request))


def return_bank_entry(request):
    return _bank_change(applications.send_back, request, ("reason",), _key(request))


def explain_bank_entry(request):
    return _bank_change(applications.explain_entry, request, ("reason",), _key(request))


def clear_bank_deviation(request):
    return _bank_change(applications.clear_deviation, request, ("kind", "subject", "reason"))


def _require_sanctions_role(request):
    if not _is_legal(request):
        raise Forbidden("Treffer der Sanktionsprüfung klärt nur die Rolle legal.")


def decide_sanctions_hit(request):
    _require_sanctions_role(request)
    return _bank_change(applications.decide_hit, request, ("outcome", "reason"), _key(request))


def report_sanctions_hit(request):
    _require_sanctions_role(request)
    return _bank_change(applications.report_hit, request, ("submitted_on",), _key(request))


def recoveries(request):
    return applications.list_recoveries()


def propose_recovery(request):
    return _file(applications.propose_recovery, actor=request.user["username"], **_fields(
        request, ("policy_id", "customer_id", "route", "reason", "items"), ("claim_id", "previous_id", "recourse_id")))


def recovery_details(request):
    return _file(applications.recovery_details, request.params[0])


def approve_recovery(request):
    return _proceeding(applications.approve_recovery, request, ())


def reject_recovery(request):
    return _proceeding(applications.reject_recovery, request, ("reason",))


def withdraw_recovery(request):
    return _proceeding(applications.withdraw_recovery, request, ("reason",))


def file_recovery(request):
    return _proceeding(applications.file_recovery, request, ("body", "residence", "filed_on"), ("venue", "reference"))


def open_proceeding(request):
    return _proceeding(applications.open_proceeding, request, ("kind", "body", "subject", "received_on"), ("reference",))


def note_proceeding(request):
    return _proceeding(applications.note_proceeding, request, ("topic", "content", "occurred_on"))


def assign_proceeding(request):
    return _proceeding(applications.assign_proceeding, request, ("assignee",))


def record_proceeding_result(request):
    return _proceeding(applications.record_proceeding_result, request, ("outcome", "content", "decided_on"), ("amount",))


def record_proceeding_effect(request):
    return _proceeding(applications.record_proceeding_effect, request, ("basis", "content", "occurred_on"))


def implement_proceeding(request):
    return _proceeding(applications.implement_proceeding, request, ("content",), ("remedy", "amounts"))


def appeal_proceeding(request):
    return _proceeding(applications.appeal_proceeding, request, ("party", "body", "subject", "received_on"), ("reference",))


def record_proceeding_cost(request):
    return _proceeding(applications.record_proceeding_cost, request, ("kind", "amount", "incurred_on", "description"))


def enter_deadline(request):
    return _proceeding(applications.enter_deadline, request, ("label", "due_on", "source"))


def _key(request):
    key = request.params[0]
    return int(key) if key.isdecimal() and len(key) < 16 else None


def _deadline(run, request, required):
    return _file(run, _key(request), **_fields(request, required), actor=request.user["username"])


def add_letter(request):
    return _proceeding(applications.add_letter, request, ("sender", "received_on", "served_on", "content"))


def adopt_finding(request):
    return _deadline(applications.adopt_finding, request, ("finding_id", "label", "due_on"))


def dismiss_finding(request):
    return _deadline(applications.dismiss_finding, request, ("finding_id", "reason"))


def close_letter(request):
    return _deadline(applications.close_letter, request, ())


def start_letter_reading(request):
    invented = _fields(request, ("invented",))["invented"]
    return _file(readings.start, "letter-reading", _key(request), invented, request.user["username"])


def confirm_deadline(request):
    return _deadline(applications.confirm_deadline, request, ("due_on",))


def complete_deadline(request):
    return _deadline(applications.complete_deadline, request, ("content", "completed_on"))


def cancel_deadline(request):
    return _deadline(applications.cancel_deadline, request, ("content",))


def _attached(store, request):
    try:
        return {"attachment": store(request.params[0], request.body.name, request.body.content, request.user["username"], customer_id=request.viewer)}
    except (UnknownClaim, UnknownConversation) as error:
        raise NotFound(str(error)) from None


def attach_to_claim(request):
    return _attached(applications.attach_to_claim, request)


def attach_to_conversation(request):
    return _attached(applications.attach_to_conversation, request)


def attachment_file(request):
    try:
        return Download(*applications.open_file(request.params[0], customer_id=request.viewer))
    except UnknownFile as error:
        raise NotFound(str(error)) from None
    except DamagedFile as error:
        raise Unavailable(str(error)) from None


def withdraw_cancellation(request):
    return applications.withdraw_cancellation(request.params[0], actor=request.user["username"])


def withdraw_own_cancellation(request):
    return applications.withdraw_cancellation(request.params[0], by_customer=True, actor=request.user["username"])


def termination_proposals(request):
    return {"proposals": applications.list_proposals()}


def insurer_cancellation_options(request):
    _versions(request.params[0])
    return applications.insurer_case(request.params[0])


def insurer_cancel(request):
    payload = _payload(request, ("reason", "effective_at", "justification", "preparation"))
    return applications.insurer_cancel(request.params[0], payload["reason"], payload["effective_at"], payload["justification"],
                                       payload["preparation"], request.user["username"])


def reject_termination_proposal(request):
    payload = _payload(request, ("reason", "preparation"))
    return {"proposal": applications.reject_proposal(request.params[0], payload["reason"], payload["preparation"], request.user["username"])}


def decision_reasons(request):
    return applications.reason_overview() | {"can_decide": "legal" in request.user["roles"]}


def propose_decision_reason(request):
    values = _fields(request, ("code", "event_code", "outcome", "title", "text", "provisions", "condition"), ("gap",))
    gap = values.pop("gap", None)
    return _reason(applications.propose_reason, values, request.user["username"], gap)


def _reason(action, *values):
    try:
        return {"reason": action(*values)}
    except applications.UnknownReason as error:
        raise NotFound(str(error)) from None


def release_decision_reason(request):
    number = _legal_number(request, request.params[0], "Begründung nicht gefunden.")
    _fields(request, ())
    return _reason(applications.release_reason, number, request.user["username"])


def reject_decision_reason(request):
    number = _legal_number(request, request.params[0], "Begründung nicht gefunden.")
    return _reason(applications.reject_reason, number, _fields(request, ("note",))["note"], request.user["username"])


def retire_decision_reason(request):
    number = _legal_number(request, request.params[0], "Begründung nicht gefunden.")
    return _reason(applications.retire_reason, number, _fields(request, ("note",))["note"], request.user["username"])


def dismiss_reason_gap(request):
    number = request.params[0]
    if not number.isascii() or not number.isdigit() or len(number) > 15:
        raise NotFound("Dieser Freitext ist nicht offen.")
    return _reason(applications.dismiss_reason_gap, int(number), _fields(request, ("note",))["note"], request.user["username"])


def customers(request):
    deceased, restricted = applications.death_dates(), applications.restricted_dates()
    with open_store() as db:
        found = customer_repository.list_customers(db)
    return {"customers": [_restricted(dict(c, date_of_death=deceased.get(c["id"])), restricted.get(c["id"])) for c in found]}


def _restricted(customer, since):
    """Bei eingeschränkter Verarbeitung bleiben nur Name und Kennung sichtbar."""
    hidden = ("street", "house_number", "postal_code", "city", "email", "birth_date") if since else ()
    return dict(customer, restricted_since=since, **{key: None for key in hidden})


def _fields(request, required, optional=()):
    payload = request.data("Angaben zum Vorgang werden benötigt.")
    if not set(required) <= set(payload) <= {*required, *optional}:
        raise ValueError("Die Angaben sind unvollständig oder enthalten unbekannte Angaben.")
    return payload


def privacy_overview(request):
    return applications.privacy_overview(request.params[0])


def disclose_customer(request):
    payload = _fields(request, ("reason",))
    with open_store() as db:
        ids = customer_identity.members(db, request.params[0])
    result = applications.disclose(request.params[0], payload["reason"], request.user["username"],
                                   auth.customer_usernames(ids))
    return {"disclosure": dict(result, accounts=auth.customer_accounts(result["customer_ids"]),
                               experiments=experiment_store.disclose(result["customer_ids"]))}


def request_erasure(request):
    payload = _fields(request, ("reason",))
    return applications.request_erasure(request.params[0], payload["reason"], request.user["username"])


def place_privacy_measure(request):
    payload = _fields(request, ("kind", "reason"))
    return applications.place_measure(request.params[0], payload["kind"], payload["reason"], request.user["username"])


def lift_privacy_measure(request):
    payload = _fields(request, ("kind", "reason"))
    return applications.lift_measure(request.params[0], payload["kind"], payload["reason"], request.user["username"])


def erasure_runs(request):
    return {"runs": erasure.runs()}


def preview_erasure(request):
    return erasure.preview(request.user["username"])


def _number(request, message):
    value = request.params[0]
    if not value.isascii() or not value.isdigit() or len(value) > 18:  # Größere Zahlen passen nicht in die Datenbank.
        raise ValueError(message)
    return int(value)


def _run_id(request):
    return _number(request, "Löschlauf nicht gefunden.")


def approve_erasure(request):
    if _fields(request, ("confirm",))["confirm"] is not True:
        raise ValueError("Die Löschung ist unwiderruflich und muss ausdrücklich bestätigt werden.")
    return erasure.approve(_run_id(request), request.user["username"])


def reject_erasure(request):
    return erasure.reject(_run_id(request), _fields(request, ("reason",))["reason"], request.user["username"])


def own_customers(request):
    own = applications.own_customer(request.user["customer_id"])
    return {"customers": [own] if own else []}


def merges(request):
    return {"merges": applications.merge_history()}


def merge(request):
    payload = request.data("Eine Zusammenführung wird benötigt.")
    return {"merge_id": applications.merge_customers(payload.get("source_id"), payload.get("target_id"),
                                                     payload.get("reason"))}


def reverse_merge(request):
    applications.reverse_merge(request.params[0],
                               request.data("Eine Rücknahme wird benötigt.").get("reason"))
    return {"reversed": True}


def customer_versions(request):
    return applications.customer_versions(request.params[0], request.first("effective_at"), request.first("known_at"))


def change_customer(request):
    payload = request.data("Eine Kundenänderung wird benötigt.")
    return {"version_id": applications.change_customer(request.params[0], payload.get("changes"),
                                                       payload.get("effective_at"), payload.get("reason"),
                                                       actor=request.user["username"])}


def correct_birth_date(request):
    payload = request.data("Ein Geburtsdatum wird benötigt.")
    if set(payload) != {"birth_date", "reason"}:
        raise ValueError("Geburtsdatum und Begründung werden benötigt.")
    return applications.correct_birth_date(request.params[0], payload["birth_date"], payload["reason"], actor=request.user["username"])


def death_reports(request):
    return applications.death_reports(request.params[0])


def report_death(request):
    payload = request.data("Angaben zur Meldung werden benötigt.")
    if not {"date_of_death", "evidence", "contact"} <= set(payload) <= {"date_of_death", "evidence", "contact", "continuation"}:
        raise ValueError("Die Angaben sind unvollständig oder enthalten unbekannte Angaben.")
    return {"report": applications.report_death(request.params[0], actor=request.user["username"], **payload)}


def retract_death(request):
    payload = request.data("Eine Begründung wird benötigt.")
    return {"report": applications.retract_death(request.params[0], payload.get("reason"), request.user["username"])}


def report_death_online(request):
    return applications.report_death_online(request.body)


def attach_death_certificate(request):
    return applications.attach_death_certificate(request.params[0], request.body.name, request.body.content)


def online_death_reports(request):
    return applications.online_death_reports()


def death_certificate(request):
    try:
        item, data = applications.death_certificate(request.params[0])
    except applications.UnknownReport as error:
        raise NotFound(str(error)) from None
    except DamagedFile as error:
        raise Unavailable(str(error)) from None
    return Download(data, item["media_type"], f"sterbeurkunde-{item['file_id'][:8]}.{file_checks.extension(item['media_type'])}")


def dismiss_death_report(request):
    try:
        return applications.dismiss_death_report(request.params[0], _fields(request, ("reason",))["reason"], request.user["username"])
    except applications.UnknownReport as error:
        raise NotFound(str(error)) from None


def _transfer(action, *args, **kwargs):
    try:
        return action(*args, **kwargs)
    except applications.UnknownTransfer as error:
        raise NotFound(str(error)) from None


def policy_transfer_overview(request):
    return _transfer(applications.transfer_overview, request.params[0], request.viewer)


def policy_transfer_invite(request):
    _fields(request, ())
    return _transfer(applications.invite_transfer, request.params[0], request.viewer, request.user["username"])


def policy_transfer_withdraw(request):
    _fields(request, ())
    return _transfer(applications.withdraw_transfer, request.params[0], request.viewer, request.user["username"])


def _code(request):
    payload = _fields(request, ("contract_number", "code"))
    return payload["contract_number"], payload["code"]


def _invitee(request):
    payload = request.data("Angaben zur Übernahme werden benötigt.")
    rest = {key: value for key, value in payload.items() if key not in ("contract_number", "code")}
    return payload.get("contract_number"), payload.get("code"), rest


def look_transfer(request):
    return applications.look_transfer(*_code(request))


def preview_transfer(request):
    return applications.preview_transfer(*_invitee(request))


def consent_transfer(request):
    return applications.consent_transfer(*_invitee(request))


def review_transfer(request):
    return applications.review_transfer(*_code(request))


def revoke_transfer(request):
    return applications.revoke_transfer(*_code(request))


def look_own_transfer(request):
    return applications.look_transfer(*_code(request))


def preview_own_transfer(request):
    return applications.preview_transfer(*_invitee(request), customer_id=request.viewer)


def consent_own_transfer(request):
    return applications.consent_transfer(*_invitee(request), customer_id=request.viewer, actor=request.user["username"])


def own_transfers(request):
    return applications.own_transfers(request.viewer)


def revoke_own_transfer(request):
    _fields(request, ())
    return _transfer(applications.revoke_own_transfer, request.params[0], request.viewer, request.user["username"])


def transfer_cases(request):
    return applications.transfer_cases()


def resolve_transfer(request):
    payload = _fields(request, ("decision", "reason"), ("customer_id", "create_new"))
    return _transfer(applications.resolve_transfer, request.params[0], payload["decision"], payload["reason"], request.user["username"],
                     payload.get("customer_id"), payload.get("create_new") is True)


def _announced(request, occasion, action):
    """Führt eine bestätigte Aktion aus und weist danach auf sie hin, an die Adresse von vor der Änderung. Nur im Kundenbereich."""
    if request.viewer is None:
        return action()
    addressee = applications.addressee(request.viewer)
    result = action()
    applications.notify(addressee, occasion)
    return result


def change_own_customer(request):
    own = applications.own_customer(request.user["customer_id"])
    if not own or request.params[0] != own["id"]:
        raise NotFound("Kunde nicht gefunden.")
    try:
        return _announced(request, "customer_change", lambda: change_customer(request))
    except ValueError as error:
        if "anderen Kunden" in str(error):
            raise ValueError("Die Änderung benötigt eine interne Prüfung.") from None
        raise


def _confirmation(request, act, *values):
    return {"confirmation": act(request.viewer, *values, request.session, request.user["username"])}


def portal_confirmation(request):
    return _confirmation(request, applications.confirmation_status)


def request_portal_confirmation(request):
    return _confirmation(request, applications.request_confirmation, _fields(request, ("channel",))["channel"])


def enter_portal_confirmation(request):
    return _confirmation(request, applications.enter_confirmation, _fields(request, ("code",))["code"])


def own_privacy(request):
    return applications.own_privacy(request.viewer)


def disclose_own_data(request):
    _fields(request, ())
    return _announced(request, "disclosure", lambda: applications.disclose_own_data(request.viewer, request.user["username"]))


def request_own_erasure(request):
    payload = _fields(request, (), ("reason",))
    return _announced(request, "erasure", lambda: applications.request_own_erasure(request.viewer, request.user["username"], payload.get("reason")))


def request_own_restriction(request):
    payload = _fields(request, ("ground",), ("reason",))
    return _announced(request, "restriction", lambda: applications.request_own_restriction(
        request.viewer, payload["ground"], request.user["username"], payload.get("reason")))


def preview_own_birth_date(request):
    return {"preview": applications.preview_own_birth_date(request.viewer, _fields(request, ("birth_date",))["birth_date"], request.user["username"])}


def attach_birth_date_proof(request):
    return {"attachment": applications.attach_birth_date_proof(request.viewer, request.body.name, request.body.content, request.user["username"])}


def correct_own_birth_date(request):
    payload = _fields(request, ("birth_date",), ("evidence", "agreement"))
    return _announced(request, "birth_date", lambda: applications.correct_own_birth_date(
        request.viewer, payload["birth_date"], request.user["username"], payload.get("evidence"), payload.get("agreement")))


def own_duplicate(request):
    return {"duplicate": applications.own_duplicate(request.viewer)}


def request_duplicate_code(request):
    _fields(request, ())
    return applications.request_duplicate_code(request.viewer, request.user["username"])


def modules(request):
    return {"modules": module_catalog()}


def processes(request):
    return {"processes": process_catalog()}


def business_events(request):
    return event_catalog()


def specifications(request):
    return specification_catalog()


def automation_history(request):
    return {"events": history()}


def databases(request):
    return {"databases": explorer.catalog(), "closed": explorer.CLOSED}


def tables(request):
    return explorer.grouped(explorer.tables(unquote(request.params[0])))


def records(request):
    return explorer.records(unquote(request.params[0]), unquote(request.params[1]),
                            int(request.first("page", "1")), int(request.first("size", "25")),
                            request.first("q", ""))


def compliance_rules(request):
    return {"ruleset": RULESET_ID, "rules": RULES, "example": True}


def assess(request):
    return run_assessment(request.body)


def own_experiments(request):
    return {"variants": experiment_store.variants_for(request.viewer)}


def experiment_participation(request):
    return {"participation": experiment_store.participation(request.viewer)}


def object_to_experiments(request):
    return {"participation": experiment_store.object_to(request.viewer, _fields(request, ("objected",))["objected"], request.user["username"])}


def observe_experience(request):
    return {"stored": experiment_store.observe(request.viewer, request.body)}


def experiments(request):
    return experiment_store.overview() | {"can_release": _is_legal(request), "username": request.user["username"]}


def _is_legal(request):
    return "legal" in request.user["roles"]


def _experiment(action, request, *args):
    message = "Dieses Experiment ist nicht bekannt."
    try:
        return action(_number(request, message), *args)
    except experiment_store.UnknownExperiment:
        raise NotFound(message) from None


def release_elements(request):
    if not _is_legal(request):
        raise Forbidden("Schutzstufen gibt nur die Rolle legal frei.")
    _fields(request, ())
    return {"id": experiment_store.release_elements(request.user["username"])}


def add_experiment(request):
    return {"id": experiment_store.add(request.body, request.user["username"])}


def add_experiment_kind(request):
    experiment_store.add_kind(request.body, request.user["username"], _is_legal(request))
    return experiments(request)


def approve_experiment_kind(request):
    _experiment(experiment_store.approve_kind, request, request.body, request.user["username"], _is_legal(request))
    return experiments(request)


def revoke_experiment_kind(request):
    _experiment(experiment_store.revoke_kind, request, _fields(request, ("reason",))["reason"], request.user["username"])
    return experiments(request)


def approve_experiment(request):
    _experiment(experiment_store.approve, request, request.body, request.user["username"], _is_legal(request))
    return experiments(request)


def start_experiment(request):
    _experiment(experiment_store.start, request, _fields(request, ("reason",))["reason"], request.user["username"])
    return experiments(request)


def shut_down_experiment(request):
    _experiment(experiment_store.shut_down, request, _fields(request, ("reason",))["reason"], request.user["username"])
    return experiments(request)


def evaluate_experiment(request):
    _fields(request, ())
    _experiment(experiment_store.evaluate, request, request.user["username"])
    return experiments(request)


def product_development(request):
    return analysis_store.overview()


def add_claim_sample(request):
    return {"id": analysis_store.add_claims(request.body, request.user["username"])}


def add_benefit_idea(request):
    return {"id": analysis_store.add_idea(request.body, request.user["username"])}


def _analysis(action, request, message, *args):
    try:
        return {"id": action(_number(request, message), *args, request.user["username"])}
    except analysis_store.UnknownEntry:
        raise NotFound(message) from None


def simulate_benefit(request):
    return _analysis(analysis_store.simulate, request, "Diese Leistungsidee ist nicht bekannt.", _fields(request, ("sample_id",))["sample_id"])


def add_tariff_sample(request):
    return {"id": analysis_store.add_tariffs(request.body, request.user["username"])}


def estimate_benefit_prices(request):
    _fields(request, ())
    return _analysis(analysis_store.estimate, request, "Diese Tarife sind nicht bekannt.")


def _market(action, *args):
    try:
        return action(*args)
    except market_store.UnknownEntry as error:
        raise NotFound(str(error)) from None


def market_overview(request):
    return market_comparison.describe() | market_store.overview() | {"can_review": "legal" in request.user["roles"]}


def market_product(request):
    return {"product": _market(market_store.product_history, _number(request, "Dieser Tarif ist nicht bekannt."))}


def _market_filter(request, name, known):
    value = request.first(name, "")
    if value and value not in known:
        raise ValueError("Unbekannter Filter.")
    return value


def _market_search(request):
    text = request.first("q", "").strip()
    if len(text) > 100:
        raise ValueError("Der Suchtext ist zu lang.")
    return text


def market_landscape(request):
    return market_store.privathaftpflicht_landscape()


def market_insurers(request):
    return market_store.insurers(_market_search(request), _market_filter(request, "access", MARKET_ACCESS), _page(request))


def market_providers(request):
    return market_store.provider_list(_market_search(request), _market_filter(request, "line", MARKET_LINES), _market_filter(request, "found", MARKET_FOUND), _page(request))


def market_catalogue(request):
    return market_store.catalogue(_market_search(request), _market_filter(request, "line", MARKET_LINES), _market_filter(request, "benefit", MARKET_TOPICS),
                                  bool(_market_filter(request, "to_check", ("1",))), _page(request))


def _market_page_number(request):
    return _number(request, "Diese Seite ist nicht bekannt.")


def market_page_content(request):
    page, stored = _market(market_store.page_content, _market_page_number(request))
    found = stored and market_fetch.suggestions(stored["content"], stored["media_type"], page["url"])
    return {"id": page["id"], "url": page["url"], "state": page["state"], "snapshot_id": page["snapshot_id"], "fetched_at": stored and stored["recorded_at"],
            "readable": found is not None, "rules": page_text.VERSION, **(found or {"passages": {}, "documents": []})}


def add_market_page(request):
    return {"id": _market(market_store.add_page, _number(request, "Dieser Tarif ist nicht bekannt."), request.body, request.user["username"])}


def fetch_market_page(request):
    _fields(request, ())
    page, _ = _market(market_store.page_content, _market_page_number(request))
    return {"outcome": market_fetch.fetch(page["source_id"], page["url"], request.user["username"])}


def check_market_page(request):
    _fields(request, ("snapshot_id",))
    if type(request.body["snapshot_id"]) is not int:
        raise ValueError("Bitte den geprüften Inhalt angeben.")
    return {"id": _market(market_store.check_page, _market_page_number(request), request.body["snapshot_id"], request.user["username"])}


def fetch_market_register(request):
    _fields(request, ())
    return _market(market_register.fetch, request.user["username"])


def add_market_source(request):
    return {"id": market_store.add_source(request.body, request.user["username"])}


def review_market_source(request):
    if "legal" not in request.user["roles"]:
        raise Forbidden("Über eine Quelle entscheidet nur die Rolle legal.")
    return {"id": _market(market_store.review_source, _number(request, "Diese Quelle ist nicht bekannt."), request.body, request.user["username"])}


def import_market_captures(request):
    _fields(request, ())
    return {"added": market_store.import_captures(request.user["username"])}


def add_market_place_sources(request):
    _fields(request, ())
    return {"added": market_store.add_place_sources(request.user["username"])}


def fetch_market_source(request):
    _fields(request, ())
    source = _number(request, "Diese Quelle ist nicht bekannt.")
    url = _market(market_store.next_address, source)
    return {"url": url, "outcome": market_fetch.fetch(source, url, request.user["username"])}


def market_suggestions(request):
    return market_store.tariff_suggestions()


def decide_market_tariff(request):
    return {"product_id": _market(market_store.decide_tariff, _number(request, "Dieser Vorschlag ist nicht bekannt."), request.body, request.user["username"])}


def add_market_values(request):
    return {"added": _market(market_store.add_values, _number(request, "Dieser Tarif ist nicht bekannt."), request.body, request.user["username"])}


def link_market_provider(request):
    _fields(request, ("entry",))
    return {"id": _market(market_store.link_product, _number(request, "Dieser Tarif ist nicht bekannt."), request.body["entry"], request.user["username"])}


def add_market_product(request):
    return {"id": market_store.add_product(request.body, request.user["username"])}


def add_market_value(request):
    return {"id": _market(market_store.add_value, _number(request, "Dieser Tarif ist nicht bekannt."), request.body, request.user["username"])}


def legal_acts(request):
    return legal_store.overview(clock.today()) | {"decisions": legal_store.decision_overview(), "positions": legal_store.position_overview(),
                                                   "updates": legal_store.update_status(clock.utc_now()), "interpretations": legal_store.interpretation_overview(clock.today())["counts"], "reviews": legal_store.review_counts(),
                                                   "opinions": legal_store.opinion_counts() | {"planned": len(opinions.SCOPES)},
                                                   "agent": legal_agent.status()}


def legal_updates(request):
    active = legal_daily.active()
    feeds = [feed | {"activity": active[feed["id"]][0] if feed["id"] in active else None,
                     "rate": {"per_minute": legal_store.fetch_rate(feed["id"]) or updates.FEEDS[feed["id"]].rate,
                              "default": updates.FEEDS[feed["id"]].rate, "max": updates.FEEDS[feed["id"]].max_rate}}
             for feed in legal_store.update_status(clock.utc_now())]
    return {"feeds": feeds, "days": legal_store.change_days(), "automatic": legal_daily.enabled(), "orders": legal_daily.orders(),
            "can_start": "legal" in request.user["roles"], "rate_changes": legal_store.rate_changes()}


def set_legal_fetch_rates(request):
    if "legal" not in request.user["roles"]:
        raise Forbidden("Abfrageraten ändert nur die Rolle legal.")
    _fields(request, ("rates",))
    return {"changed": legal_store.record_rates(request.body["rates"], request.user["username"], clock.utc_now())}


def start_legal_updates(request):
    if "legal" not in request.user["roles"]:
        raise Forbidden("Abrufe startet nur die Rolle legal.")
    _fields(request, ("feeds",))
    feeds = request.body["feeds"]
    if not isinstance(feeds, list) or not feeds or any(not isinstance(feed, str) or feed not in updates.FEEDS for feed in feeds) or len(set(feeds)) != len(feeds):
        raise ValueError("Bitte mindestens eine bekannte Quelle wählen, jede nur einmal.")
    return {"id": legal_daily.start_order(feeds, request.user["username"])}


def legal_changes(request):
    filters = {"source": {code: item.name for code, item in SOURCES.items()}, "change": updates.CHANGES}
    chosen, day = {name: request.first(name, "") for name in filters}, request.first("day", "")
    if any(value and value not in filters[name] for name, value in chosen.items()):
        raise ValueError("Unbekannter Filter.")
    return legal_store.recorded_changes(day=clock.effective_date(day) if day else "", page=_page(request), **chosen) | {"filters": filters}


def legal_act(request):
    on, known = request.first("on"), request.first("known")
    try:
        return {"act": legal_store.act_details(request.params[0], clock.today(), clock.effective_date(on) if on else None,
                                               clock.recorded_cutoff(known) if known else None)}
    except legal_store.UnknownAct as error:
        raise NotFound(str(error)) from None


def legal_provision(request):
    try:
        found = legal_store.provision_details(*request.params, clock.today())
    except legal_store.UnknownAct as error:
        raise NotFound(str(error)) from None
    if found is None:
        raise NotFound("Vorschrift nicht gefunden.")
    return {"provision": found}


def _page(request):
    page = request.first("page", "1")
    if not page.isascii() or not page.isdigit() or not 1 <= int(page) <= 100_000:
        raise ValueError("Die Seite ist ungültig.")
    return int(page)


def legal_citing_decisions(request):
    try:
        return legal_store.citing_decisions(*request.params, _page(request))
    except legal_store.UnknownAct as error:
        raise NotFound(str(error)) from None


def legal_decisions(request):
    query = request.first("q", "")
    if len(query) > 200:
        raise ValueError("Die Suche ist auf 200 Zeichen begrenzt.")
    return legal_store.search_decisions(query, request.first("court", ""), _page(request))


def legal_decision(request):
    found = legal_store.decision_details(request.params[0])
    if found is None:
        raise NotFound("Entscheidung nicht gefunden.")
    return {"decision": found}


def legal_citing_positions(request):
    try:
        return legal_store.citing_positions(*request.params, _page(request), clock.today())
    except legal_store.UnknownAct as error:
        raise NotFound(str(error)) from None


def _position_filters():
    return {"source": {code: SOURCES[code].name for code in POSITION_SOURCES}, "kind": {code: label for code, (label, _) in positions.KINDS.items()},
            "state": position_repository.STATUS_LABELS, "stance": {"none": "Noch nicht eingeordnet"} | classifications.CHOICES["stance"]}


def legal_positions(request):
    query, filters = request.first("q", ""), _position_filters()
    if len(query) > 200:
        raise ValueError("Die Suche ist auf 200 Zeichen begrenzt.")
    chosen = {name: request.first(name, "") for name in filters}
    if any(value and value not in filters[name] for name, value in chosen.items()):
        raise ValueError("Unbekannter Filter.")
    return legal_store.search_positions(clock.today(), query=query, page=_page(request), **chosen) | {"filters": filters}


def legal_adoptions(request):
    return {"adoptions": legal_store.adoptions()}


def _scopes():
    """Bekannte Sparten, Produkte, Prozesse und Strukturen für die Betroffenheit."""
    lines = product_catalog()
    return {"line": {line["id"]: line["name"] for line in lines}, "product": {product["id"]: product["name"] for line in lines for product in line["products"]},
            "process": {process["id"]: process["title"] for process in process_catalog()}, "module": {module["id"]: module["name"] for module in module_catalog()}}


def legal_position(request):
    found = legal_store.position_details(request.params[0], clock.today())
    if found is None:
        raise NotFound("Aufsichtsposition nicht gefunden.")
    return {"position": found, "choices": classifications.CHOICES, "scopes": {kind: {"label": classifications.SCOPES[kind], "items": items} for kind, items in _scopes().items()},
            "can_release": "legal" in request.user["roles"]}


def classify_position(request):
    item = classifications.check(request.body, _scopes())
    try:
        return {"id": legal_store.classify_position(request.params[0], item, actor=request.user["username"], now=clock.utc_now())}
    except LookupError as error:
        raise NotFound(str(error)) from None


def _legal_number(request, number, missing):
    """Nummer aus der Adresse, nur für die Rolle legal."""
    if "legal" not in request.user["roles"]:
        raise Forbidden("Die Freigabe benötigt die Rolle legal.")
    if not number.isascii() or not number.isdigit() or len(number) > 15:
        raise NotFound(missing)
    return int(number)


def release_classification(request):
    position_id, number = request.params
    number = _legal_number(request, number, "Einordnung nicht gefunden.")
    _fields(request, ())
    try:
        legal_store.release_classification(position_id, number, actor=request.user["username"], now=clock.utc_now())
    except LookupError as error:
        raise NotFound(str(error)) from None
    return {"id": number}


def legal_provision_interpretations(request):
    try:
        found = legal_store.provision_interpretations(*request.params, _page(request), clock.today())
    except legal_store.UnknownAct as error:
        raise NotFound(str(error)) from None
    return found | {"directions": interpretations.DIRECTIONS, "can_decide": "legal" in request.user["roles"],
                    "agent": legal_agent.status("interpretation") | {"orders": legal_store.agent_orders(provision=tuple(request.params))}}


def legal_interpretations(request):
    state = request.first("state", "")
    if state and state not in interpretations.STATES:
        raise ValueError("Unbekannter Filter.")
    return legal_store.interpretation_overview(clock.today(), state)


def propose_interpretation(request):
    try:
        return {"id": legal_store.propose_interpretation(*request.params, interpretations.check(request.body), author=interpretations.Author(request.user["username"]), now=clock.utc_now(),
                                                         today=clock.today())}
    except (LookupError, legal_store.UnknownAct) as error:
        raise NotFound(str(error)) from None


def _seen(request):
    """Anlässe, die der prüfenden Person angezeigt wurden."""
    seen = _fields(request, ("reasons",))["reasons"]
    if not isinstance(seen, list):
        raise ValueError("Die angezeigten Anlässe fehlen.")
    return seen


def _rejection(request):
    reason = _fields(request, ("reason",))["reason"]
    if not isinstance(reason, str) or not 10 <= len(reason.strip()) <= 2000:
        raise ValueError("Die Begründung benötigt 10 bis 2000 Zeichen.")
    return reason.strip()


def _decide_interpretation(request, outcome, reason="", seen=()):
    number = _legal_number(request, request.params[0], "Interpretation nicht gefunden.")
    try:
        legal_store.decide_interpretation(number, outcome, reason=reason, seen=seen, actor=request.user["username"], now=clock.utc_now(), today=clock.today())
    except LookupError as error:
        raise NotFound(str(error)) from None
    return {"id": number}


def release_interpretation(request):
    return _decide_interpretation(request, "released", seen=_seen(request))


def reject_interpretation(request):
    return _decide_interpretation(request, "rejected", _rejection(request))


def _review_id(request):
    number = request.params[0]
    if not number.isascii() or not number.isdigit() or len(number) > 15:
        raise NotFound("Prüfauftrag nicht gefunden.")
    return int(number)


def legal_reviews(request):
    data = legal_store.review_overview(review_subjects.catalog(), clock.today())
    return data | {"terminations": termination_reviews.overview(data["reviews"]), "automations": staff_reviews.review_states(data["reviews"])}


def staff_overview(_):
    """Aufgaben mit Mitarbeiterbeteiligung, ihre Automatisierbarkeit und der Stand der Rechtsprüfung."""
    return staff_reviews.overview(legal_store.review_overview(review_subjects.catalog(), clock.today())["reviews"])


def project_overview(_):
    """Schritte, Entscheidungen und offene Aufgaben des Projekts aus einer Datei im Repository."""
    return project_status.overview()


def _own_model():
    try:
        model = own_server.configured()
    except ModelSettings as error:
        return {"model": None, "place": None, "problem": str(error)}
    return {"model": model and model.label, "place": model and PATHS[model.path].name, "problem": ""}


def _ai_paths():
    """Je Weg Region, Aufbewahrung, offene Fragen und die Freigabe für interne Angaben, falls er eine braucht."""
    states = ai_store.path_reviews("internal", clock.utc_now())
    return [{"id": item.id, "name": item.name, "place": item.place, "region": item.region, "retention": item.retention, "notes": item.notes,
             "state": item.id in states and {"id": states[item.id]["state"], "label": PATH_STATES[states[item.id]["state"]]} or None,
             "review": item.id in states and states[item.id]["review"] or None} for item in PATHS.values()]


def ai_models(request):
    """Anwendungen mit ihrem Modell, Schalter, Monatsbudget, Wege, Messungen und eigener Modellserver. Nennt nie Zugangsdaten oder Adressen eigener Rechner."""
    found = ai_store.settings(clock.utc_now())
    switches = [{"id": item.id, "name": item.name, "text": item.text, "enabled": found["switches"][item.id]} for item in SWITCHES.values()]
    return found | {"switches": switches, "providers": external.overview(), "checked": external.CHECKED, "own": _own_model(),
                    "applications": model_choices.overview(), "names": {item.id: item.name for item in (*APPLICATIONS.values(), *PATHS.values())}, "paths": _ai_paths(),
                    "paths_checked": PATHS_CHECKED, "measurements": measurements.overview() | {"choices": measurements.choices()},
                    "benchmarks": measurements.rankings() | {"prediction": legal_store.prediction_ranking()}, "highest_limit": HIGHEST_LIMIT, "can_set_budget": _leads(request)}


def set_ai_switch(request):
    values = _fields(request, ("switch", "enabled", "reason"))
    ai_store.set_switch(values["switch"], values["enabled"], values["reason"], request.user["username"], clock.utc_now())
    return ai_models(request)


def set_ai_budget(request):
    _require_management(request)
    values = _fields(request, ("limit", "reason"))
    ai_store.set_limit(values["limit"], values["reason"], request.user["username"], clock.utc_now())
    return ai_models(request)


def assign_ai_model(request):
    values = _fields(request, ("application", "path", "model", "reason"))
    try:
        model_choices.assign(values["application"], values["path"], values["model"], values["reason"], request.user["username"])
    except LookupError as error:
        raise NotFound(str(error)) from None
    legal_agent.wake()
    return ai_models(request)


def start_ai_measurement(request):
    values = _fields(request, ("application", "path", "model", "max_cost"))
    measurements.begin(measurements.create(values["application"], values["path"], values["model"], values["max_cost"], request.user["username"]))
    return ai_models(request)


def ai_releases(request):
    """Je Anwendung die gemessenen Modelle mit Kennzahlen und Freigabe, dazu der Verlauf."""
    found = measurements.overview()
    for item in found["applications"]:
        item |= {"data_class": DATA_CLASSES[APPLICATIONS[item["id"]].data_class], "can_decide": item["release_role"] in request.user["roles"],
                 "models": [model for model in item["models"] if model["count"] or model["state"]["id"] != "none"]}
    return found | {"history": measurement_store.release_history(), "names": {item.id: item.name for item in (*APPLICATIONS.values(), *PATHS.values())}}


def decide_ai_release(request):
    """Gibt ein Modell für eine Anwendung frei oder widerruft die Freigabe."""
    values = _fields(request, ("application", "path", "model", "outcome", "measurement", "reason"))
    if not all(isinstance(values[name], str) for name in ("application", "path", "model")) or values["application"] not in case_sets.APPLICATIONS or values["outcome"] not in ("released", "revoked"):
        raise ValueError("Bitte Anwendung, Modell und Entscheidung angeben.")
    if (role := APPLICATIONS[values["application"]].release_role) not in request.user["roles"]:
        raise Forbidden(f"Über Modelle für diese Anwendung entscheidet nur die Rolle {role}.")
    key, person = (values["application"], values["path"], values["model"], case_sets.basis(values["application"])), {"actor": request.user["username"], "now": clock.utc_now()}
    if values["outcome"] == "released":
        measurement_store.release(*key, values["measurement"], values["reason"], **person)
        legal_agent.wake()
    else:
        measurement_store.revoke(*key, values["reason"], **person)
    return ai_releases(request)


def cross_tests(request):
    """Läufe „Modelle prüfen Modelle“ mit Kennzahlen und die Modelle, die mitmachen könnten."""
    return {"areas": generated_cases.AREAS, "models": cross_test.choices(), "runs": cross_test.overview(),
            "cases": CASES, "sample_share": SAMPLE_SHARE, "sample_minimum": SAMPLE_MINIMUM}


def start_cross_test(request):
    values = _fields(request, ("area", "models", "max_cost"))
    cross_test.start(cross_test.create(values["area"], values["models"], values["max_cost"], request.user["username"]))
    return cross_tests(request)


def resume_cross_test(request):
    try:
        cross_test.resume(int(request.params[0]))
    except LookupError as error:
        raise NotFound(str(error)) from None
    return cross_tests(request)


def cross_test_reviews(request):
    found = cross_test_store.review_cases(request.user["username"])
    return found | {"runs": cross_test_store.completed_runs(), "adoptions": cross_test_store.adoption_history(), "can_decide": "legal" in request.user["roles"],
                    "areas": generated_cases.AREAS, "answers": {area: generated_cases.answers(area) for area in generated_cases.AREAS}, "faulty": FAULTY}


def judge_cross_test_case(request):
    if "legal" not in request.user["roles"]:
        raise Forbidden("Erzeugte Testfälle beurteilt nur die Rolle legal.")
    values = _fields(request, ("verdict", "reason"))
    try:
        cross_test_store.add_verdict(int(request.params[0]), values["verdict"], values["reason"], request.user["username"], clock.utc_now(), generated_cases.answers)
    except LookupError as error:
        raise NotFound(str(error)) from None
    return cross_test_reviews(request)


def adopt_cross_test(request):
    """Übernimmt die Fälle eines Laufs in den Fallbestand oder zieht sie zurück. Beides beendet Messungen und Freigaben der Anwendung."""
    if "legal" not in request.user["roles"]:
        raise Forbidden("Über den Fallbestand entscheidet nur die Rolle legal.")
    values = _fields(request, ("adopt", "reason"))
    try:
        cross_test_store.decide_adoption(int(request.params[0]), values["adopt"], values["reason"], request.user["username"], clock.utc_now())
    except LookupError as error:
        raise NotFound(str(error)) from None
    return cross_test_reviews(request)


def ai_paths(request):
    return {"paths": [item for item in _ai_paths() if item["state"]], "data_class": DATA_CLASSES["internal"], "checked": PATHS_CHECKED, "history": ai_store.path_history(),
            "names": {item.id: item.name for item in PATHS.values()}, "today": clock.today(), "longest": LONGEST_RELEASE, "can_decide": "legal" in request.user["roles"]}


def _decide_path(request, action, *fields):
    if "legal" not in request.user["roles"]:
        raise Forbidden("Über einen Weg entscheidet nur die Rolle legal.")
    values = _fields(request, fields)
    try:
        action(request.params[0], "internal", **values, actor=request.user["username"], now=clock.utc_now())
    except LookupError as error:
        raise NotFound(str(error)) from None
    return ai_paths(request)


def release_ai_path(request):
    return _decide_path(request, ai_store.release_path, "contract", "retention", "no_training", "valid_until", "reason")


def revoke_ai_path(request):
    return _decide_path(request, ai_store.revoke_path, "reason")


def create_termination_reviews(request):
    return _create_missing_reviews(request, termination_reviews.orders)


def create_automation_reviews(request):
    return _create_missing_reviews(request, staff_reviews.orders)


def _create_missing_reviews(request, orders):
    """Legt fehlende und veraltete Prüfaufträge gemeinsam an, alle oder keinen."""
    if request.body != {}:
        raise ValueError("Der Vorgang benötigt keine Angaben.")
    today, subjects = clock.today(), review_subjects.catalog()
    items = [reviews.check_review(order | {"on_date": today}) for order in orders(legal_store.review_overview(subjects, today)["reviews"])]
    return {"created": legal_store.create_reviews(items, today, subjects, actor=request.user["username"], now=clock.utc_now())}


def legal_review(request):
    try:
        number = _review_id(request)
        return legal_store.review_details(number, review_subjects.catalog(), clock.today()) | {
            "can_decide": "legal" in request.user["roles"], "agent": legal_agent.status("review") | {"orders": legal_store.agent_orders(review_id=number)}}
    except LookupError as error:
        raise NotFound(str(error)) from None


def save_process_draft(request):
    try:
        return {"id": legal_store.save_draft(*reviews.check_draft(request.body), actor=request.user["username"], now=clock.utc_now())}
    except LookupError as error:
        raise NotFound(str(error)) from None


def create_review(request):
    checked, on_date = reviews.check_review(request.body), clock.effective_date(request.body["on_date"])
    try:
        return {"id": legal_store.create_review(*checked, on_date, review_subjects.catalog(), actor=request.user["username"], now=clock.utc_now())}
    except LookupError as error:
        raise NotFound(str(error)) from None


def propose_finding(request):
    """Über die Schnittstelle schlagen nur Personen vor. Der KI-Agent nutzt ``legal_store`` mit eigener Kennung."""
    try:
        return {"id": legal_store.propose_finding(_review_id(request), reviews.check_finding(request.body), review_subjects.catalog(),
                                                  author=reviews.Author(request.user["username"]), now=clock.utc_now(), today=clock.today())}
    except LookupError as error:
        raise NotFound(str(error)) from None


def legal_agent_overview(request):
    return legal_agent.status() | {"orders": legal_store.agent_orders(), "applications": [item for item in model_choices.overview() if item["id"] in legal_agent.APPLICATIONS.values()],
                                    "prediction_sets": legal_store.prediction_sets(), "predictions": legal_store.prediction_runs()}


def legal_prediction(request):
    try:
        return legal_store.prediction_details(int(request.params[0]))
    except (ValueError, LookupError):
        raise NotFound("Lauf nicht gefunden.") from None


def _order_agent(task, order, *target):
    """Aufträge nimmt der Agent nur mit einem gemessenen, freigegebenen und zugeordneten Modell an."""
    if hint := legal_agent.status(task)["hint"]:
        raise ValueError(hint)
    try:
        number = order(*target)
    except (LookupError, legal_store.UnknownAct) as error:
        raise NotFound(str(error)) from None
    legal_agent.wake()
    return {"id": number}


def order_agent_review(request):
    return _order_agent("review", lambda number: legal_store.order_agent_review(number, review_subjects.catalog(), actor=request.user["username"], now=clock.utc_now(), today=clock.today()),
                        _review_id(request))


def order_agent_interpretation(request):
    return _order_agent("interpretation", lambda act_id, key: legal_store.order_agent_interpretation(act_id, key, actor=request.user["username"], now=clock.utc_now(), today=clock.today()),
                        *request.params)


def _decide_finding(request, outcome, reason="", seen=()):
    number = _legal_number(request, request.params[0], "Befund nicht gefunden.")
    try:
        legal_store.decide_finding(number, outcome, review_subjects.catalog(), reason=reason, seen=seen, actor=request.user["username"], now=clock.utc_now(), today=clock.today())
    except LookupError as error:
        raise NotFound(str(error)) from None
    return {"id": number}


def release_finding(request):
    return _decide_finding(request, "released", seen=_seen(request))


def reject_finding(request):
    return _decide_finding(request, "rejected", _rejection(request))


def _opinions():
    return opinions.overview(legal_store.opinion_threads(opinions.subjects(), clock.today()), legal_opinions.obstacles())


def legal_opinions_overview(request):
    return _opinions() | {"can_decide": "legal" in request.user["roles"]}


def legal_opinion(request):
    code = request.params[0]
    if code not in opinions.SCOPES:
        raise NotFound("Gutachten nicht gefunden.")
    threads = legal_store.opinion_threads(opinions.subjects(), clock.today())
    return opinions.details(code, threads, legal_opinions.obstacles([code]).get(code, "")) | {"can_decide": "legal" in request.user["roles"]}


def technical_opinions(_):
    """Stufe und Kurzantwort je Gutachten. Volltexte und Belege gehören zur internen Steuerung."""
    data = _opinions()
    return {"notice": data["notice"], "levels": data["levels"], "opinions": [
        {name: item[name] for name in ("code", "title", "kind", "state", "short_answer", "levels", "events")} for item in data["opinions"]]}


def _decide_opinion(request, outcome, reason="", seen=()):
    number = _legal_number(request, request.params[0], "Gutachten nicht gefunden.")
    try:
        legal_store.decide_opinion(number, outcome, opinions.subjects(), reason=reason, seen=seen, actor=request.user["username"], now=clock.utc_now(), today=clock.today())
    except LookupError as error:
        raise NotFound(str(error)) from None
    return {"id": number}


def release_opinion(request):
    return _decide_opinion(request, "released", seen=_seen(request))


def reject_opinion(request):
    return _decide_opinion(request, "rejected", _rejection(request))


def accounts(request):
    """Eine Portalsperre aus dem Vertragsbestand wird ohne ihren Grund angezeigt."""
    return {"accounts": [dict(user, portal_locked=applications.portal_locked(user["customer_id"]))
                         for user in auth.list_users()]}


def accounts_history(request):
    return {"events": auth.account_history()}


def customer_choices(request):
    """Nur Name und ID: Die Kontenverwaltung braucht keine weiteren Kundendaten."""
    with open_store() as db:
        return {"customers": [{"id": c["id"], "name": f"{c['first_name']} {c['last_name']}"}
                              for c in customer_repository.list_customers(db)]}


def _account(request):
    data = request.data("Kontodaten werden benötigt.")
    return data, data.get("username")


def _known_customer(customer_id):
    if customer_id and customer_id not in {c["id"] for c in customer_choices(None)["customers"]}:
        raise ValueError("Kunde nicht gefunden.")
    return customer_id or None


def personnel_file(request):
    return personnel_store.overview()


def import_personnel(request):
    return {"changed": personnel_store.import_file(_fields(request, ("people",))["people"], request.user["username"])}


def create_account(request):
    data, username = _account(request)
    auth.create_user(username, data.get("password"), data.get("roles"), _known_customer(data.get("customer_id")),
                     actor=request.user["username"], must_change=True, second_person=True)
    return {"username": username}


def change_account_roles(request):
    data, username = _account(request)
    auth.set_roles(username, data.get("roles"), _known_customer(data.get("customer_id")),
                   actor=request.user["username"], second_person=True)
    return {"username": username}


def confirm_account_right(request):
    data, username = _account(request)
    return {"username": username, "state": auth.confirm_right(username, data.get("role"), request.user["username"])}


def disable_account(request):
    _, username = _account(request)
    auth.disable_user(username, actor=request.user["username"])
    return {"username": username}


def enable_account(request):
    _, username = _account(request)
    auth.enable_user(username, actor=request.user["username"])
    return {"username": username}


def reset_account_password(request):
    data, username = _account(request)
    if username == request.user["username"]:
        raise ValueError("Das eigene Passwort bitte über „Passwort ändern“ setzen.")
    auth.reset_password(username, data.get("password"), actor=request.user["username"])
    return {"username": username}


def reset_account_second_factor(request):
    _, username = _account(request)
    return {"username": username, "state": auth.reset_second_factor(username, request.user["username"])}


HANDLERS = {name: value for name, value in globals().items() if callable(value)}
HANDLERS["applications"] = applications_
