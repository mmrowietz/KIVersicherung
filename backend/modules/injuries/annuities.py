"""Renten nach Personenschäden (§ 843 BGB): Plan, Raten, Rückstellung und Prüfung. Zustände folgen aus den Einträgen."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from ...database.clock import business_day
from ..policies.periods import months_later

STATES = {"proposed": "Wartet auf Freigabe", "rejected": "Abgelehnt", "running": "Läuft", "ended": "Beendet"}
KINDS = {"grant": "Festsetzung", "change": "Änderung", "end": "Beendigung"}
OUTCOMES = {"approved": "Freigegeben", "rejected": "Abgelehnt"}
REVIEWS = {"unchanged": "Unverändert weiterzahlen", "adjust": "Änderung nötig"}
ACTOR = "Rentenregel"


@dataclass(frozen=True)
class AnnuityRules:
    version: str
    months: int           # Zeitraum einer Rate, sie ist im Voraus fällig
    review_months: int    # Spätestens dann prüft eine Person
    proof_days: int       # So alt darf der Lebensnachweis bei der Prüfung höchstens sein
    backlog_years: int    # So weit darf der Beginn zurückliegen

    def __post_init__(self):
        if not self.version or min(self.months, self.review_months, self.proof_days, self.backlog_years) < 1:
            raise ValueError("Die Regel für Renten ist ungültig.")


RULES = AnnuityRules("rente-demo-v1", months=3, review_months=12, proof_days=90, backlog_years=10)


def after(day, months):
    return str(months_later(date.fromisoformat(day), months))


def before(day):
    return str(date.fromisoformat(day) - timedelta(days=1))


def due_days(starts_on, until):
    """Fälligkeiten vom Beginn bis einschließlich ``until``. Gerechnet wird immer ab dem Beginn, damit der 31. nicht verrutscht."""
    step = 0
    while (day := after(starts_on, step * RULES.months)) <= until:
        yield day
        step += 1


def whole_periods(starts_on, ends_on):
    """Endet die Rente genau mit einer Rate? Ein angebrochener Zeitraum wäre eine eigene Entscheidung."""
    following = str(date.fromisoformat(ends_on) + timedelta(days=1))
    return following > starts_on and following in due_days(starts_on, following)


def decisions(db, annuity_id):
    """Festsetzung, Änderungen und Beendigung mit ihrer Freigabe, älteste zuerst."""
    return [dict(row, kind_label=KINDS[row["kind"]], state=row["outcome"] or "open", state_label=OUTCOMES.get(row["outcome"], "Wartet auf Freigabe")) for row in db.execute("""
        SELECT d.*, a.outcome, a.reason AS approval_reason, a.recorded_by AS approved_by, a.recorded_at AS approved_at
        FROM annuity_decisions d LEFT JOIN annuity_approvals a ON a.decision_id = d.id WHERE d.annuity_id = ? ORDER BY d.id""", (annuity_id,))]


def last_day(found):
    """Letzter Tag, für den noch eine Rate fällig werden kann, oder ``None`` bei einer Rente ohne festes Ende."""
    approved = [item for item in found if item["state"] == "approved"]
    days = [item["ends_on"] for item in approved if item["ends_on"]]
    return min(days) if days else None


def state(found, today):
    grant = found[0]
    if grant["state"] != "approved":
        return "rejected" if grant["state"] == "rejected" else "proposed"
    end = last_day(found)
    return "ended" if end and end < today else "running"


def describe(db, row, today):
    found = decisions(db, row["id"])
    reserves = [dict(item) for item in db.execute("SELECT * FROM annuity_reserves WHERE annuity_id = ? ORDER BY id DESC", (row["id"],))]
    paid = [dict(item) for item in db.execute("""SELECT p.*, o.number AS order_number FROM annuity_payments p JOIN payment_orders o ON o.annuity_payment_id = p.id
                                                WHERE p.annuity_id = ? ORDER BY p.due_on DESC""", (row["id"],))]
    reviews = [dict(item, outcome_label=REVIEWS[item["outcome"]]) for item in db.execute("SELECT * FROM annuity_reviews WHERE annuity_id = ? ORDER BY id DESC", (row["id"],))]
    current, grant = state(found, today), found[0]
    valid = [item for item in found if item["state"] == "approved" and item["kind"] != "end"]
    shown = (valid or [grant])[-1]
    item = dict(row, state=current, state_label=STATES[current], decisions=found, reserves=reserves, reserve=reserves[0] if reserves else None, payments=paid, reviews=reviews,
                starts_on=grant["starts_on"], ends_on=last_day(found) or grant["ends_on"], amount=shown["amount"], iban=shown["iban"],
                open_decision=next((entry for entry in found if entry["state"] == "open"), None))
    if item["reserve"]:
        since = sum((Decimal(entry["amount"]) for entry in paid if entry["recorded_at"] > item["reserve"]["recorded_at"]), Decimal(0))
        item["reserve"] = dict(item["reserve"], remaining=str(max(Decimal(item["reserve"]["amount"]) - since, Decimal(0)).quantize(Decimal("0.01"))))
    if current == "running":
        first = business_day(grant["approved_at"])
        item["review_due"] = reviews[0]["next_on"] if reviews else after(first, RULES.review_months)
        item["next_due"] = next_due(item, today)
    return item


def of_claim(db, claim_id, today):
    return [describe(db, row, today) for row in db.execute("SELECT * FROM annuities WHERE claim_id = ? ORDER BY id", (claim_id,)).fetchall()]


def listed(db, today):
    return [describe(db, row, today) for row in db.execute("""SELECT a.*, c.number AS claim_number FROM annuities a JOIN claims c ON c.id = a.claim_id ORDER BY a.id DESC""").fetchall()]


def find(db, annuity_id, today):
    row = db.execute("SELECT a.*, c.number AS claim_number FROM annuities a JOIN claims c ON c.id = a.claim_id WHERE a.id = ?", (annuity_id,)).fetchone()
    return row and describe(db, row, today)


def rate(item, day):
    """Die zu diesem Fälligkeitstag geltende freigegebene Festsetzung oder Änderung."""
    return [entry for entry in item["decisions"] if entry["state"] == "approved" and entry["kind"] != "end" and entry["starts_on"] <= day][-1]


def open_rates(item, until):
    """Fällige, noch nicht gezahlte Raten bis zu diesem Tag."""
    end, paid = last_day(item["decisions"]), {entry["due_on"] for entry in item["payments"]}
    return [(day, rate(item, day)) for day in due_days(item["starts_on"], min(until, end) if end else until) if day not in paid]


def next_due(item, today):
    """Nächste Rate, auch eine rückständige."""
    found = open_rates(item, after(today, RULES.months))
    return found[0][0] if found else None


def capital(db, claim_id, today, *, skip=None, items=None):
    """Was Renten eines Schadens voraussichtlich kosten: bestätigte Rückstellung. Abgelehnte und beendete zählen mit dem, was gezahlt ist. ``items`` begrenzt auf diese Teilschäden."""
    total = Decimal("0.00")
    for item in of_claim(db, claim_id, today):
        if item["id"] == skip or items is not None and item["item_id"] not in items:
            continue
        if item["state"] == "running" and item["reserve"]:
            total += Decimal(item["reserve"]["remaining"])
        total += sum((Decimal(entry["amount"]) for entry in item["payments"]), Decimal(0))
    return total


def running(db, policy_id, today):
    """Läuft zu Schäden dieses Vertrags noch eine Rente oder wartet eine auf die Freigabe?"""
    return any(item["state"] in ("running", "proposed") for row in db.execute("""SELECT DISTINCT a.claim_id FROM annuities a
        WHERE (SELECT policy_id FROM claim_assignments WHERE claim_id = a.claim_id ORDER BY id DESC LIMIT 1) = ?""", (policy_id,)).fetchall() for item in of_claim(db, row[0], today))


def last_record(db, policy_id):
    """Tag des letzten Eintrags zu Renten dieses Vertrags, für die Aufbewahrung."""
    found = db.execute("""SELECT MAX(stamp) FROM (SELECT MAX(d.recorded_at) AS stamp FROM annuity_decisions d JOIN annuities a ON a.id = d.annuity_id WHERE a.claim_id IN (
            SELECT claim_id FROM claim_assignments WHERE policy_id = ?1)
        UNION ALL SELECT MAX(p.recorded_at) FROM annuity_payments p JOIN annuities a ON a.id = p.annuity_id WHERE a.claim_id IN (SELECT claim_id FROM claim_assignments WHERE policy_id = ?1))""",
                       (policy_id,)).fetchone()[0]
    return business_day(found) if found else ""
