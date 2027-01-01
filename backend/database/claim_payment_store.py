"""Schadenzahlung: Vorschlag, Freigabe durch eine zweite Person, Ablehnung und Rückzahlung, je in einer Transaktion."""
from . import sanctions_store
from .claim_store import apply_event, require_current_cover, require_management, write_claim
from ..modules.claims import models, payments


def propose_claim_payment(claim_id, position, decision_id, recipient, actor, recipient_name=None, path=None):
    target = payments.recipient(recipient, recipient_name)

    def action(db, claim, members, recorded):
        item = payments.item_at(claim, position)
        payments.check_proposal(item, decision_id)
        require_current_cover(db, claim, item)
        apply_event(db, "claim_payment_proposal", claim, recorded, {"item": item, "recipient": target, "actor": actor})
    return write_claim(claim_id, action, path=path)


def approve_claim_payment(claim_id, payment_id, actor, path=None):
    """Gibt die Zahlung frei und bucht sie. Ohne aktuelle Sanktionsprüfung von Empfänger und Kunde bleibt sie offen."""
    def action(db, claim, members, recorded):
        item, payment = payments.find(claim, payment_id)
        payments.check_approval(item, payment, actor)
        require_management(db, claim, recorded)
        require_current_cover(db, claim, item)
        apply_event(db, "claim_payment_approval", claim, recorded, {"claim": claim, "item": item, "payment": payment, "actor": actor})
    return sanctions_store.guarded(path, lambda: write_claim(claim_id, action, path=path))


def reject_claim_payment(claim_id, payment_id, reason, actor, path=None):
    reason = models.text(reason, "Eine Begründung", models.MAX_SHORT, required=True)
    return write_claim(claim_id, lambda db, claim, members, recorded: apply_event(
        db, "claim_payment_rejection", claim, recorded, {
            "payment": payments.find(claim, payment_id)[1], "reason": reason, "actor": actor}), path=path)


def record_claim_repayment(claim_id, position, amount, actor, path=None):
    """Bucht eine eingegangene Rückzahlung auf eine Rückforderung."""
    def action(db, claim, members, recorded):
        item = payments.item_at(claim, position)
        apply_event(db, "claim_repayment", claim, recorded, {
            "item": item, "amount": payments.repayment(item, amount), "actor": actor})
    return write_claim(claim_id, action, path=path)
