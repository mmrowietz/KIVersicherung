"""Anfechtbare Entscheidungen aus dem Bestand. Jede behält ihre Kennung, damit ihr damaliger Stand Grundlage der Prüfung bleibt."""
import json
from dataclasses import dataclass
from decimal import Decimal

from . import clock, settlement
from .cancellation_journal import current_cancellation
from ..modules.claims.decisions import OUTCOMES
from ..modules.customers import identity
from ..modules.customers.privacy import erasure_journal
from ..modules.disputes import assessments, journal
from ..modules.policies import holders
from ..modules.policies.change_types import INSURER_TERMINATIONS, LABELS

_REFUSED = {
    "customer_cancellation": "Abgelehnte Kündigung", "special_cancellation": "Abgelehnte Sonderkündigung",
    "customer_after_claim": "Abgelehnte Kündigung nach einem Schaden", "application_withdrawal": "Abgelehnter Widerruf",
    "tariff_change": "Abgelehnter Tarifwechsel", "policyholder_change": "Abgelehnter Wechsel des Versicherungsnehmers",
    "contract_renewal": "Abgelehnte Verlängerung", "risk_lapsed": "Abgelehnte Meldung zum Wegfall des Risikos",
    "double_insurance": "Abgelehnte Meldung einer doppelten Versicherung"}
LEGAL_KINDS = ("insurer_cancellation",)  # Diese Fälle bearbeitet nur, wer auch die Rolle ``legal`` hat.
_REVIEW = """SELECT id, change_code, policy_id, COALESCE(previous_customer_id, customer_id) AS customer_id, adjustment_id, recorded_by, recorded_at
             FROM change_reviews"""


@dataclass(frozen=True)
class Decision:
    kind: str
    id: str
    label: str
    day: str | None  # Tag der Entscheidung, bei einer allgemeinen Beschwerde leer
    customer_id: str | None = None
    policy_id: str | None = None
    application_id: str | None = None
    claim_id: str | None = None

    @property
    def key(self):
        return f"{self.kind}:{self.id}"


def _day(row):
    return clock.business_day(row["recorded_at"])


def _claim_decision(row):
    return Decision("claim_decision", str(row["id"]), f"{OUTCOMES[row['outcome']]} zu Schaden {row['number']}, Teilschaden {row['position']}",
                    _day(row), row["customer_id"], row["policy_id"], claim_id=row["claim_id"])


def _claim_cover(row):
    return Decision("claim_cover", str(row["id"]), f"Kein Versicherungsschutz für Schaden {row['number']}, Teilschaden {row['position']}",
                    _day(row), row["customer_id"], row["policy_id"], claim_id=row["claim_id"])


def _review(kind, label):
    def build(row):
        return Decision(kind, str(row["id"]), f"{label(row['change_code'])}, Vertrag {row['policy_id']}", _day(row), row["customer_id"],
                        row["policy_id"])
    return build


_cancellation = _review("insurer_cancellation", LABELS.get)
_refusal = _review("request_refusal", _REFUSED.get)
_adjustment = _review("premium_adjustment", lambda code: "Beitragsanpassung")


def _invoice(row):
    amount = Decimal(row["amount"])
    return Decision("invoice", row["id"], f"{'Gutschrift' if amount < 0 else 'Rechnung'} {row['number']} über {abs(amount)} {row['currency']}",
                    _day(row), row["customer_id"], row["policy_id"])


def _notice(row):
    return Decision("dunning_notice", str(row["id"]), f"{row['stage']}. Mahnung über {row['amount']} {row['currency']}", _day(row),
                    row["customer_id"], row["policy_id"])


def _application(row):
    return Decision("application_refusal", str(row["id"]), f"Ablehnung des Antrags {row['application_id']}", _day(row), row["customer_id"],
                    application_id=row["application_id"])


_ITEMS = """FROM claim_items i JOIN claims c ON c.id = i.claim_id
    JOIN claim_item_assessments s ON s.item_id = i.id JOIN claim_assignments a ON a.id = s.assignment_id"""
_SOURCES = {
    "claim_decision": (f"""SELECT d.id, d.outcome, d.recorded_at, d.recorded_by, c.number, i.position, i.claim_id, c.customer_id, a.policy_id
                           {_ITEMS} JOIN claim_decisions d ON d.assessment_id = s.id""", "d.id", _claim_decision),
    "claim_cover": (f"""SELECT s.id, s.recorded_at, s.recorded_by, c.number, i.position, i.claim_id, c.customer_id, a.policy_id {_ITEMS}""",
                    "s.id", _claim_cover),
    "insurer_cancellation": (_REVIEW, "id", _cancellation), "request_refusal": (_REVIEW, "id", _refusal),
    "premium_adjustment": (_REVIEW, "id", _adjustment),
    "invoice": ("SELECT id, number, amount, currency, policy_id, customer_id, recorded_at FROM invoices", "id", _invoice),
    "dunning_notice": ("""SELECT n.id, n.stage, n.amount, n.currency, n.recorded_at, c.policy_id, c.customer_id
                          FROM dunning_notices n JOIN dunning_cases c ON c.id = n.case_id""", "n.id", _notice),
    "application_refusal": ("""SELECT d.id, d.recorded_at, d.application_id, a.customer_id
                               FROM application_decisions d JOIN applications a ON a.id = d.application_id""", "d.id", _application),
}


def _select(db, kind, condition, *params):
    source, _, build = _SOURCES[kind]
    return [build(row) for row in db.execute(f"{source} WHERE {condition}", params).fetchall()]


