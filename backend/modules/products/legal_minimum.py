"""Gesetzliche Mindestanforderungen an Widerruf, Kündigung und Verlängerung einer Produktversion.

Produkte legen ihre Regeln selbst fest. Hier steht je Sparte die Grenze, hinter die sie zum Nachteil des Kunden nicht zurückfallen dürfen.
Die Zahlen folgen den gespeicherten Gesetzestexten und sind nicht juristisch geprüft.
"""
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from functools import lru_cache

from ..policies.periods import months_later

CUSTOMER_RULES = ("any_day", "insurance_year_end")  # Kündigungstermine, die eine Kundenkündigung ausführen kann


@dataclass(frozen=True)
class LegalMinimum:
    line_id: str
    version: str
    as_of: date  # Stand der zugrunde gelegten Vorschriften
    claim_provision: str
    withdrawal_days: int = 14
    withdrawal_longest_months: int = 12
    customer_notice_months: int = 3  # Höchstens
    insurer_notice_months: int = 1
    claim_notice_months: int = 1
    increase_months: int = 1  # Sonderkündigung und Mitteilung vor einer Beitragserhöhung
    renewal_years: int = 1  # Höchstens


LINES = {item.line_id: item for item in (
    LegalMinimum("privathaftpflicht", "phv-gesetz-v3", date(2026, 12, 25), "§§ 92, 111 VVG"),
)}


@dataclass(frozen=True)
class Check:
    code: str
    label: str
    provision: str
    required: str
    actual: str
    met: bool


@lru_cache
def _month_days(months):
    """Kürzeste und längste Dauer einer Monatsfrist in Tagen."""
    days = [(months_later(day, months) - day).days for day in (date(2027, 1, 1) + timedelta(days=n) for n in range(731))]
    return min(days), max(days)


def _count(number, one, many):
    return f"{number} {one if number == 1 else many}"


def _months(number):
    return _count(number, "Monat", "Monate")


def _notice(event):
    if event.notice_days is None:
        return "keine eigene Vorfrist"
    return f"{event.notice_days} Tage" + (f", mindestens {_months(event.notice_months)}" if event.notice_months else "") + (
        f", ab Zugang nach {_count(event.delivery_days, 'Tag', 'Tagen')}")


def _at_least(event, months):
    """Ob die Vorfrist ab Zugang an jedem Tag des Jahres mindestens so lang wie die Monatsfrist ist."""
    return event.delivery_days > 0 and (event.notice_months >= months or (event.notice_days or 0) >= _month_days(months)[1])


def _yes(value):
    return "ja" if value else "nein"


