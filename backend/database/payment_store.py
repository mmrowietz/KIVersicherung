"""Transaktionen für Zahlungen, Mahnsperren, Zahlweise und Mandate. Prüfung und Buchung erfolgen unter derselben Schreibsperre."""
from contextlib import closing

from . import application_calculations as calculations
from . import clock, consequences
from .clock import effective_date
from .store import open_store
from ..modules.billing import dunning, installments, mandates, payments
from ..modules.customers import identity
from ..modules.products.catalog import product_version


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
        current = payments.account(db, policy_id, today)
        rules = _product(db, policy_id)[0].payment_plan_rules
        return dict(current, dunning=dunning.overview(db, policy_id, today), mandate=mandates.overview(db, policy_id),
                    payment_terms=dict(installments.overview(db, policy_id, today), **rules.describe()))


def _product(db, policy_id):
    row = db.execute("SELECT application_id, customer_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()
    if row is None:
        raise ValueError("Police nicht gefunden.")
    quote = calculations.latest(db, row["application_id"])["quote"]
    return product_version(quote["product"], quote["version"]), identity.canonical(db, row["customer_id"])


def _change(path, policy_id, code, details):
    """Führt einen Vorgang des Katalogs aus. ``details`` liefert Angaben und Wirksamkeit unter der Schreibsperre."""
    def change(db, recorded):
        product, customer_id = _product(db, policy_id)
        event = product.business_events.resolve(code, "customer", "change")
        values = details(db, product, customer_id)
        result = consequences.apply(db, event, consequences.Context(
            policy_id, recorded, {"effective_at": values.pop("effective_at", recorded[:10])}, change=values))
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
        db, policy_id, reason, last_day, actor, recorded[:10], recorded))


def release_dunning_hold(policy_id, reason, actor, path=None):
    return _transaction(path, lambda db, recorded: dunning.release_hold(
        db, policy_id, reason, actor, recorded[:10], recorded))
