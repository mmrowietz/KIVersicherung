"""Kündigungstermine des Kunden nach den Regeln der Produktversion."""
from datetime import date, timedelta

from . import renewals
from .periods import month_after_receipt, year_end_from
from ..products.business_events import DELIVERY_DAYS


def _event(product):
    return product.business_events.resolve("customer_cancellation", "customer")


def only_at_year_end(product):
    return _event(product).effective_rule == "insurance_year_end"


def _start(db, policy_id):
    return date.fromisoformat(db.execute(
        "SELECT effective_at FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'", (policy_id,)).fetchone()[0])


def _year_end(db, policy_id, day):
    start = _start(db, policy_id)
    return year_end_from(start, max(start, day), [date.fromisoformat(item) for item in renewals.term_starts(db, policy_id)])


def earliest(db, policy_id, product, today):
    """Frühester Tag, zu dem eine heute eingehende Kündigung ohne Rückdatierung wirkt."""
    day = max(_start(db, policy_id), date.fromisoformat(today) + timedelta(days=product.termination_terms.cancellation_notice_days))
    return _year_end(db, policy_id, day) if only_at_year_end(product) else day


def day_problem(db, policy_id, product, effective, today):
    """Grund, aus dem der Tarif zu diesem Tag keine Kündigung vorsieht, sonst ``None``. Die Vorfrist prüft der Aufrufer."""
    day = date.fromisoformat(effective)
    if not only_at_year_end(product) or _year_end(db, policy_id, day) == day:
        return None
    return ("Dieser Tarif lässt eine Kündigung nur zum Ende eines Versicherungsjahres zu. "
            f"Der nächste Termin ist der {earliest(db, policy_id, product, today)}.")


def after_claim(db, policy_id, product, decided_on, today):
    """Kündigungsrecht nach der Entscheidung über einen Schaden: letzter Tag der Erklärung und zulässige Termine."""
    received = date.fromisoformat(decided_on) + timedelta(days=DELIVERY_DAYS)
    first = max(_start(db, policy_id), date.fromisoformat(today) + timedelta(days=1))
    last, end = _year_end(db, policy_id, first), renewals.agreed_end(db, policy_id)
    if end and not renewals.renews(db, policy_id):  # Zum vereinbarten Ende selbst ist keine Kündigung nötig.
        last = min(last, date.fromisoformat(end) - timedelta(days=1))
    return {"decided_on": decided_on, "terminable_until": str(month_after_receipt(received, product.termination_terms.claim_cancellation_months)),
            "earliest": str(first), "latest": str(last)}


def withdrawable_until(cancellation):
    """Letzter Tag, an dem der Kunde seine Kündigung zurücknehmen kann. ``effective_at`` ist der erste Tag ohne Schutz."""
    return str(date.fromisoformat(cancellation["effective_at"]) - timedelta(days=1))
