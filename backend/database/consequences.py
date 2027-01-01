"""Führt die im Produkt definierten Folgen eines Geschäftsvorfalls in der laufenden Transaktion aus."""
import json
from dataclasses import dataclass, field
from decimal import Decimal

from . import cancellation_journal, case_store, clock, events, holder_requests, payout_store, proceeding_opening, projections, refund_store, settlement, tariff_requests
from .rules_store import _decision, _reference_calculation
from .store import encode
from ..modules.billing import cures, installments, mandates, payments
from ..modules.billing import service as billing
from ..modules.claims import advances, decisions as claim_decisions, demands, dialogue, payments as claim_payments, repository as claims, reserves, service as claim_service
from ..modules.customers import deaths, identity, portal_access
from ..modules.customers.service import ADDRESS_FIELDS
from ..modules.disputes import proceedings
from ..modules.documents import service as documents
from ..modules.policies import adjustments, endorsements, holders, renewals, tariffs, withdrawals
from ..modules.products.business_events import CONSEQUENCES
from ..modules.products.catalog import product_version


RESCISSION = "first_premium_rescission"


@dataclass
class Context:
    policy_id: str | None  # ``None``: Zum Antrag besteht noch kein Vertrag
    recorded: str
    snapshot: dict  # Vertragsstand nach dem Vorfall
    previous: bool = False  # Ein früheres Vertragsende wird ersetzt
    version_id: int | None = None
    change: dict | None = None  # Angaben des auslösenden Vorgangs
    document_id: str | None = None  # Zuletzt erstelltes Schreiben, auf das sich eine Folge bezieht
    code: str | None = None  # Schlüssel des Vorfalls, zugleich Anlass der Vertragsbewegung
    decided: dict = field(default_factory=dict)  # Je Begründung die gespeicherten Entscheidungen, zu denen sie gehört


