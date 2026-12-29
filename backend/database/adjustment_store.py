"""Beitragsanpassung im Bestand: Vorschau, Freigabe und Umsetzung je Vertrag. Die Sonderkündigung steht in ``policy_store``."""
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal

from . import clock, consequences
from .cancellation_journal import current_cancellation
from .clock import effective_date
from .store import open_store
from .termination_store import active_on
from ..modules.billing import payments
from ..modules.customers import deaths
from ..modules.customers.privacy import measures
from ..modules.policies import adjustments, endorsements, holders, renewals, tariffs
from ..modules.policies.periods import one_year_later, year_end_from
from ..modules.products.age import age_on
from ..modules.products.catalog import VERSIONS, product_version

RULESET = "premium-adjustment-run-demo-v1"
SHOWN_ITEMS = 200


def _rules(product, version):
    selected = product_version(product, version)
    if selected.adjustment_rules is None:
        raise ValueError("Für diese Produktversion ist keine Beitragsanpassung vorgesehen.")
    return selected.adjustment_rules


def _horizon(today):
    """Kein Produkt hat einen längeren Vorlauf, die genaue Frist prüft die Umsetzung je Vertrag."""
    lead = max((v.adjustment_rules.lead_days for v in VERSIONS.values() if v.adjustment_rules), default=0)
    return str(date.fromisoformat(today) + timedelta(days=lead))


def _awaits_renewal(db, policy_id, day):
    """Endet die vereinbarte Laufzeit bis ``day``, und verlängert sich der Vertrag dann voraussichtlich?"""
    end = renewals.agreed_end(db, policy_id)
    return bool(end and end <= day and renewals.renews(db, policy_id) and current_cancellation(db, policy_id) is None
                and active_on(db, policy_id, str(date.fromisoformat(end) - timedelta(days=1))))


def _forecast(db, policy_id, adjustment, today):
    """Anpassungstag und Beiträge eines Vertrags. ``problem`` nennt, warum er nicht angepasst wird."""
    rules = _rules(adjustment["product_id"], adjustment["product_version"])
    start = db.execute("SELECT effective_at FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'",
                       (policy_id,)).fetchone()[0]
    earliest = max(date.fromisoformat(adjustment["effective_at"]), date.fromisoformat(today) + timedelta(days=rules.notice_days))
    last = adjustments.last_day(db, policy_id)
    if last:
        earliest = max(earliest, date.fromisoformat(last) + timedelta(days=1))
    day = year_end_from(date.fromisoformat(start), earliest,
                        [date.fromisoformat(term) for term in renewals.term_starts(db, policy_id)])
    result = {"effective_at": str(day), "customer_id": holders.holder_at(db, policy_id, str(day)), "problem": None,
              "notify_from": str(day - timedelta(days=rules.lead_days))}
    pending = _awaits_renewal(db, policy_id, str(day))
    if not pending and not active_on(db, policy_id, str(day)):
        return dict(result, problem="Der Vertrag endet vor dem Anpassungstag.")
    stand, quote = endorsements.state_at(db, policy_id, str(day), before=pending)
    if stand.get("erased"):
        return dict(result, problem=endorsements.ERASED)
    version = tariffs.version_of(stand, quote)
    if not tariffs.matches(version, adjustment):
        return dict(result, problem="Der Vertrag hat am Anpassungstag einen anderen Tarif.")
    inputs = {field: stand["risk_" + field] for field in endorsements.RISK}
    if stand.get("birth_date"):
        inputs["age"] = age_on(stand["birth_date"], str(day))
    try:
        price = tariffs.price(version, inputs, [*stand.get("premium_adjustments", ()), tariffs.adjustment_entry(adjustment)])
    except ValueError as error:
        return dict(result, problem=f"Der Tarif bietet keinen Beitrag. {error}")
    return dict(result, previous_premium=tariffs.calculation(db, stand)["quote"]["premium"], premium=price["premium"],
                currency=price["currency"])


