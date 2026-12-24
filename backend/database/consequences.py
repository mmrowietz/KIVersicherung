"""Führt die im Produkt definierten Folgen eines Geschäftsvorfalls in der laufenden Transaktion aus."""
import json
from dataclasses import dataclass

from . import events, holder_requests, projections, settlement
from .store import encode
from ..modules.billing import installments, mandates
from ..modules.documents import service as documents
from ..modules.policies import endorsements


@dataclass
class Context:
    policy_id: str
    recorded: str
    snapshot: dict  # Vertragsstand nach dem Vorfall
    previous: bool = False  # Ein früheres Vertragsende wird ersetzt
    version_id: int | None = None
    change: dict | None = None  # Angaben des auslösenden Vorgangs


def _end_contract(db, context):
    policy_id, recorded = context.policy_id, context.recorded
    db.execute("""
        INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot)
        VALUES (?, 'cancellation', ?, ?, ?)
    """, (policy_id, recorded, context.snapshot["effective_at"], encode(context.snapshot)))
    if db.execute("SELECT 1 FROM policy_changes WHERE policy_id = ?", (policy_id,)).fetchone():
        endorsements.rebuild(db, policy_id, recorded)
    revised = db.execute("""
        SELECT id, snapshot FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation'
        ORDER BY recorded_at DESC, id DESC LIMIT 1
    """, (policy_id,)).fetchone()
    context.version_id, context.snapshot = revised["id"], json.loads(revised["snapshot"])
    events.record(db, policy_id, context.version_id, context.snapshot, "PolicyCancelled",
                  "correction" if context.previous else "regular", recorded)
    projections.refresh_intervals(db, policy_id)


def _confirm_cancellation(db, context):
    documents.create_cancellation_document(db, context.policy_id, context.snapshot,
                                           settlement.holder(db, context.policy_id), context.recorded,
                                           updated=context.previous)


def _insurer_cancellation_letter(db, context):
    documents.create_insurer_cancellation_document(db, context.policy_id, context.snapshot,
                                                   settlement.holder(db, context.policy_id), context.recorded)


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
                              "Wechsel des Versicherungsnehmers", customer_id=change["customer_id"])
    context.recorded, context.version_id, context.snapshot = result["recorded_at"], result["version_id"], result["snapshot"]
    holder_requests.record(db, context.policy_id, change, "accepted", context.recorded, context.snapshot["effective_at"],
                           result["change_id"])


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


HANDLERS = {
    "end_contract": _end_contract,
    "confirm_cancellation": _confirm_cancellation,
    "insurer_cancellation_letter": _insurer_cancellation_letter,
    "settle_premium": _settle_premium,
    "reprice_birth_date": _reprice_birth_date,
    "endorsement_letters": _endorsement_letters,
    "transfer_contract": _transfer_contract,
    "holder_change_letters": _endorsement_letters,
    "agree_payment_frequency": _agree_payment_frequency,
    "payment_frequency_letter": _payment_frequency_letter,
    "store_mandate": _store_mandate,
    "mandate_letter": _mandate_letter,
    "end_mandate": _end_mandate,
    "mandate_revocation_letter": _mandate_revocation_letter,
}


def apply(db, event, context):
    for code in event.consequences:
        HANDLERS[code](db, context)
    return dict(context.snapshot, version_id=context.version_id)
