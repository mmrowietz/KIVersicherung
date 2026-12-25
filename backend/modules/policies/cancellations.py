"""Kündigungstermine des Kunden nach den Regeln der Produktversion."""
from datetime import date, timedelta

from . import renewals
from .periods import year_end_from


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
