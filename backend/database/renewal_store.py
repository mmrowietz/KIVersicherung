"""Entscheidung über die Verlängerung befristeter Verträge innerhalb der Transaktion des Tageslaufs."""
from datetime import date, timedelta

from . import clock, consequences, settlement
from .rules_store import _assess
from ..modules.billing import service as billing
from ..modules.customers import deaths
from ..modules.customers.privacy import measures
from ..modules.policies import endorsements, holders, renewals, tariffs
from ..modules.policies.periods import one_year_later
from ..modules.products.age import age_on
from ..modules.products.catalog import calculate_version

RULESET = "renewal-run-demo-v1"


def _horizon(today):
    return str(date.fromisoformat(today) + timedelta(days=billing.FOLLOW_UP_LEAD_DAYS))


def policies_due(db, today):
    return renewals.due(db, _horizon(today))


def _new_end(end, years):
    result = date.fromisoformat(end)
    for _ in range(years):
        result = one_year_later(result)
    return str(result)


def _decide(db, policy_id, customer_id, end):
    """Prüft Annahmeregeln, Tarif und Vertragsgrenze für den neuen Zeitraum."""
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
    product, outcome, decision = _decide(db, policy_id, customer_id, end)
    accepted = outcome == "accepted"
    event = product.business_events.resolve("contract_renewal" if accepted else "contract_expiry", "insurer", "term")
    if not accepted:
        renewals.record(db, policy_id, customer_id, "rejected", end, decision, recorded)
    context = consequences.Context(policy_id, recorded, {"effective_at": end}, change=dict(decision, today=today))
    consequences.apply(db, event, context)
    if not accepted:
        return f"Läuft zum {end} aus: {decision['reason']}", None
    invoices = context.change["invoices"]
    return f"Verlängert vom {end} bis {decision['until']}", invoices[0]["id"] if invoices else None


def renew_due(db, policy_id, today):
    """Entscheidet über jedes fällige Ende, bei verpassten Läufen nacheinander. Liefert Protokolltexte mit Rechnung."""
    results = []
    while renewals.due(db, _horizon(today), policy_id):
        result = _renew(db, policy_id, renewals.agreed_end(db, policy_id), today)
        if result is None:
            break
        results.append(result)
    return results
