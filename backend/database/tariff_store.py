"""Tarifwechsel eines Vertrags: Vergleich ohne Speicherung, Prüfung und Ausführung unter derselben Schreibsperre."""
from contextlib import closing

from . import clock, consequences, tariff_requests
from .clock import effective_date
from .policy_store import _check_own_period, require_living_holder
from .rules_store import _assess
from .store import open_store
from .termination_store import active_on
from ..modules.billing import payments
from ..modules.policies import endorsements, holders, renewals, tariffs
from ..modules.product_approval import journal as approvals
from ..modules.products import conditions
from ..modules.products.age import age_on
from ..modules.products.catalog import product_version
from ..modules.products.tariff_change import differences


def _prepare(db, policy_id, effective, today, viewer):
    """Prüft das Datum und liefert Ausgangsstand und Tarif am Wechseltag."""
    if not db.execute("SELECT 1 FROM issued_policies WHERE id = ?", (policy_id,)).fetchone():
        raise ValueError("Police nicht gefunden.")
    if effective < today:
        raise ValueError("Der Tarifwechsel ist frühestens ab heute möglich.")
    _check_own_period(db, policy_id, viewer, effective)
    require_living_holder(db, policy_id)
    if not active_on(db, policy_id, effective):
        raise ValueError("Zum gewünschten Datum besteht kein aktiver Vertrag.")
    # Auch ein Wechsel zählt, den eine Kündigung vorläufig aufhebt. Dem Kunden wird kein Grund genannt.
    first = holders.tenures(db, policy_id)[0]["from"]
    span = holders.tenure_at(holders.recorded_spans(db, policy_id, first), effective)
    if span["to"]:  # Die Person danach wurde nur für den bisherigen Tarif geprüft.
        raise ValueError(f"Der Tarif kann erst ab dem {span['to']} gewechselt werden.")
    stand, quote = endorsements.state_at(db, policy_id, effective)
    source = tariffs.version_of(stand, quote)
    later = endorsements.planned_tariff_change(db, policy_id, effective)
    if later:
        raise ValueError(f"Zum {later} ist bereits ein Tarifwechsel erfasst. Ein weiterer ist erst ab diesem Tag möglich.")
    inputs = {field: stand["risk_" + field] for field in endorsements.RISK}
    if stand.get("birth_date"):
        inputs["age"] = age_on(stand["birth_date"], effective)
    current = tariffs.calculation(db, stand)["quote"]
    return {"source": source, "inputs": inputs, "customer_id": span["customer_id"], "effective_at": effective,
            "adjustments": stand.get("premium_adjustments", ()), "previous_premium": current["premium"], "currency": current["currency"]}


def _decide(db, policy_id, contract, version):
    """Ergebnis für eine zugelassene Zielversion."""
    source, effective = contract["source"], contract["effective_at"]
    target = product_version(source.product.id, version)
    if effective < str(target.valid_from) or (target.valid_until and effective > str(target.valid_until)):
        raise ValueError("Der Tarif ist zum gewünschten Datum nicht verfügbar.")
    approvals.require_on_sale(db, source.product.id, version)
    rule, outcome, reason, details = _assess(db, contract["customer_id"], {"product": source.product.id, "version": version},
                                             contract["inputs"], effective, renewals.agreed_end(db, policy_id), policy_id)
    premium, changed = None, differences(source, target)
    if outcome == "accepted":
        try:
            premium = tariffs.price(target, contract["inputs"], contract["adjustments"])["premium"]
        except ValueError as error:
            outcome, reason = "rejected", f"Der Tarif bietet für diesen Vertrag keinen Beitrag. {error}"
    return {"version": version, "outcome": outcome, "decision_reason": reason, "premium": premium,
            "details": dict(details, differences=changed), "acceptance_ruleset": rule["ruleset"], "differences": changed}


def policy_conditions(policy_id, effective=None, path=None, *, customer_id=None):
    """Bedingungen der Produktversion, die an diesem Tag für den Vertrag gilt. Kunden sehen nur ihre eigene Zeit."""
    with closing(open_store(path)) as db:
        effective = effective_date(effective) if effective else clock.today()
        version = tariffs.at(db, policy_id, effective)
        if customer_id is not None:
            spans = holders.tenures(db, policy_id)
            span = holders.tenure_at(spans, max(effective, spans[0]["from"]))
            if not holders.same(db, span["customer_id"], customer_id):
                raise ValueError("Zu diesem Datum sind Sie nicht Versicherungsnehmer dieses Vertrags.")
        return dict(conditions.describe(version), effective_at=effective)


def tariff_options(policy_id, effective=None, path=None, *, customer_id=None):
    """Vergleich mit allen zugelassenen Tarifen. Es wird nichts gespeichert."""
    with closing(open_store(path)) as db:
        today = clock.today()
        effective = effective_date(effective) if effective else today
        contract = _prepare(db, policy_id, effective, today, customer_id)
        rules, options = contract["source"].tariff_change_rules, []
        for version in rules.targets if rules else ():
            try:
                decision = _decide(db, policy_id, contract, version)
            except ValueError as error:
                decision = {"version": version, "outcome": "unavailable", "decision_reason": str(error), "premium": None,
                            "differences": []}
            options.append({key: decision[key] for key in ("version", "outcome", "decision_reason", "premium", "differences")})
        return {"effective_at": effective, "version": contract["source"].version, "premium": contract["previous_premium"],
                "currency": contract["currency"], "options": options,
                "requests": [row for row in tariff_requests.history(db, policy_id)
                             if customer_id is None or holders.same(db, row["customer_id"], customer_id)]}


def change_tariff(policy_id, version, effective, expected_premium, actor, reason=None, path=None, *, customer_id=None):
    """Wechselt den Tarif. ``expected_premium`` ist der Beitrag, den der Kunde im Vergleich gesehen hat."""
    effective = effective_date(effective)
    reason = payments.text_input(reason, "Die Begründung")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        contract = _prepare(db, policy_id, effective, clock.business_day(recorded), customer_id)
        rules = contract["source"].tariff_change_rules
        if not rules or version not in rules.targets:
            raise ValueError("Der Wechsel in diesen Tarif ist nicht vorgesehen.")
        decision = _decide(db, policy_id, contract, version)
        change = {**contract, **decision, "ruleset": rules.version, "reason": reason, "actor": actor}
        if decision["outcome"] != "accepted":
            tariff_requests.record(db, policy_id, change, recorded)
            db.commit()
            raise ValueError(decision["decision_reason"])
        if expected_premium != decision["premium"]:
            raise ValueError("Der Beitrag entspricht nicht mehr dem Vergleich. Bitte erneut vergleichen.")
        event = contract["source"].business_events.resolve("tariff_change", "customer", "change")
        result = consequences.apply(db, event, consequences.Context(policy_id, recorded, {"effective_at": effective}, change=change))
        return {"policy_id": policy_id, "version": version, "effective_at": effective, "premium": decision["premium"],
                "version_id": result["version_id"]}
