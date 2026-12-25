"""Macht eine Kündigung wegen Zahlungsverzugs nach rechtzeitiger Zahlung unwirksam, ohne Einwirkung von Mitarbeitenden."""
import json
from decimal import Decimal

from . import clock, consequences
from .cancellation_journal import current_cancellation
from .policy_store import _cancelled_by, _check_policy_span, require_living_holder
from ..modules.billing import cures
from ..modules.policies import holders, renewals, tariffs


def _open_offer(db, policy_id):
    """Angebot und Kündigung, solange diese noch gilt."""
    cure, current = cures.latest(db, policy_id), current_cancellation(db, policy_id)
    if cure is None or current is None or json.loads(current["snapshot"]).get("cancellation_reason_code") != "payment_default":
        return None, None
    return cure, current


def _own_cancellation(db, policy_id):
    """Kündigung des Kunden, die der Versicherer mit seiner ersetzt hat."""
    for row in db.execute("""
        SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation' ORDER BY recorded_at DESC, id DESC
    """, (policy_id,)):
        if row["operation"] != "upsert":
            return None
        if _cancelled_by(row) != "insurer":
            return row if _cancelled_by(row) == "customer" else None
    return None


def apply_payment(db, policy_id, booking, recorded):
    """Prüft nach einer Buchung, ob die Kündigung unwirksam ist. Ein Hindernis hält die Buchung nicht auf."""
    cure, current = _open_offer(db, policy_id)
    if cure is None or Decimal(booking["amount"]) <= 0 or not holders.same(db, booking["customer_id"], cure["customer_id"]) \
            or cures.paid(db, cure) < Decimal(cure["amount"]):
        return None
    restored = _own_cancellation(db, policy_id)
    try:
        require_living_holder(db, policy_id)
        start = db.execute("SELECT effective_at FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'", (policy_id,)).fetchone()[0]
        _check_policy_span(db, policy_id, start, restored["effective_at"] if restored else renewals.agreed_end(db, policy_id))
        event = tariffs.at(db, policy_id, clock.business_day(recorded)).business_events.resolve("payment_default_cure", "customer", "change")
    except ValueError as error:
        cures.record(db, cure, booking["id"], "blocked", str(error), recorded)
        return {"outcome": "blocked", "reason": str(error)}
    consequences.apply(db, event, consequences.Context(
        policy_id, recorded, {"effective_at": current["effective_at"]}, change={"cancellation": current, "restored": restored}))
    reason = "Der im Kündigungsschreiben genannte Betrag ist rechtzeitig gezahlt."
    cures.record(db, cure, booking["id"], "reinstated", reason, recorded)
    return {"outcome": "reinstated", "reason": reason}


def overview(db, policy_id, today, customer_id):
    """Betrag, Frist und Stand zur jüngsten Kündigung wegen Zahlungsverzugs dieses Kunden."""
    cure = cures.latest(db, policy_id)
    if cure is None or not holders.same(db, cure["customer_id"], customer_id):
        return None
    result = cures.result(db, cure)
    if result is None and _open_offer(db, policy_id)[0] is None:
        return None  # Die Kündigung ist auf anderem Weg aufgehoben.
    status = result["outcome"] if result else "expired" if cure["deadline"] and cure["deadline"] < today else "open"
    return {"amount": cure["amount"], "currency": cure["currency"], "paid": str(cures.paid(db, cure)), "deadline": cure["deadline"],
            "status": status, "status_label": cures.LABELS[status], "reason": result and result["reason"]}