def _issue_contract(db, context):
    policy_id, recorded, snapshot, change = context.policy_id, context.recorded, context.snapshot, context.change
    application = change["application"]
    db.execute("""
        INSERT INTO issued_policies
        (id, application_id, customer_id, technical_valid_from, business_valid_from, business_valid_to)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (policy_id, application["id"], application["customer_id"], recorded, application["effective_at"],
          application["effective_until"]))
    context.version_id = db.execute("""
        INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, change_code)
        VALUES (?, 'issue', ?, ?, ?, ?)
    """, (policy_id, recorded, snapshot["effective_at"], encode(snapshot), context.code)).lastrowid
    events.record(db, policy_id, context.version_id, snapshot, "PolicyIssued", "regular", recorded)
    projections.refresh_intervals(db, policy_id)
    _decision(db, application["id"], application["effective_at"], application["effective_until"], change["rule"], "issued",
              "Police wurde dem Kunden zugeordnet und erstellt.", change["details"])


def _policy_letter(db, context):
    quote = context.change["application"]["quote"]
    document_id = documents.create_policy_document(
        db, context.snapshot, quote, context.change["holder"], context.recorded, product_version(quote["product"], quote["version"]),
        context.change["frequency"], withdrawals.early_start_agreed(db, context.change["application"]["id"]))
    withdrawals.instruct(db, context.policy_id, document_id, context.recorded)


def _invite_to_portal(db, context):
    """Nur der Auftrag gehört zum Vertragsschluss. Code und Schreiben folgen danach, siehe ``access_store.send``."""
    portal_access.order(db, context.policy_id, context.change["application"]["customer_id"], "contract", context.recorded)


def _first_invoice(db, context):
    invoice = billing.create_premium_invoice(db, context.snapshot, context.change["application"]["quote"], context.recorded)
    documents.create_invoice_document(db, invoice, context.change["holder"])


def _revoke_application(db, context):
    change = context.change
    application = change["application"]
    _decision(db, application["id"], application["effective_at"], application["effective_until"], change["rule"], "revoked",
              "Neugeschäftsantrag widerrufen.", {"request_id": change["request_id"], "ruleset": change["terms"].version})


def _revoke_contract(db, context):
    policy_id, recorded, change = context.policy_id, context.recorded, context.change
    latest = {row["change_key"]: row for row in db.execute(
        "SELECT * FROM policy_versions WHERE policy_id = ? ORDER BY recorded_at, id", (policy_id,))}
    start = change["covered_until"] or latest["issue"]["effective_at"]
    change["released"] = []
    for key, row in latest.items():
        if key != "issue" and row["operation"] == "upsert" and row["effective_at"] >= start:
            planned = db.execute("SELECT customer_id FROM policy_changes WHERE id = ? AND kind = 'holder'", (key,)).fetchone()
            change["released"] += [planned[0]] if planned else []
            db.execute("""
                INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, operation, change_code)
                VALUES (?, ?, ?, ?, ?, 'withdraw', ?)
            """, (policy_id, key, recorded, row["effective_at"], row["snapshot"], context.code))
    issue, reason = latest["issue"], change["reason"]
    context.snapshot = dict(_reference_calculation(db, json.loads(issue["snapshot"])), status="revoked", recorded_at=recorded, effective_at=start,
                            revocation_reason=reason.label, revocation_reason_code=reason.code,
                            reason_catalog_version=change["reason_catalog"].version, termination_ruleset=change["terms"].version)
    context.version_id = db.execute("""
        INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, change_code)
        VALUES (?, 'application_revocation', ?, ?, ?, ?)
    """, (policy_id, recorded, start, encode(context.snapshot), context.code)).lastrowid
    events.record(db, policy_id, context.version_id, context.snapshot, "PolicyApplicationRevoked", "regular", recorded)
    projections.refresh_intervals(db, policy_id)


def _order_refund(db, context):
    context.change["refund"] = refund_store.ensure(db, context.policy_id, context.recorded, context.change["received_at"])


def _withdrawal_letters(db, context):
    change = context.change
    documents.create_withdrawal_document(db, context.policy_id, change["received_at"], change["covered_until"],
                                         withdrawals.early_start_agreed(db, change["application"]["id"]), change["refund"],
                                         settlement.recipient(db, change["application"]["customer_id"]), context.recorded)
    for customer_id in change["released"]:
        documents.create_transfer_reversal_document(db, context.policy_id, settlement.recipient(db, customer_id), context.recorded)


def _withdraw_cancellation(db, context):
    context.snapshot = cancellation_journal.withdraw(db, context.policy_id, context.change["cancellation"], context.recorded,
                                                     context.change.get("restored"), context.code)
    context.version_id = context.snapshot["version_id"]


def _reinstatement_letter(db, context):
    restored = context.change.get("restored")
    documents.create_reinstatement_document(db, context.policy_id, context.change["cancellation"]["effective_at"],
                                            settlement.holder(db, context.policy_id), context.recorded, restored and restored["effective_at"])


def _endorse(db, context, kind, **options):
    change = context.change
    change["result"] = endorsements.add(db, context.policy_id, kind, context.snapshot["effective_at"], change["values"],
                                        change["reason"], change_code=context.code, **options)
    context.recorded, context.version_id = change["result"]["recorded_at"], change["result"]["version_id"]


def _change_address(db, context):
    _endorse(db, context, "address", customer_version_id=context.change["customer_version_id"], allow_inactive=True)


def _change_household(db, context):
    _endorse(db, context, "family")


def _end_contract(db, context):
    policy_id, recorded = context.policy_id, context.recorded
    db.execute("""
        INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, change_code)
        VALUES (?, 'cancellation', ?, ?, ?, ?)
    """, (policy_id, recorded, context.snapshot["effective_at"], encode(context.snapshot), context.code))
    cancellation_journal.refresh(db, policy_id, recorded, context.code)
    revised = db.execute("""
        SELECT id, snapshot FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation'
        ORDER BY recorded_at DESC, id DESC LIMIT 1
    """, (policy_id,)).fetchone()
    context.version_id, context.snapshot = revised["id"], json.loads(revised["snapshot"])
    events.record(db, policy_id, context.version_id, context.snapshot, "PolicyCancelled",
                  "correction" if context.previous or context.snapshot.get("cancelled_by") == "death" else "regular", recorded)


def _confirm_cancellation(db, context):
    documents.create_cancellation_document(db, context.policy_id, context.snapshot,
                                           settlement.holder(db, context.policy_id), context.recorded,
                                           updated=context.previous)


def _insurer_cancellation_letter(db, context):
    context.document_id = documents.create_insurer_cancellation_document(
        db, context.policy_id, context.snapshot, settlement.holder(db, context.policy_id), context.recorded,
        cure=(context.change or {}).get("cure"), rescission=context.code == RESCISSION, reason=(context.change or {}).get("reason"))


def _offer_cure(db, context):
    cures.offer(db, context.policy_id, context.change["request_id"], context.document_id, context.change["cure"], context.recorded,
                rescission=context.code == RESCISSION)


def _cure_letter(db, context):
    restored = context.change.get("restored")
    cancellation = context.change["cancellation"]
    documents.create_cure_document(db, context.policy_id, cancellation["effective_at"], restored and restored["effective_at"],
                                   settlement.holder(db, context.policy_id), context.recorded, rescission=cancellation["change_code"] == RESCISSION)


def _adjust_disclosed_risk(db, context):
    """Richtige Angabe ab dem Tag der Regel, auch nach einer Kündigung. Den Beitrag davor und danach nennt das Schreiben."""
    change = context.change
    _endorse(db, context, "birth_date" if "birth_date" in change["values"] else "family", customer_version_id=change["customer_version_id"], allow_inactive=True)


def _disclosure_letter(db, context):
    """``compose`` liefert Art, Titel und Zeilen zum neuen Vertragsstand."""
    context.document_id = documents.create_disclosure_document(
        db, context.policy_id, *context.change["compose"](db), settlement.holder(db, context.policy_id), context.recorded)
    context.change["document_id"] = context.document_id


def _settle_premium(db, context):
    settlement.settle(db, context.policy_id, context.recorded)


def _reprice_birth_date(db, context):
    result = endorsements.add(db, context.policy_id, "birth_date", context.snapshot["effective_at"],
                              {"birth_date": context.change["birth_date"]}, context.change["reason"],
                              context.change["customer_version_id"], allow_inactive=True)
    context.recorded, context.version_id = result["recorded_at"], result["version_id"]


def _endorsement_letters(db, context):
    settlement.endorsement_letters(db, context.policy_id, context.recorded)


def _transfer_contract(db, context):
    change = context.change
    result = endorsements.add(db, context.policy_id, "holder", context.snapshot["effective_at"], change["features"],
                              "Wechsel des Versicherungsnehmers", customer_id=change["customer_id"], change_code=context.code)
    context.recorded, context.version_id, context.snapshot = result["recorded_at"], result["version_id"], result["snapshot"]
    change["change_id"] = result["change_id"]
    holder_requests.record(db, context.policy_id, context.code, change, "accepted", context.recorded,
                           context.snapshot["effective_at"], result["change_id"])


def _change_tariff(db, context):
    change = context.change
    result = endorsements.change_tariff(db, context.policy_id, change["effective_at"], change["version"],
                                        change["reason"] or "Tarifwechsel")
    context.recorded, context.version_id, context.snapshot = result["recorded_at"], result["version_id"], result["snapshot"]
    tariff_requests.record(db, context.policy_id, change, context.recorded, result["change_id"])


def _agree_payment_frequency(db, context):
    change = context.change
    installments.agree(db, context.policy_id, change["frequency"], change["rules"], context.snapshot["effective_at"],
                       change["actor"], context.recorded, change["reason"])


def _payment_frequency_letter(db, context):
    change = context.change
    documents.create_payment_frequency_document(
        db, context.policy_id, change["frequency"], context.snapshot["effective_at"],
        change["rules"].surcharge(change["frequency"]), settlement.holder(db, context.policy_id), context.recorded)


def _store_mandate(db, context):
    change = context.change
    context.snapshot = mandates.grant(db, context.policy_id, change["customer_id"], change["account_holder"],
                                      change["iban"], change["actor"], context.recorded)


def _mandate_letter(db, context):
    documents.create_mandate_document(db, context.policy_id, context.snapshot,
                                      settlement.holder(db, context.policy_id), context.recorded)


def _end_mandate(db, context):
    context.snapshot = mandates.revoke(db, context.policy_id, context.change["reason"], context.change["actor"],
                                       context.recorded)


def _mandate_revocation_letter(db, context):
    documents.create_mandate_document(db, context.policy_id, context.snapshot,
                                      settlement.holder(db, context.policy_id), context.recorded, revoked=True)


def _pause_dunning(db, context):
    deaths.restrict(db, context.change["report"]["id"], "dunning", context.recorded, context.policy_id)


def _suspend_mandate(db, context):
    deaths.restrict(db, context.change["report"]["id"], "mandate", context.recorded, context.policy_id)


def _lock_portal_access(db, context):
    deaths.restrict(db, context.change["report"]["id"], "portal", context.recorded)


def _death_letter(db, context):
    report = context.change["report"]
    deceased = settlement.recipient(db, report["customer_id"])
    documents.create_death_letter(
        db, context.policy_id, {field: report["contact_" + field] for field in ADDRESS_FIELDS}, deceased,
        context.snapshot["effective_at"], context.snapshot["status"] == "active",
        payments.account(db, context.policy_id, clock.business_day(context.recorded), deceased["id"]), context.recorded)


def _restore_contract(db, context):
    """Hebt das Ergebnis einer Todesfallmeldung auf. Bei einer Fortführung auch alles, was die neuen Kunden veranlasst haben."""
    policy_id, recorded, change = context.policy_id, context.recorded, context.change
    contract, current = change["contract"], cancellation_journal.current_cancellation(db, policy_id)
    if contract["change_id"]:
        since = db.execute("SELECT recorded_at FROM policy_changes WHERE id = ?", (contract["change_id"],)).fetchone()[0]
        owners = holders.change_owners(db, policy_id)
        rows = [row for row in db.execute(
            "SELECT id, kind, customer_id FROM policy_changes WHERE policy_id = ? AND recorded_at >= ? ORDER BY recorded_at, rowid",
            (policy_id, since)) if row["kind"] not in ("renewal", "adjustment") and not holders.same(db, owners[row["id"]], change["report"]["customer_id"])]
        change["released"] = list(dict.fromkeys(row["customer_id"] for row in rows if row["customer_id"]))
        endorsements.withdraw(db, [row["id"] for row in rows], change["reason"], change["actor"], recorded)
        installments.restore_terms(db, policy_id, since, change["actor"], recorded, change["reason"])
    restored = contract["previous_version_id"] and db.execute(
        "SELECT * FROM policy_versions WHERE id = ?", (contract["previous_version_id"],)).fetchone()
    if current:
        cancellation_journal.withdraw(db, policy_id, current, recorded, restored, context.code)
    else:
        cancellation_journal.refresh(db, policy_id, recorded, context.code)
    change["restored_end"] = restored["effective_at"] if restored else None


def _death_retraction_letters(db, context):
    change = context.change
    documents.create_death_retraction_document(
        db, context.policy_id, settlement.recipient(db, change["report"]["customer_id"]), change["restored_end"], context.recorded)
    for customer_id in change.get("released", ()):
        documents.create_transfer_reversal_document(
            db, context.policy_id, settlement.recipient(db, customer_id), context.recorded)


def _renew_contract(db, context):
    """Verlängert den Vertrag und übernimmt gemeldete Umzüge, die erst im neuen Zeitraum gelten."""
    policy_id, change, end = context.policy_id, context.change, context.snapshot["effective_at"]
    result = endorsements.renew(db, policy_id, end, change["until"], "Vertragsverlängerung")
    renewals.record(db, policy_id, change["customer_id"], "renewed", end, change, result["recorded_at"],
                    result["change_id"], change["until"])
    context.version_id, context.snapshot = result["version_id"], result["snapshot"]
    change["steps"] = [result["recorded_at"]]
    for day, address, version_id in identity.planned_changes(
            db, identity.canonical(db, change["customer_id"]), endorsements.ADDRESS, end, change["until"]):
        # Ein im neuen Zeitraum geplanter Wechsel ist vor der Verlängerung nicht möglich, der Kunde bleibt derselbe.
        moved = endorsements.add(db, policy_id, "address", day, address, "Gemeldeter Umzug", version_id)
        change["steps"].append(moved["recorded_at"])
    context.recorded = change["steps"][-1]


def _renewal_letter(db, context):
    for recorded in context.change["steps"]:
        settlement.endorsement_letters(db, context.policy_id, recorded)


def _bill_renewal(db, context):
    context.change["invoices"] = settlement.follow_up(db, context.policy_id, context.change["today"], context.recorded)


def _adjust_premium(db, context):
    policy_id, change = context.policy_id, context.change
    result = endorsements.adjust_premium(db, policy_id, change["effective_at"], change["adjustment"]["id"],
                                         change["adjustment"]["reason"])
    context.recorded, context.version_id = result["recorded_at"], result["version_id"]
    if result["version_id"] is not None:
        context.snapshot = result["snapshot"]
        if tariffs.calculation(db, result["snapshot"])["quote"]["premium"] != change["premium"]:
            raise ValueError("Der angepasste Beitrag weicht von der Prüfung ab.")
    change["change_id"] = result["change_id"]
    adjustments.record(db, policy_id, change["adjustment"], change, "adjusted", context.recorded, result["change_id"])


def _reverse_adjustment(db, context):
    """Nimmt die Anpassung zurück. Spätere Vertragsstände werden ohne sie neu berechnet."""
    change = context.change
    endorsements.withdraw(db, [change["change_id"]], change["reason"], change["actor"], context.recorded)
    endorsements.rebuild(db, context.policy_id, context.recorded, context.code)


def _adjustment_letter(db, context):
    settlement.adjustment_letter(db, context.policy_id, context.change["change_id"], context.change["premium"], context.recorded)
    settlement.endorsement_letters(db, context.policy_id, context.recorded)



def _open_claim(db, context):
    change = context.change
    change["claim_id"] = claims.create(db, change["customer_id"], change["report"], change["channel"], change["actor"],
                                       context.recorded)
    change["kinds"] = {claims.add_item(db, change["claim_id"], item, change["channel"], change["actor"], context.recorded):
                       item.damage_kind for item in change["report"].items}


def _add_claim_item(db, context):
    change = context.change
    item_id = claims.add_item(db, change["claim_id"], change["item"], change["channel"], change["actor"], context.recorded)
    change["kinds"] = {item_id: change["item"].damage_kind}


def _assign_claim_contract(db, context):
    change = context.change
    change["assignment_id"] = claims.assign(db, change["claim_id"], context.policy_id, context.snapshot["effective_at"],
                                            change["reason"], change["actor"], context.recorded)


def _assess_claim_items(db, context):
    """``kinds`` nennt die zu prüfenden Teilschäden mit ihrer Schadenart."""
    change, day = context.change, context.snapshot["effective_at"]
    corrected, transcripts = change.get("corrected", ()), claims.dialogues(db, change["kinds"])
    for item_id, kind in change["kinds"].items():
        said, source = claims.reported(db, item_id), dialogue.completed(transcripts[item_id])
        kind, assessment, finding = claim_service.examine(db, context.policy_id, change["customer_id"], day, (kind, said["damage_kind"]),
                                                          source and source["facts"], said["estimated_amount"], item_id in corrected)
        claims.assess(db, item_id, change["assignment_id"], day, kind, assessment, change["actor"], context.recorded, finding, source)


def _add_dialogue_entry(db, context):
    change = context.change
    claims.record_answer(db, change["item_id"], change["entry"], change["channel"], change["actor"], context.recorded)


def _confirm_claim_coverage(db, context):
    change = context.change
    claims.assess(db, change["item_id"], change["assignment_id"], context.snapshot["effective_at"], change["kind"], change["assessment"],
                  change["actor"], context.recorded, change["finding"])


def _claim_coverage_letter(db, context):
    """Nur wenn sich für den Kunden Schadenart, Deckung oder Entscheidung ändern."""
    def told(claim):
        return next((item["damage_kind"], item["outcome"], item["decision_reason"]) for item in claim["items"] if item["id"] == context.change["item_id"])

    previous = context.change["previous"]
    decided = next(item["decision"] or item["advance"] for item in previous["items"] if item["id"] == context.change["item_id"])
    if decided or told(claims.get(db, context.change["claim_id"])) != told(previous):
        _claim_letter(db, context, "coverage")


def _update_claim_reserves(db, context):
    update_claim_reserves(db, context.change["claim_id"], context.change["actor"], context.recorded)


def update_claim_reserves(db, claim_id, actor, recorded):
    """Speichert nur Reserven, die sich geändert haben."""
    claim = claims.get(db, claim_id)
    rules = tariffs.at(db, claim["policy_id"], claim["occurred_on"]).reserve_rules
    for item in claim["items"]:
        reserve, known = reserves.required(rules, item), item["reserve"]
        if known is None or any(known[key] != value for key, value in reserve.items()):
            claims.reserve(db, item, reserve, actor, recorded)


def _claim_letter(db, context, occasion):
    claim = claims.get(db, context.change["claim_id"])
    rules = tariffs.at(db, claim["policy_id"], claim["occurred_on"]).claim_rules
    items = [dict(item, label=rules.kind(item["damage_kind"]).label) for item in claim["items"]
             if occasion not in ("item", "coverage") or item["id"] in (context.change.get("kinds") or (context.change["item_id"],))]
    concerned = {item["id"] for item in items}
    revoked = occasion in ("assignment", "coverage") and any(item["decision"] or item["advance"] for item in context.change["previous"]["items"] if item["id"] in concerned)
    documents.create_claim_document(db, claim, items, settlement.recipient(db, claim["customer_id"]), context.recorded, occasion,
                                    revoked=revoked)


def _open_claim_defence(db, context):
    change = context.change
    change["proceeding_id"] = proceeding_opening.start(db, change["owner"], "defence", change["details"], change["actor"], context.recorded, item_ids=change["item_ids"])


def _claim_defence_letter(db, context):
    change = context.change
    claim, item = claims.get(db, change["claim_id"]), proceedings.find(db, change["proceeding_id"])
    concerned = [part for part in claim["items"] if part["id"] in change["item_ids"]]
    limits = {part["coverage_id"]: part["coverage_limit"] for part in concerned}
    limit = None if None in limits.values() else str(sum(map(Decimal, limits.values())))
    exceeded = item["claimed_amount"] and limit and Decimal(item["claimed_amount"]) > Decimal(limit)
    recipient, contact = settlement.reachable(db, claim["customer_id"])
    documents.create_defence_opening(db, claim, dict(item, kind_label=proceedings.told_kind(item)), [part["position"] for part in concerned],
                                     (item["claimed_amount"], limit, concerned[0]["currency"]) if exceeded else None, recipient, context.recorded, internal=contact)


def _claim_receipt(db, context):
    _claim_letter(db, context, "report")


def _claim_item_receipt(db, context):
    _claim_letter(db, context, "item")


def _claim_assignment_letter(db, context):
    def told(claim):
        return (claim["policy_id"], claim["occurred_on"],
                [(item["damage_kind"], item["outcome"], item["decision_reason"]) for item in claim["items"]])

    previous = context.change["previous"]
    if any(item["decision"] or item["advance"] for item in previous["items"]) or told(claims.get(db, context.change["claim_id"])) != told(previous):
        _claim_letter(db, context, "assignment")


def _start_claim_review(db, context):
    claims.start_review(db, context.change["claim_id"], context.change["actor"], context.recorded)


def _decide_claim_items(db, context):
    change = context.change
    currencies = {item["position"]: item["currency"] for item in change["previous"]["items"]}
    for decision in change["decisions"]:
        number = claims.decide(db, decision, currencies[decision.position], change["actor"], context.recorded)
        context.decided[decision.position] = [{"claim_decision_id": number}]


def _record_case_reason(db, context):
    """Einspruch, Urteil und Umsetzung eines Verfahrens begründen selbst, dort fehlt ``basis``."""
    basis = (context.change or {}).get("basis")
    if basis:
        case_store.record(db, basis, context.decided or {None: [{"request_id": context.change["request_id"]}]}, context.change["actor"], context.recorded)


def _record_advance_request(db, context):
    change = context.change
    advances.request(db, change["claim_id"], change["channel"], change["actor"], context.recorded)


def _answer_advance_request(db, context):
    change = context.change
    currencies = {item["position"]: item["currency"] for item in change["previous"]["items"]}
    for decision in change["decisions"]:
        claims.decide(db, decision, currencies[decision.position], change["actor"], context.recorded, advance=True)
    number = advances.answer(db, change["request_id"], change["outcome"], change["ground"], change["reason"], change["actor"], context.recorded)
    context.decided[None] = [{"advance_answer_id": number}]


def _claim_advance_letter(db, context):
    change, claim = context.change, claims.get(db, context.change["claim_id"])
    rules = tariffs.at(db, claim["policy_id"], claim["occurred_on"]).claim_rules
    positions = {decision.position for decision in change["decisions"]}
    items = [dict(item, label=rules.kind(item["damage_kind"]).label) for item in claim["items"] if item["position"] in positions]
    documents.create_claim_advance_document(db, claim, items, advances.GROUNDS.get(change["ground"]), change["reason"],
                                            settlement.recipient(db, claim["customer_id"]), context.recorded)


def _claim_decision_letter(db, context):
    claim, previous = claims.get(db, context.change["claim_id"]), context.change["previous"]
    rules = tariffs.at(db, claim["policy_id"], claim["occurred_on"]).claim_rules
    replaced = {item["position"] for item in previous["items"] if item["decision"]}
    positions = {decision.position for decision in context.change["decisions"]}
    items = [dict(item, label=rules.kind(item["damage_kind"]).label, replaced=item["position"] in replaced,
                  decision=dict(item["decision"], label=claim_decisions.OUTCOMES[item["decision"]["outcome"]]))
             for item in claim["items"] if item["position"] in positions]
    documents.create_claim_decision_document(db, claim, items, settlement.recipient(db, claim["customer_id"]), context.recorded,
                                             automatic=context.change.get("automatic", False))


def _record_claim_demand(db, context):
    change = context.change
    demands.record(db, change["claim"], change["demand"], change["actor"], context.recorded)


def _propose_claim_payment(db, context):
    change = context.change
    claim_payments.propose(db, change["item"], change["recipient"], change["actor"], context.recorded)


def _pay_claim_item(db, context):
    change = context.change
    payout_store.order_claim_payment(db, change["claim"], change["payment"], change["actor"], context.recorded)
    claim_payments.decide(db, change["payment"]["id"], "approved", None, change["actor"], context.recorded)


def _claim_payment_letter(db, context):
    claim = claims.get(db, context.change["claim_id"])
    documents.create_claim_payment_document(db, claim, context.change["item"], context.change["payment"],
                                            settlement.recipient(db, claim["customer_id"]), context.recorded)


def _book_claim_repayment(db, context):
    change = context.change
    claim_payments.repay(db, change["item"], change["amount"], change["actor"], context.recorded)


def _waive_claim_reclaim(db, context):
    change = context.change
    claim_payments.repay(db, change["item"], change["amount"], change["actor"], context.recorded, "waiver")


def _reject_claim_payment(db, context):
    change = context.change
    claim_payments.decide(db, change["payment"]["id"], "rejected", change["reason"], change["actor"], context.recorded)


def _add_claim_statement(db, context):
    change = context.change
    claims.supplement(db, change["claim_id"], change["description"], change["channel"], change["actor"], context.recorded)


def _add_claim_note(db, context):
    claims.note(db, context.change["claim_id"], context.change["content"], context.change["actor"], context.recorded)


HANDLERS = {
    "record_case_reason": _record_case_reason,
    "issue_contract": _issue_contract,
    "policy_letter": _policy_letter,
    "first_invoice": _first_invoice,
    "invite_to_portal": _invite_to_portal,
    "revoke_application": _revoke_application,
    "revoke_contract": _revoke_contract,
    "order_refund": _order_refund,
    "withdrawal_letters": _withdrawal_letters,
    "withdraw_cancellation": _withdraw_cancellation,
    "reinstatement_letter": _reinstatement_letter,
    "change_address": _change_address,
    "change_household": _change_household,
    "reject_claim_payment": _reject_claim_payment,
    "add_claim_statement": _add_claim_statement,
    "add_claim_note": _add_claim_note,
    "end_contract": _end_contract,
    "confirm_cancellation": _confirm_cancellation,
    "insurer_cancellation_letter": _insurer_cancellation_letter,
    "offer_cure": _offer_cure,
    "cure_letter": _cure_letter,
    "adjust_disclosed_risk": _adjust_disclosed_risk,
    "disclosure_letter": _disclosure_letter,
    "settle_premium": _settle_premium,
    "reprice_birth_date": _reprice_birth_date,
    "endorsement_letters": _endorsement_letters,
    "transfer_contract": _transfer_contract,
    "holder_change_letters": _endorsement_letters,
    "change_tariff": _change_tariff,
    "agree_payment_frequency": _agree_payment_frequency,
    "payment_frequency_letter": _payment_frequency_letter,
    "store_mandate": _store_mandate,
    "mandate_letter": _mandate_letter,
    "end_mandate": _end_mandate,
    "mandate_revocation_letter": _mandate_revocation_letter,
    "pause_dunning": _pause_dunning,
    "suspend_mandate": _suspend_mandate,
    "lock_portal_access": _lock_portal_access,
    "death_letter": _death_letter,
    "restore_contract": _restore_contract,
    "death_retraction_letters": _death_retraction_letters,
    "renew_contract": _renew_contract,
    "renewal_letter": _renewal_letter,
    "bill_renewal": _bill_renewal,
    "adjust_premium": _adjust_premium,
    "reverse_adjustment": _reverse_adjustment,
    "adjustment_letter": _adjustment_letter,
    "open_claim": _open_claim,
    "add_claim_item": _add_claim_item,
    "assign_claim_contract": _assign_claim_contract,
    "assess_claim_items": _assess_claim_items,
    "add_dialogue_entry": _add_dialogue_entry,
    "confirm_claim_coverage": _confirm_claim_coverage,
    "claim_coverage_letter": _claim_coverage_letter,
    "update_claim_reserves": _update_claim_reserves,
    "open_claim_defence": _open_claim_defence,
    "claim_defence_letter": _claim_defence_letter,
    "claim_receipt": _claim_receipt,
    "claim_item_receipt": _claim_item_receipt,
    "claim_assignment_letter": _claim_assignment_letter,
    "start_claim_review": _start_claim_review,
    "decide_claim_items": _decide_claim_items,
    "record_claim_demand": _record_claim_demand,
    "record_advance_request": _record_advance_request,
    "answer_advance_request": _answer_advance_request,
    "claim_advance_letter": _claim_advance_letter,
    "claim_decision_letter": _claim_decision_letter,
    "propose_claim_payment": _propose_claim_payment,
    "pay_claim_item": _pay_claim_item,
    "claim_payment_letter": _claim_payment_letter,
    "book_claim_repayment": _book_claim_repayment,
    "waive_claim_reclaim": _waive_claim_reclaim,
}


def apply(db, event, context, *, ended=False):
    """``ended``: Der Vertrag ist für den Kunden schon beendet, nur dafür vorgesehene Folgen treten ein."""
    context.code = event.code
    for code in event.consequences:
        if context.policy_id is None and not CONSEQUENCES[code].without_contract:
            continue
        if not ended or CONSEQUENCES[code].after_end:
            HANDLERS[code](db, context)
    return dict(context.snapshot, version_id=context.version_id)
