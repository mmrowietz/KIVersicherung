"""Transaktionen für Zahlungen, Mahnsperren, Zahlweise und Mandate. Prüfung und Buchung erfolgen unter derselben Schreibsperre."""
from contextlib import closing

from . import clock, consequences, cure_store, payout_store, recovery_view, refund_store, sanctions_store, settlement
from .clock import effective_date
from .policy_store import require_living_holder
from .store import open_store
from ..modules.billing import dunning, installments, mandates, payments, refunds
from ..modules.customers import identity
from ..modules.customers.privacy import erasure_journal
from ..modules.policies import endorsements, holders, tariffs


def _transaction(path, action):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return action(db, clock.utc_now())


def book(db, policy_id, booking, recorded):
    """Folgen einer Buchung, auch wenn eine Regel sie aus dem Kontoauszug übernimmt."""
    # Nach der Löschung darf keine neue Angabe zu dieser Person entstehen.
    if erasure_journal.contract_erased(db, policy_id, identity.members(db, booking["customer_id"])):
        raise ValueError(endorsements.ERASED)
    cure = cure_store.apply_payment(db, policy_id, booking, recorded)
    dunning.close_settled(db, policy_id, clock.business_day(recorded), recorded)
    refund_store.after_booking(db, policy_id, booking, recorded)
    return dict(booking, cure=cure) if cure else booking


def _book(path, policy_id, action):
    return _transaction(path, lambda db, recorded: book(db, policy_id, action(db, recorded), recorded))


def record_payment(policy_id, amount, effective, actor, invoice_id=None, reference=None, path=None,
                   customer_id=None):
    effective = effective_date(effective)
    return _book(path, policy_id, lambda db, recorded: payments.record_receipt(
        db, policy_id, amount, effective, recorded, actor, invoice_id, reference, customer_id))


def record_payout(policy_id, amount, effective, actor, reason, path=None, customer_id=None):
    effective = effective_date(effective)
    return sanctions_store.guarded(path, lambda: _book(path, policy_id, lambda db, recorded: payout_store.pay_credit(
        db, policy_id, amount, effective, recorded, actor, reason, customer_id)))


def reverse_payment(policy_id, payment_id, kind, effective, actor, reason, path=None):
    effective = effective_date(effective)
    return _book(path, policy_id, lambda db, recorded: payments.reverse(
        db, policy_id, payment_id, kind, effective, recorded, actor, reason))


def _parties(db, policy_id, today):
    result = []
    for customer_id in holders.parties(db, policy_id, today):
        current = settlement.recipient(db, customer_id)
        result.append({"customer_id": customer_id, "name": f"{current['first_name']} {current['last_name']}"})
    return result


def policy_account(policy_id, today=None, path=None, customer_id=None):
    """Konto des heutigen Versicherungsnehmers oder eines früheren. ``parties`` nennt alle Konten des Vertrags."""
    with closing(open_store(path)) as db:
        today = today or clock.today()
        current = payments.account(db, policy_id, today, customer_id)
        party = current["customer_id"]
        terms = installments.overview(db, policy_id, today)
        if not holders.same(db, party, holders.holder_at(db, policy_id, today)):
            terms["next"] = None  # Ein früherer Versicherungsnehmer hat keine künftige Zahlweise.
        rules = _product(db, policy_id)[0].payment_plan_rules
        return dict(current, dunning=dunning.overview(db, policy_id, today, party),
                    cure=cure_store.overview(db, policy_id, today, party), refund=refunds.overview(db, policy_id, party, today),
                    mandate=mandates.overview(db, policy_id, today, party), recoveries=recovery_view.for_customer(db, policy_id, party), parties=_parties(db, policy_id, today),
                    payment_terms=dict(terms, **rules.describe()))


def _product(db, policy_id):
    today = clock.today()
    return tariffs.at(db, policy_id, today), identity.canonical(db, holders.holder_at(db, policy_id, today))


def _change(path, policy_id, code, details):
    """Führt einen Vorgang des Katalogs aus. ``details`` liefert Angaben und Wirksamkeit unter der Schreibsperre."""
    def change(db, recorded):
        product, customer_id = _product(db, policy_id)
        require_living_holder(db, policy_id)
        event = product.business_events.resolve(code, "customer", "change")
        values = details(db, product, customer_id)
        result = consequences.apply(db, event, consequences.Context(
            policy_id, recorded, {"effective_at": values.pop("effective_at", clock.business_day(recorded))}, change=values))
        result.pop("version_id")
        return result
    return _transaction(path, change)


def change_payment_frequency(policy_id, frequency, actor, reason=None, path=None):
    """Gilt ab dem nächsten noch nicht berechneten Versicherungsjahr. Bestehende Rechnungen bleiben unverändert."""
    reason = payments.text_input(reason, "Die Begründung")

    def details(db, product, customer_id):
        product.payment_plan_rules.surcharge(frequency)
        start = installments.next_period(db, policy_id)
        if start is None:
            raise ValueError("Für den Vertrag folgt kein weiterer Abrechnungszeitraum.")
        if not holders.same(db, holders.holder_at(db, policy_id, start), customer_id):
            raise ValueError("Vor diesem Zeitraum ist bereits ein Wechsel des Versicherungsnehmers erfasst.")
        if installments.terms_at(db, policy_id, start)["frequency"] == frequency:
            raise ValueError("Diese Zahlweise ist bereits vereinbart.")
        return {"frequency": frequency, "rules": product.payment_plan_rules, "reason": reason, "actor": actor,
                "effective_at": start}
    return dict(_change(path, policy_id, "payment_frequency_change", details), frequency=frequency)


def grant_mandate(policy_id, account_holder, iban, actor, path=None):
    return _change(path, policy_id, "mandate_grant", lambda db, product, customer_id: {
        "customer_id": customer_id, "account_holder": account_holder, "iban": iban, "actor": actor})


def revoke_mandate(policy_id, actor, reason=None, path=None):
    return _change(path, policy_id, "mandate_revocation", lambda db, product, customer_id: {
        "reason": reason, "actor": actor})


def place_dunning_hold(policy_id, reason, actor, last_day=None, path=None):
    last_day = effective_date(last_day) if last_day is not None else None
    return _transaction(path, lambda db, recorded: dunning.place_hold(
        db, policy_id, reason, last_day, actor, clock.business_day(recorded), recorded))


def release_dunning_hold(policy_id, reason, actor, path=None):
    return _transaction(path, lambda db, recorded: dunning.release_hold(
        db, policy_id, reason, actor, clock.business_day(recorded), recorded))