def checks(version):
    """Vergleicht eine Produktversion mit den Mindestanforderungen ihrer Sparte."""
    law = LINES.get(version.acceptance_rules.line_id)
    if law is None:
        raise ValueError(f"Für die Sparte {version.acceptance_rules.line_id} fehlen gesetzliche Mindestanforderungen.")
    terms, result = version.termination_terms, []

    def add(code, label, provision, required, actual, met):
        result.append(Check(code, label, provision, required, actual, bool(met)))

    add("withdrawal_days", "Widerrufsfrist", "§ 8 Abs. 1 VVG", f"mindestens {law.withdrawal_days} Tage",
        f"{terms.application_withdrawal_days} Tage", terms.application_withdrawal_days >= law.withdrawal_days)
    add("withdrawal_longest", "Längste Widerrufsdauer bei fehlenden Unterlagen", "§ 8 Abs. 4 VVG",
        f"mindestens {_months(law.withdrawal_longest_months)} und {law.withdrawal_days} Tage",
        f"{_months(terms.withdrawal_longest_months)} und {terms.application_withdrawal_days} Tage",
        terms.withdrawal_longest_months >= law.withdrawal_longest_months and terms.application_withdrawal_days >= law.withdrawal_days)
    free = "customer_request" in version.termination_reasons.withdrawal_codes
    add("withdrawal_reason", "Widerruf ohne Begründung", "§ 8 Abs. 1 VVG", "ja", _yes(free), free)

    events = {event.code: event for event in version.business_events.events()} if version.business_events else {}
    shortest, _ = _month_days(law.customer_notice_months)
    add("customer_notice", "Kündigungsfrist des Kunden", "§ 11 Abs. 3 VVG", f"höchstens {_months(law.customer_notice_months)} ({shortest} Tage)",
        f"{terms.cancellation_notice_days} Tage", terms.cancellation_notice_days <= shortest)
    if not events:  # Ohne Vorgänge entsteht kein Vertrag.
        return tuple(result)

    withdrawal = events.get("application_withdrawal")
    needed = {"revoke_application", "revoke_contract", "settle_premium", "order_refund"}
    allowed = (withdrawal is not None and withdrawal.state == "implemented" and withdrawal.effective_rule == "withdrawal"
               and withdrawal.preconditions == ("withdrawal_period",) and needed <= set(withdrawal.consequences))
    add("withdrawal_right", "Widerruf mit Erstattung", "§§ 8 Abs. 1, 9 VVG", "ja", _yes(allowed), allowed)

    own = events.get("customer_cancellation")
    # Eine Vorfrist im Vorgang bliebe wirkungslos, sie gehört in die Produktfristen.
    allowed = own is not None and own.state == "implemented" and own.effective_rule in CUSTOMER_RULES and not own.preconditions \
        and own.notice_days is None and "end_contract" in own.consequences
    add("customer_right", "Kündigung durch den Kunden", "§ 11 Abs. 2 VVG", "spätestens zum Ende jedes Versicherungsjahres, ohne Bedingung",
        {"any_day": "zu jedem Tag", "insurance_year_end": "zum Ende jedes Versicherungsjahres"}[own.effective_rule] if allowed else "nicht vorgesehen",
        allowed)

    ordinary = events.get("insurer_ordinary")
    if ordinary:
        add("insurer_notice", "Ordentliche Kündigungsfrist des Versicherers", "§ 11 Abs. 3 VVG",
            f"mindestens {_months(law.insurer_notice_months)} ab Zugang", _notice(ordinary), _at_least(ordinary, law.insurer_notice_months))
        add("insurer_day", "Kündigungstermin des Versicherers", "§ 11 Abs. 2 VVG", "nur zum Ende eines Versicherungsjahres",
            "nur zum Ende eines Versicherungsjahres" if ordinary.effective_rule == "insurance_year_end" else "abweichend",
            ordinary.effective_rule == "insurance_year_end")
        insurer = max(ordinary.notice_days or 0, _month_days(ordinary.notice_months)[0])
        add("equal_notice", "Frist des Kunden im Vergleich zum Versicherer", "§§ 11 Abs. 3, 18 VVG", f"nicht länger ({insurer} Tage)",
            f"{terms.cancellation_notice_days} Tage", terms.cancellation_notice_days <= insurer)
    claim = events.get("insurer_after_claim")
    if claim:
        met = _at_least(claim, law.claim_notice_months) and "recent_claim_benefit" in claim.preconditions
        add("claim_notice", "Kündigung des Versicherers nach einem Schaden", law.claim_provision,
            f"mindestens {_months(law.claim_notice_months)} ab Zugang, nur innerhalb eines Monats nach der Entscheidung",
            _notice(claim) + ("" if "recent_claim_benefit" in claim.preconditions else ", ohne zeitliche Grenze"), met)
    if version.claim_rules:
        own = events.get("customer_after_claim")
        met = (own is not None and own.state == "implemented" and own.effective_rule == "after_claim_decision"
               and own.preconditions == ("recent_claim_decision",) and "end_contract" in own.consequences)
        add("customer_claim_right", "Kündigung durch den Kunden nach einem Schaden", law.claim_provision,
            f"mindestens {_months(law.claim_notice_months)} nach der Entscheidung, mit sofortiger Wirkung möglich",
            _months(terms.claim_cancellation_months) + " nach Zugang der Entscheidung" if met else "nicht oder nur eingeschränkt vorgesehen",
            met and terms.claim_cancellation_months >= law.claim_notice_months)
    default = events.get("payment_default")
    if default:
        met = "completed_dunning" in default.preconditions and "offer_cure" in default.consequences and default.delivery_days > 0 \
            and "payment_default_cure" in events
        add("payment_default", "Kündigung wegen Zahlungsverzugs", "§ 38 VVG", "nur nach Mahnung mit Zahlungsfrist, unwirksam bei Zahlung innerhalb eines Monats",
            "eingehalten" if met else "abweichend", met)
        rescission = events.get("first_premium_rescission")
        met = (rescission is not None and rescission.preconditions == ("completed_first_premium_dunning",)
               and rescission.effective_rule == "contract_start" and "settle_premium" in rescission.consequences)
        add("first_premium", "Nicht gezahlter Erstbeitrag", "§§ 37, 39 VVG", "Rücktritt statt Kündigung, ohne Anspruch auf den Beitrag",
            "eingehalten" if met else "abweichend", met)
    rules = version.adjustment_rules
    if rules:
        special = events["special_cancellation"]
        met = (rules.termination_months >= law.increase_months and rules.delivery_days > 0 and special.state == "implemented"
               and special.effective_rule == "announced_adjustment" and special.preconditions == ("premium_increase",)
               and "end_contract" in special.consequences)
        add("increase_right", "Sonderkündigung nach Beitragserhöhung", "§ 40 Abs. 1 VVG", f"mindestens {_months(law.increase_months)} ab Zugang der Mitteilung",
            _months(rules.termination_months) + ("" if met else ", eingeschränkt"), met)
        ahead = rules.notice_days - rules.delivery_days
        add("increase_notice", "Mitteilung vor einer Beitragserhöhung", "§ 40 Abs. 1 VVG", f"mindestens {_months(law.increase_months)} vorher",
            f"{ahead} Tage vorher zugegangen", ahead >= _month_days(law.increase_months)[1])
    if version.renewal_rules:
        years = version.renewal_rules.years
        add("renewal", "Automatische Verlängerung", "§ 11 Abs. 1 VVG", f"höchstens {_count(law.renewal_years, 'Jahr', 'Jahre')}", _count(years, "Jahr", "Jahre"),
            years <= law.renewal_years)
    return tuple(result)


def require(version):
    """Weist eine Produktversion ab, die Kunden schlechter stellt als das Gesetz."""
    broken = [item for item in checks(version) if not item.met]
    if broken:
        raise ValueError(f"{version.product.id} {version.version} unterschreitet gesetzliche Mindestanforderungen: " + "; ".join(
            f"{item.label} ({item.provision}): {item.actual}, verlangt {item.required}" for item in broken) + ".")


def describe(version):
    law = LINES[version.acceptance_rules.line_id]
    return {"version": law.version, "as_of": str(law.as_of), "checks": [asdict(item) for item in checks(version)]}