def preview(product, version, percent, effective_from, reason, actor, path=None):
    """Speichert Prozentsatz, Bestand und erwartete Beiträge. Kein Vertrag wird geändert."""
    rules = _rules(product, version)
    percent, effective_from = rules.percent(percent), effective_date(effective_from)
    reason = payments.text_input(reason, "Eine Begründung", required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        if not today <= effective_from <= str(one_year_later(date.fromisoformat(today))):
            raise ValueError("Der Stichtag muss zwischen heute und einem Jahr im Voraus liegen.")
        if adjustments.undecided(db, product, version):
            raise ValueError("Für diesen Tarif wartet bereits eine Beitragsanpassung auf die Freigabe.")
        last = adjustments.last_approved_day(db, product, version)
        if last and effective_from < str(one_year_later(date.fromisoformat(last))):
            raise ValueError(f"Zum {last} ist bereits eine Anpassung freigegeben. Die nächste ist ein Jahr danach möglich.")
        values = {"id": 0, "product_id": product, "product_version": version, "percent": percent, "ruleset": rules.version,
                  "reason": reason, "actor": actor, "effective_at": effective_from}
        items = []
        for (policy_id,) in db.execute("""
            SELECT DISTINCT policy_id FROM policy_versions WHERE change_key = 'issue' AND effective_at < ? ORDER BY policy_id
        """, (effective_from,)).fetchall():
            forecast = _forecast(db, policy_id, values, today)
            if not forecast["problem"]:
                items.append(dict(forecast, policy_id=policy_id))
        if not items:
            raise ValueError("Kein Vertrag ist von dieser Anpassung betroffen.")
        adjustment_id = adjustments.create(db, values, items, recorded)
        return adjustments.overview(db, adjustment_id)[0]


def _decide(adjustment_id, action, path):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        action(db)
        return adjustments.overview(db, adjustment_id)[0]


def approve_adjustment(adjustment_id, actor, path=None):
    """Stimmt für die Geschäftsleitung zu. Nach der zweiten Zustimmung setzt der Tageslauf die Anpassung um. Die Rolle prüft die Schnittstelle."""
    return _decide(adjustment_id, lambda db: adjustments.approve(db, adjustment_id, actor, clock.utc_now()), path)


def reject_adjustment(adjustment_id, reason, actor, path=None):
    reason = payments.text_input(reason, "Eine Begründung", required=True)
    return _decide(adjustment_id, lambda db: adjustments.decide(db, adjustment_id, "rejected", reason, actor, clock.utc_now()), path)


def list_adjustments(path=None):
    with closing(open_store(path)) as db:
        return adjustments.overview(db)


def adjustment_details(adjustment_id, path=None):
    with closing(open_store(path)) as db:
        adjustments.get(db, adjustment_id)
        return dict(adjustments.overview(db, adjustment_id)[0], items=adjustments.items(db, adjustment_id, SHOWN_ITEMS))


def policies_due(db, today):
    return adjustments.policies_due(db, _horizon(today))


def adjust_due(db, policy_id, today):
    """Setzt fällige Anpassungen eines Vertrags um. Liefert Protokolltexte."""
    results = []
    for adjustment in adjustments.pending(db, policy_id, _horizon(today)):
        forecast = _forecast(db, policy_id, adjustment, today)
        if any(deaths.active(db, customer) or measures.portal_locked(db, customer)
               for customer in {holders.holder_at(db, policy_id, today), forecast["customer_id"]}):
            break  # Während einer Einschränkung wird nichts geändert, der nächste Lauf prüft erneut.
        if today < forecast["notify_from"]:
            break  # Anpassungen wirken in der Reihenfolge ihrer Stichtage.
        recorded, day = clock.utc_now(), forecast["effective_at"]
        if forecast["problem"]:
            adjustments.record(db, policy_id, adjustment, dict(forecast, reason=forecast["problem"]), "skipped", recorded)
            results.append((f"Anpassung {adjustment['id']} entfällt: {forecast['problem']}", None))
            continue
        version = product_version(adjustment["product_id"], adjustment["product_version"])
        higher = Decimal(forecast["premium"]) > Decimal(forecast["previous_premium"])
        until = str(version.adjustment_rules.terminable_until(date.fromisoformat(today))) if higher else None
        event = version.business_events.resolve("premium_adjustment", "insurer", "change")
        consequences.apply(db, event, consequences.Context(policy_id, recorded, {"effective_at": day}, change=dict(
            forecast, adjustment=adjustment, terminable_until=until, reason="Freigegebene Anpassung umgesetzt.")))
        results.append((f"Anpassung {adjustment['id']} zum {day}: {forecast['previous_premium']} auf {forecast['premium']} "
                        f"{forecast['currency']}", None))
    return results
