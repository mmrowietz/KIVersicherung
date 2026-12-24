"""Transaktionen des Zahlungsjournals und der Mahnsperren. Prüfung und Buchung erfolgen unter derselben Schreibsperre."""
from contextlib import closing

from . import clock
from .clock import effective_date
from .store import open_store
from ..modules.billing import dunning, payments


def _transaction(path, action):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return action(db, clock.utc_now())


def _book(path, policy_id, action):
    def book(db, recorded):
        booking = action(db, recorded)
        dunning.close_settled(db, policy_id, recorded[:10], recorded)
        return booking
    return _transaction(path, book)


def record_payment(policy_id, amount, effective, actor, invoice_id=None, reference=None, path=None):
    effective = effective_date(effective)
    return _book(path, policy_id, lambda db, recorded: payments.record_receipt(
        db, policy_id, amount, effective, recorded, actor, invoice_id, reference))


def record_payout(policy_id, amount, effective, actor, reason, path=None):
    effective = effective_date(effective)
    return _book(path, policy_id, lambda db, recorded: payments.record_payout(
        db, policy_id, amount, effective, recorded, actor, reason))


def reverse_payment(policy_id, payment_id, kind, effective, actor, reason, path=None):
    effective = effective_date(effective)
    return _book(path, policy_id, lambda db, recorded: payments.reverse(
        db, policy_id, payment_id, kind, effective, recorded, actor, reason))


def policy_account(policy_id, today=None, path=None):
    with closing(open_store(path)) as db:
        today = today or clock.utc_now()[:10]
        return dict(payments.account(db, policy_id, today), dunning=dunning.overview(db, policy_id, today))


def place_dunning_hold(policy_id, reason, actor, last_day=None, path=None):
    last_day = effective_date(last_day) if last_day is not None else None
    return _transaction(path, lambda db, recorded: dunning.place_hold(
        db, policy_id, reason, last_day, actor, recorded[:10], recorded))


def release_dunning_hold(policy_id, reason, actor, path=None):
    return _transaction(path, lambda db, recorded: dunning.release_hold(
        db, policy_id, reason, actor, recorded[:10], recorded))
