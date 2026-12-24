"""Führt die im Produkt definierten Folgen eines Geschäftsvorfalls in der laufenden Transaktion aus."""
import json
from dataclasses import dataclass

from . import events, projections, settlement
from .store import encode
from ..modules.documents import service as documents
from ..modules.policies import endorsements


@dataclass
class Context:
    policy_id: str
    recorded: str
    snapshot: dict  # Vertragsstand nach dem Vorfall
    previous: bool = False  # Ein früheres Vertragsende wird ersetzt
    version_id: int | None = None
    change: dict | None = None  # Auslösende Kundenänderung: birth_date, reason, customer_version_id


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


HANDLERS = {
    "end_contract": _end_contract,
    "confirm_cancellation": _confirm_cancellation,
    "insurer_cancellation_letter": _insurer_cancellation_letter,
    "settle_premium": _settle_premium,
    "reprice_birth_date": _reprice_birth_date,
    "endorsement_letters": _endorsement_letters,
}


def apply(db, event, context):
    for code in event.consequences:
        HANDLERS[code](db, context)
    return dict(context.snapshot, version_id=context.version_id)