def complaint(policy_id, customer_id=None):
    return Decision("complaint", policy_id, f"Vertrag {policy_id}, keine bestimmte Entscheidung", None, customer_id, policy_id)


def describe(db, kind, decision_id):
    """Bezeichnung und Tag einer angefochtenen Entscheidung, auch wenn sie inzwischen ersetzt ist."""
    return complaint(decision_id) if kind == "complaint" else _select(db, kind, f"{_SOURCES[kind][1]} = ?", decision_id)[0]


def deciders(db, kind, decision_id):
    """Alle, die diese Entscheidung getroffen oder freigegeben oder schon über einen Einspruch dagegen entschieden haben."""
    earlier = assessments.earlier_deciders(db, kind, decision_id)
    if kind in ("invoice", "dunning_notice", "application_refusal", "complaint"):
        return earlier
    source, key, _ = _SOURCES[kind]
    row = db.execute(f"{source} WHERE {key} = ?", (decision_id,)).fetchone()
    names = {row["recorded_by"], *earlier}
    if kind == "premium_adjustment":
        names |= {name for (name,) in db.execute("""
            SELECT recorded_by FROM premium_adjustments WHERE id = ? UNION SELECT recorded_by FROM premium_adjustment_decisions WHERE adjustment_id = ?
            UNION SELECT recorded_by FROM premium_adjustment_approvals WHERE adjustment_id = ?
        """, (row["adjustment_id"],) * 3)}
    return names - {None}


def _of_contract(db, policy_id, members):
    """Entscheidungen zu einem Vertrag, die diesen Kunden betreffen. Von wiederholten Ablehnungen zählt die letzte."""
    marks = ", ".join("?" for _ in members)
    result = [complaint(policy_id, identity.canonical(db, members[0]))]
    owners = holders.owners_when_recorded(db, policy_id)
    current = current_cancellation(db, policy_id)
    ended_by = current and json.loads(current["snapshot"]).get("cancelled_by")
    latest = {}
    for row in db.execute(f"{_REVIEW} WHERE policy_id = ? ORDER BY id", (policy_id,)).fetchall():
        latest[row["change_code"], row["adjustment_id"]] = dict(row, customer_id=row["customer_id"] or next(
            span["customer_id"] for span in reversed(owners) if span["from"] <= row["recorded_at"]))
    outcomes = dict(db.execute("SELECT id, outcome FROM change_reviews WHERE policy_id = ?", (policy_id,)).fetchall())
    reversed_ones = {row[0] for row in db.execute("SELECT r.id FROM change_reviews r JOIN policy_change_withdrawals w ON w.change_id = r.change_id "
                                                  "WHERE r.policy_id = ?", (policy_id,))}
    cancelled = max((row["id"] for (code, _), row in latest.items() if code in INSURER_TERMINATIONS and outcomes[row["id"]] == "accepted"), default=None)
    for (code, _), row in latest.items():
        outcome = outcomes[row["id"]]
        build = (_cancellation if ended_by == "insurer" and row["id"] == cancelled else
                 _refusal if code in _REFUSED and outcome == "rejected" else
                 _adjustment if code == "premium_adjustment" and outcome == "adjusted" and row["id"] not in reversed_ones else None)
        if build and row["customer_id"] in members:
            result.append(build(row))
    result += _select(db, "invoice", f"policy_id = ? AND customer_id IN ({marks})", policy_id, *members)
    result += _select(db, "dunning_notice", f"c.policy_id = ? AND c.customer_id IN ({marks}) "
                      "AND n.stage = (SELECT MAX(stage) FROM dunning_notices WHERE case_id = c.id)", policy_id, *members)
    return result


def _of_claims(db, policies, members):
    marks, own = ", ".join("?" for _ in members), ", ".join("?" for _ in policies)
    scope = (f"c.customer_id IN ({marks}) AND a.policy_id IN ({own}) AND s.id = (SELECT MAX(id) FROM claim_item_assessments WHERE item_id = i.id)")
    decided = _select(db, "claim_decision", f"{scope} AND d.id = (SELECT MAX(id) FROM claim_decisions WHERE assessment_id = s.id) "
                      "AND d.outcome <> 'full' AND d.advance = 0", *members, *policies)
    return decided + _select(db, "claim_cover", f"{scope} AND s.outcome = 'not_insured' AND NOT EXISTS "
                             "(SELECT 1 FROM claim_decisions WHERE assessment_id = s.id)", *members, *policies)


def _of_applications(db, condition, *params):
    return [item for item in _select(db, "application_refusal", f"{condition} AND d.outcome = 'rejected' AND d.id = "
                                     "(SELECT MAX(id) FROM application_decisions WHERE application_id = a.id)", *params)
            if not erasure_journal.application_erased(db, item.application_id)]


def of_application(db, application_id):
    """Ablehnung eines Antrags, der noch keinem Kunden gehört. Sonst steht sie beim Kunden."""
    return _of_applications(db, "a.id = ? AND a.customer_id IS NULL", application_id)


def of_customer(db, customer_id, today):
    """Alle Entscheidungen, gegen die dieser Kunde Einspruch einlegen kann, die neueste zuerst."""
    members = identity.members(db, customer_id)
    policies = settlement.own_policies(db, customer_id, today)
    result = [item for policy_id in policies for item in _of_contract(db, policy_id, members)] + _of_claims(db, policies, members)
    result += _of_applications(db, f"a.customer_id IN ({', '.join('?' for _ in members)})", *members)
    return sorted(result, key=lambda item: (item.day or "", item.key), reverse=True)


def is_open(db, decision):
    return journal.open_about(db, decision.kind, decision.id) is not None
