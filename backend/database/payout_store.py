"""Legt zu jeder ausgehenden Zahlung nach der Sanktionsprüfung einen Auftrag an. Nur über diese Funktionen verlässt Geld das System."""
from uuid import uuid4

from . import sanctions_store
from ..modules.bank import orders
from ..modules.billing import payments


def _name(payee):
    return payee.names[0]


def pay_credit(db, policy_id, amount, effective, recorded, actor, reason, customer_id=None, account=None):
    """Zahlt ein Guthaben aus. ``account`` ist das Konto mit vollständiger IBAN, ohne bleibt das Ziel offen."""
    current = payments.check_payout(db, policy_id, amount, recorded, reason, customer_id)
    payee = sanctions_store.customer(db, current["customer_id"], *((account["account_holder"],) if account else ()))
    check_id, payment_id = sanctions_store.require_clear(db, (payee,), recorded), str(uuid4())
    orders.create(db, "premium", account["account_holder"] if account else _name(payee), payments.positive_amount(amount), current["currency"], check_id, actor, recorded,
                  customer_id=current["customer_id"], policy_id=policy_id, iban=account and account["iban"], payment_id=payment_id)
    return payments.record_payout(db, policy_id, amount, effective, recorded, actor, reason, customer_id, payment_id)


def order_claim_payment(db, claim, payment, actor, recorded):
    """Auftrag zu einer freigegebenen Schadenzahlung. Geprüft werden der Empfänger und immer auch der Kunde, für den gezahlt wird."""
    customer = sanctions_store.customer(db, claim["customer_id"])
    payees = (customer,) if payment["recipient"] == "customer" else (sanctions_store.Payee(f"claim:{claim['id']}", (payment["recipient_name"],), claim_id=claim["id"]), customer)
    check_id = sanctions_store.require_clear(db, payees, recorded)
    return orders.create(db, "claim", _name(payees[0]), payment["amount"], payment["currency"], check_id, actor, recorded,
                         customer_id=payees[0].customer_id, policy_id=claim["policy_id"], claim_payment_id=payment["id"])


def order_return(db, entry, actor, recorded):
    """Auftrag, einen nicht zuzuordnenden Eingang an den Absender zurückzuüberweisen."""
    payee = sanctions_store.Payee(f"bank:{entry['iban']}", (entry["party_name"],))
    check_id = sanctions_store.require_clear(db, (payee,), recorded)
    return orders.create(db, "bank_return", entry["party_name"], entry["amount"], entry["currency"], check_id, actor, recorded, iban=entry["iban"], entry_id=entry["id"])


def order_annuity(db, annuity, claim, decision, payment_id, actor, recorded):
    """Auftrag zu einer fälligen Rentenrate. Geprüft werden die verletzte Person und der Kunde, für den gezahlt wird."""
    payees = (sanctions_store.Payee(f"claim:{claim['id']}", (annuity["recipient_name"],), claim_id=claim["id"]), sanctions_store.customer(db, claim["customer_id"]))
    check_id = sanctions_store.require_clear(db, payees, recorded)
    return orders.create(db, "annuity", annuity["recipient_name"], decision["amount"], annuity["currency"], check_id, actor, recorded,
                         policy_id=claim["policy_id"], iban=decision["iban"], annuity_payment_id=payment_id)


def order_expert(db, expert, claim, amount, currency, invoice_id, actor, recorded):
    """Auftrag zum vereinbarten Honorar eines Sachverständigen."""
    check_id = sanctions_store.require_clear(db, (sanctions_store.Payee(f"expert:{expert['id']}", (expert["name"],)),), recorded)
    return orders.create(db, "expert", expert["name"], amount, currency, check_id, actor, recorded, policy_id=claim["policy_id"], iban=expert["iban"], expert_invoice_id=invoice_id)
