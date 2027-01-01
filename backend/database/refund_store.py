"""Auszahlung von Guthaben: Auftrag anlegen, Konto benennen und auszahlen, ohne Einwirkung von Mitarbeitenden."""
from contextlib import closing
from decimal import Decimal

from . import clock, payout_store, sanctions_store, settlement
from .store import open_store
from ..modules.billing import mandates, payments, refunds
from ..modules.customers import deaths
from ..modules.documents import service as documents
from ..modules.policies import holders, withdrawals

ACTOR = "Tageslauf"


def ensure(db, policy_id, recorded, received_at=None):
    """Legt für ein Guthaben zu einem widerrufenen Vertrag einen Auftrag an, sofern keiner offen ist."""
    decision = withdrawals.accepted(db, policy_id)
    if decision is None or refunds.open_order(db, policy_id, decision["customer_id"]):
        return None
    current = payments.account(db, policy_id, clock.business_day(recorded), decision["customer_id"])
    if not Decimal(current["credit"]):
        return None
    return refunds.create(db, policy_id, current["customer_id"], "withdrawal", decision["request_id"], current["credit"], current["currency"],
                          received_at or recorded, recorded)


def _ensure_others(db, policy_id, today, recorded):
    """Aufträge für jedes andere Guthaben. Nach einem Todesfall klärt eine Person zuerst, wem es zusteht."""
    if withdrawals.accepted(db, policy_id):
        return
    for customer_id in holders.parties(db, policy_id, today):
        if refunds.open_order(db, policy_id, customer_id) or deaths.active(db, customer_id):
            continue
        current = payments.account(db, policy_id, today, customer_id)
        cause = refunds.cause_of(db, policy_id, customer_id, current, today) if Decimal(current["credit"]) else None
        if cause:
            refund = refunds.create(db, policy_id, current["customer_id"], cause, None, current["credit"], current["currency"], recorded, recorded)
            if not refund["account"] or refund["waits_until"]:  # Sonst folgt gleich das Schreiben zur Auszahlung.
                _announce(db, policy_id, refund, customer_id, recorded)


def after_booking(db, policy_id, booking, recorded):
    """Ein Zahlungseingang nach dem Widerruf wird ebenfalls erstattet."""
    decision = withdrawals.accepted(db, policy_id)
    if decision and Decimal(booking["amount"]) > 0:
        _announce(db, policy_id, ensure(db, policy_id, recorded), decision["customer_id"], recorded)


def _announce(db, policy_id, refund, customer_id, recorded):
    if refund:
        documents.create_refund_document(db, policy_id, refund, settlement.recipient(db, customer_id), recorded)


def policies_due(db, today):
    """Verträge mit Guthaben oder offenem Auftrag und widerrufene, deren Beitrag noch von Schäden abhängen kann."""
    return sorted({*refunds.policies_open(db), *withdrawals.with_claims(db)})


def process(db, policy_id, today, recorded):
    """Gleicht den Beitrag nach Schadenentscheidungen aus und zahlt Guthaben aus. Liefert Protokolltexte."""
    decision = withdrawals.accepted(db, policy_id)
    if decision:
        settlement.settle(db, policy_id, recorded)
        _announce(db, policy_id, ensure(db, policy_id, recorded), decision["customer_id"], recorded)
    _ensure_others(db, policy_id, today, recorded)
    return [line for order in refunds.open_orders(db, policy_id) for line in _pay(db, policy_id, order, today, recorded)]


def _pay(db, policy_id, order, today, recorded):
    credit = payments.account(db, policy_id, today, order["customer_id"])["credit"]
    if not Decimal(credit):
        refunds.finish(db, order, None, "Es besteht kein Guthaben mehr.", recorded)
        return [(f"Erstattung {order['id']} ohne Auszahlung erledigt", None)]
    refunds.adopt_mandate(db, order, today, recorded)
    account = refunds.payout_account(db, order, today)
    if not account or refunds.payable_from(account) > today:
        return []
    try:
        booking = payout_store.pay_credit(db, policy_id, credit, today, recorded, ACTOR, f"Guthaben, Anlass: {refunds.CAUSES[order['cause']]}", order["customer_id"], account)
    except sanctions_store.Held:  # Prüfung und Treffer bleiben gespeichert, der nächste Lauf versucht es erneut.
        return []
    refunds.finish(db, order, booking["id"], "Guthaben ausgezahlt.", recorded)
    documents.create_payout_document(db, policy_id, credit, order["currency"], dict(account, iban=mandates.mask_iban(account["iban"])),
                                     settlement.recipient(db, order["customer_id"]), recorded)
    return [(f"Erstattung {order['id']} ausgezahlt", None)]


def name_refund_account(policy_id, customer_id, account_holder, iban, actor, path=None):
    """Der angemeldete Kunde nennt das Konto. Die Auszahlung folgt mit dem nächsten Tageslauf."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        order, recorded = refunds.open_order(db, policy_id, customer_id), clock.utc_now()
        if order is None:
            raise ValueError("Für diesen Vertrag ist keine Erstattung offen.")
        refunds.name_account(db, order, account_holder, iban, actor, recorded)
        return refunds.describe(db, order, clock.business_day(recorded))
