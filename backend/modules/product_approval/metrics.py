"""Kennzahlen je Produkt über die letzten zwölf vollen Monate. Beträge und Verträge zählt der Quartalsbericht."""
from dataclasses import dataclass

from .rules import LIMITS
from ..law_compliance_reporting.reports import figures
from ...database.clock import day_start


@dataclass(frozen=True)
class Period:
    start: str
    end: str  # Erster Tag danach

    def span(self, known_at):
        return {"start": self.start, "end": self.end, "start_stamp": day_start(self.start), "end_stamp": day_start(self.end), "known": known_at}


def last_year(today):
    """Zwölf volle Monate vor dem laufenden Monat."""
    return Period(f"{int(today[:4]) - 1}{today[4:7]}-01", f"{today[:7]}-01")


_PRODUCT = "(SELECT k.product_id FROM application_calculations k WHERE k.application_id = {0} ORDER BY k.id LIMIT 1)"
_POLICY = _PRODUCT.format("(SELECT p.application_id FROM issued_policies p WHERE p.id = {0})")
_TIME = "t.recorded_at >= :start_stamp AND t.recorded_at < :end_stamp AND t.recorded_at <= :known"
_COUNTS = {
    # Nur die letzte Entscheidung je Antrag im Zeitraum
    "decided": f"""SELECT {_PRODUCT.format('t.application_id')}, COUNT(*) FROM application_decisions t
        WHERE t.id IN (SELECT MAX(t.id) FROM application_decisions t WHERE {_TIME} GROUP BY t.application_id) GROUP BY 1""",
    "rejected": f"""SELECT {_PRODUCT.format('t.application_id')}, COUNT(*) FROM application_decisions t
        WHERE t.outcome = 'rejected' AND t.id IN (SELECT MAX(t.id) FROM application_decisions t WHERE {_TIME} GROUP BY t.application_id) GROUP BY 1""",
    "withdrawn": f"SELECT {_POLICY.format('t.policy_id')}, COUNT(DISTINCT t.policy_id) FROM policy_changes t WHERE t.change_code = 'application_withdrawal' AND {_TIME} GROUP BY 1",
    "cancelled": f"""SELECT {_POLICY.format('t.policy_id')}, COUNT(DISTINCT t.policy_id) FROM policy_changes t
        WHERE t.change_code IN ('customer_cancellation', 'special_cancellation', 'customer_after_claim') AND {_TIME} GROUP BY 1""",
    "disputes": f"""SELECT COALESCE({_POLICY.format('t.policy_id')}, {_PRODUCT.format('t.application_id')}), COUNT(*) FROM disputes t WHERE {_TIME} GROUP BY 1""",
}


def _ratios(values, counts, product):
    """Zähler, Nenner und Grundmenge je Kennzahl."""
    number = lambda code: values[code].get(product, 0)
    count = lambda code: counts[code].get(product, 0)
    decisions = number("items_paid") + number("items_refused")
    contracts = number("contracts_active") + number("contracts_ended")
    loss = (number("claims_expense"), number("premium_earned"), contracts)
    return {"loss_high": loss, "loss_low": loss, "claims_refused": (number("items_refused"), decisions, decisions),
            "applications_rejected": (count("rejected"), count("decided"), count("decided")),
            "withdrawn": (count("withdrawn"), number("contracts_new"), number("contracts_new")),
            "cancelled": (count("cancelled"), contracts, contracts), "disputes": (count("disputes"), contracts, contracts)}


def evaluate(ratios):
    """Wert und Abweichung je Kennzahl. Unter der Mindestmenge gibt es einen Wert, aber keine Abweichung."""
    result = []
    for limit in LIMITS:
        part, whole, base = ratios[limit.code]
        value = round(part / whole, 4) if whole > 0 else None
        beyond = value is not None and (value < limit.limit if limit.below else value > limit.limit)
        result.append({"code": limit.code, "label": limit.label, "value": value, "base": base, "minimum": limit.minimum, "limit": limit.limit,
                       "deviating": beyond and base >= limit.minimum})
    return result


def measure(db, period, known_at, products):
    """Kennzahlen je Produkt. Produkte ohne Vertrag und ohne Antrag im Zeitraum fehlen."""
    values, span = figures.measure(db, period, known_at), period.span(known_at)
    counts = {code: dict(tuple(row) for row in db.execute(query, span)) for code, query in _COUNTS.items()}
    return {product: evaluate(_ratios(values, counts, product)) for product in products
            if values["contracts_active"].get(product) or values["contracts_ended"].get(product) or counts["decided"].get(product)}
