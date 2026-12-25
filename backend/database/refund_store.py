"""Erstattung nach einem Widerruf: Auftrag anlegen, Konto benennen und auszahlen, ohne Einwirkung von Mitarbeitenden."""
from contextlib import closing
from decimal import Decimal

from . import clock, settlement
from .store import open_store
from ..modules.billing import payments, refunds
from ..modules.documents import service as documents
from ..modules.policies import holders, withdrawals

ACTOR = "Tageslauf"


def ensure(db, policy_id, recorded, received_at=None):
    """Legt für ein Guthaben zu einem widerrufenen Vertrag einen Auftrag an, sofern keiner offen ist."""
    decision = withdrawals.accepted(db, policy_id)
    if decision is None or refunds.open_order(db, policy_id):
        return None
    current = payments.account(db, policy_id, clock.business_day(recorded), decision["customer_id"])
    if not Decimal(current["credit"]):
        return None
    return refunds.create(db, policy_id, current["customer_id"], decision["request_id"], current["credit"], current["currency"],
                          received_at or recorded, recorded)


def after_booking(db, policy_id, booking, recorded):
    """Ein Zahlungseingang nach dem Widerruf wird ebenfalls erstattet."""
    if Decimal(booking["amount"]) > 0:
        _announce(db, policy_id, ensure(db, policy_id, recorded), recorded)


def _announce(db, policy_id, refund, recorded):
    if refund:
        documents.create_refund_document(db, policy_id, refund, settlement.recipient(db, withdrawals.accepted(db, policy_id)["customer_id"]), recorded)


def policies_due(db, today):
    """Offene Aufträge mit Konto und widerrufene Verträge, deren Beitrag noch von Schäden abhängen kann."""
    return sorted({*refunds.policies_open(db), *withdrawals.with_claims(db)})


def process(db, policy_id, today, recorded):
    """Gleicht den Beitrag nach Schadenentscheidungen aus und zahlt das Guthaben aus. Liefert Protokolltexte."""
    settlement.settle(db, policy_id, recorded)
    _announce(db, policy_id, ensure(db, policy_id, recorded), recorded)
    order = refunds.open_order(db, policy_id)
    account = order and refunds.account_of(db, order, today)
    if not account:
        return []
    credit = payments.account(db, policy_id, today, order["customer_id"])["credit"]
    if not Decimal(credit):
        refunds.finish(db, order, None, "Es besteht kein Guthaben mehr.", recorded)
        return [(f"Erstattung {order['id']} ohne Auszahlung erledigt", None)]
    booking = payments.record_payout(db, policy_id, credit, today, recorded, ACTOR, "Erstattung nach Widerruf", order["customer_id"])
    refunds.finish(db, order, booking["id"], "Guthaben ausgezahlt.", recorded)
    documents.create_payout_document(db, policy_id, credit, order["currency"], account, settlement.recipient(db, order["customer_id"]), recorded)
    return [(f"Erstattung {order['id']} ausgezahlt", None)]


def name_refund_account(policy_id, customer_id, account_holder, iban, actor, path=None):
    """Der angemeldete Kunde nennt das Konto. Die Auszahlung folgt mit dem nächsten Tageslauf."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        order, recorded = refunds.open_order(db, policy_id), clock.utc_now()
        if order is None or not holders.same(db, order["customer_id"], customer_id):
            raise ValueError("Für diesen Vertrag ist keine Erstattung offen.")
        refunds.name_account(db, order, account_holder, iban, actor, recorded)
        return refunds.describe(db, order, clock.business_day(recorded))
