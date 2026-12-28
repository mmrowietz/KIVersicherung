"""Verlängerung befristeter Verträge innerhalb der Transaktion des Tageslaufs.

Eine Regel verlängert immer, wenn der Vertrag bis zum Ende läuft. Gründe dagegen legt ``termination_store`` rechtzeitig einer Person vor.
"""
from datetime import date, timedelta

from . import clock, consequences, settlement
from .rules_store import _assess
from ..modules.billing import service as billing
from ..modules.customers import deaths
from ..modules.customers.privacy import measures
from ..modules.policies import endorsements, holders, renewals, tariffs
from ..modules.policies.periods import one_year_later
from ..modules.products.age import age_on
from ..modules.products.catalog import VERSIONS, calculate_version

RULESET = "renewal-run-demo-v2"


def review_from(db, policy_id, end):
    """Ab diesem Tag sucht eine Regel nach Gründen gegen die Verlängerung zum ``end``."""
    stand, quote = endorsements.state_at(db, policy_id, end, before=True)
    rules = tariffs.version_of(stand, quote).renewal_rules
    return str(date.fromisoformat(end) - timedelta(days=rules.review_days)) if rules else end


def review_horizon(today):
    """Späteste Vertragsenden, die heute nach irgendeiner Produktregel zu prüfen sind."""
    days = max((version.renewal_rules.review_days for version in VERSIONS.values() if version.renewal_rules), default=0)
    return str(date.fromisoformat(today) + timedelta(days=days))


def _horizon(today):
    return str(date.fromisoformat(today) + timedelta(days=billing.FOLLOW_UP_LEAD_DAYS))


def policies_due(db, today):
    return renewals.due(db, _horizon(today))


def _new_end(end, years):
    result = date.fromisoformat(end)
    for _ in range(years):
        result = one_year_later(result)
    return str(result)


def assess(db, policy_id, customer_id, end):
    """Prüft Annahmeregeln, Tarif und Vertragsgrenze für den neuen Zeitraum. Das Ergebnis entscheidet nicht über die Verlängerung."""
    stand, quote = endorsements.state_at(db, policy_id, end, before=True)
    product = tariffs.version_of(stand, quote)
    tariff = {"product": product.product.id, "version": product.version}
    rules = product.renewal_rules
    if rules is None:
        raise ValueError("Für diese Produktversion ist keine Verlängerung definiert.")
    until = _new_end(end, rules.years)
    inputs = {field: stand["risk_" + field] for field in endorsements.RISK}
    if stand.get("birth_date"):
        inputs["age"] = age_on(stand["birth_date"], end)
    rule, outcome, reason, details = _assess(db, customer_id, tariff, inputs, end, until, policy_id)
    if outcome == "accepted":
        try:
            calculate_version(tariff["product"], tariff["version"], inputs)
        except ValueError as error:
            outcome, reason = "rejected", f"Der Tarif bietet für den neuen Zeitraum keinen Beitrag. {error}"
    return product, outcome, {"reason": reason, "ruleset": rules.version, "acceptance_ruleset": rule["ruleset"],
                              "details": details, "until": until, "customer_id": customer_id}


def _renew(db, policy_id, end, today):
    customer_id = holders.holder_at(db, policy_id, end)
    if deaths.active(db, customer_id) or measures.portal_locked(db, customer_id):
        return None  # Der Vertrag ist bereits abgewickelt oder die Verarbeitung eingeschränkt.
    recorded = clock.utc_now()
    # Die bisherige Laufzeit zuerst abrechnen, damit keine Rechnung über das Verlängerungsdatum reicht.
    settlement.follow_up(db, policy_id, today, recorded)
    product, outcome, decision = assess(db, policy_id, customer_id, end)
    if outcome != "accepted":  # Nur eine fristgerechte Kündigung durch eine Person hätte die Verlängerung verhindert.
        decision["reason"] = f"Verlängert, weil der Vertrag nicht gekündigt ist. Dagegen sprach: {decision['reason']}"
    event = product.business_events.resolve("contract_renewal", "insurer", "term")
    context = consequences.Context(policy_id, recorded, {"effective_at": end}, change=dict(decision, today=today))
    consequences.apply(db, event, context)
    invoices = context.change["invoices"]
    return f"Verlängert vom {end} bis {decision['until']}", invoices[0]["id"] if invoices else None


def renew_due(db, policy_id, today):
    """Verlängert zu jedem fälligen Ende, bei verpassten Läufen nacheinander. Liefert Protokolltexte mit Rechnung."""
    results = []
    while renewals.due(db, _horizon(today), policy_id):
        result = _renew(db, policy_id, renewals.agreed_end(db, policy_id), today)
        if result is None:
            break
        results.append(result)
    return results
