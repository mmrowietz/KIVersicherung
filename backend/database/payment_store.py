"""Transaktionen des Zahlungsjournals. Prüfung und Buchung erfolgen unter derselben Schreibsperre."""
from contextlib import closing

from . import clock
from .clock import effective_date
from .store import open_store
from ..modules.billing import payments


def _book(path, action):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return action(db, clock.utc_now())


def record_payment(policy_id, amount, effective, actor, invoice_id=None, reference=None, path=None):
    effective = effective_date(effective)
    return _book(path, lambda db, recorded: payments.record_receipt(
        db, policy_id, amount, effective, recorded, actor, invoice_id, reference))


def record_payout(policy_id, amount, effective, actor, reason, path=None):
    effective = effective_date(effective)
    return _book(path, lambda db, recorded: payments.record_payout(
        db, policy_id, amount, effective, recorded, actor, reason))


def reverse_payment(policy_id, payment_id, kind, effective, actor, reason, path=None):
    effective = effective_date(effective)
    return _book(path, lambda db, recorded: payments.reverse(
        db, policy_id, payment_id, kind, effective, recorded, actor, reason))


def policy_account(policy_id, today=None, path=None):
    with closing(open_store(path)) as db:
        return payments.account(db, policy_id, today or clock.utc_now()[:10])
