"""Forderungssachen: Vorschlag, eine offene Forderung gerichtlich geltend zu machen, und seine Freigabe durch eine sachkundige Person.

Bei einem Rückgriff (``recourse_id``) ist ein Dritter der Gegner. Kunde, Vertrag und Schaden bleiben die des Falls, der Kunde erfährt davon nichts.

Das Verfahren selbst führt ``proceedings``. Der Stand folgt aus Entscheidungen und Verfahren.
"""
import json
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from . import proceedings
from .journal import _insert
from ...database.clock import business_day


@dataclass(frozen=True)
class RecoveryRules:
    version: str
    reclaim_days: int  # So lange nach der Schadenentscheidung hat der Kunde Zeit, eine Rückforderung zu begleichen

    def __post_init__(self):
        if not self.version or self.reclaim_days < 1:
            raise ValueError("Regelversion und eine positive Zahlungsfrist werden benötigt.")

    def reclaim_due(self, decided_on):
        return str(date.fromisoformat(decided_on) + timedelta(days=self.reclaim_days))


RULES = RecoveryRules("recovery-demo-v1", 30)
ROUTES = {"payment_order": "Mahnbescheid beantragen", "recovery": "Klage erheben"}
STATES = {"open": "Wartet auf Freigabe", "approved": "Freigegeben, noch nicht eingereicht", "filed": "Eingereicht", "completed": "Verfahren beendet",
          "rejected": "Abgelehnt", "withdrawn": "Zurückgezogen", "lapsed": "Verfallen"}
WAITING = ("open", "approved")
RUNNING = (*WAITING, "filed")


class UnknownRecovery(ValueError):
    pass


def _entry(actor, recorded):
    return {"recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}


def create(db, owner, route, reason, items, previous_id, actor, recorded):
    """``owner`` nennt Kunde, Vertrag und gegebenenfalls Schaden und Rückgriff, ``items`` die Forderungen mit ihrem heute offenen Betrag."""
    recovery_id, year = str(uuid4()), business_day(recorded)[:4]
    count = db.execute("SELECT COUNT(*) FROM recoveries WHERE number LIKE ?", (f"FOR-{year}-%",)).fetchone()[0]
    _insert(db, "recoveries", {"id": recovery_id, "number": f"FOR-{year}-{count + 1:06d}", **owner, "route": route, "reason": reason,
                               "previous_id": previous_id, "ruleset": RULES.version, **_entry(actor, recorded)})
    for position, item in enumerate(items, 1):
        _insert(db, "recovery_items", {
            "recovery_id": recovery_id, "position": position, **item["columns"], "label": item["label"], "due_date": item["due"], "amount": item["open"],
            "currency": item["currency"], "recorded_at": recorded, "effective_at": business_day(recorded)})
    return recovery_id


def decide(db, recovery_id, outcome, reason, actor, recorded):
    _insert(db, "recovery_decisions", {"recovery_id": recovery_id, "outcome": outcome, "reason": reason, **_entry(actor, recorded)})


def items(db, recovery_id):
    return [dict(row, key=key_of(row)) for row in db.execute("""SELECT id, position, invoice_id, installment_id, claim_item_id, recourse_id, label, due_date, amount, currency
        FROM recovery_items WHERE recovery_id = ? ORDER BY position""", (recovery_id,))]


def key_of(columns):
    """Forderung in Schnittstellen und im Vergleich: Rate, Rechnung, Teilschaden oder Rückgriff."""
    if columns["recourse_id"]:
        return f"recourse:{columns['recourse_id']}"
    return f"claim_item:{columns['claim_item_id']}" if columns["claim_item_id"] else f"charge:{columns['installment_id'] or columns['invoice_id']}"


def decisions(db, recovery_id):
    return [dict(row) for row in db.execute(
        "SELECT outcome, reason, recorded_by, recorded_at FROM recovery_decisions WHERE recovery_id = ? ORDER BY id", (recovery_id,))]


def _described(db, row):
    item = dict(row)
    known, decided = proceedings.of_recovery(db, item["id"]), decisions(db, item["id"])
    state = ("completed" if known and all(entry["state"] == "ended" for entry in known) else "filed" if known else decided[-1]["outcome"] if decided else "open")
    found = items(db, item["id"])
    return dict(item, items=found, decisions=decided, amount=str(sum((Decimal(entry["amount"]) for entry in found), Decimal("0.00"))), currency=found[0]["currency"],
                state=state, state_label=STATES[state], route_label=ROUTES[item["route"]], proceedings=known)


_SELECT = "SELECT id, number, customer_id, policy_id, claim_id, recourse_id, route, reason, previous_id, ruleset, recorded_by, recorded_at FROM recoveries"


def find(db, recovery_id):
    row = db.execute(f"{_SELECT} WHERE id = ?", (recovery_id,)).fetchone() if isinstance(recovery_id, str) else None
    if row is None:
        raise UnknownRecovery("Forderungssache nicht gefunden.")
    return _described(db, row)


def of_policy(db, policy_id, members):
    """Forderungssachen zu einem Vertrag dieses Kunden."""
    return [_described(db, row) for row in db.execute(f"{_SELECT} WHERE policy_id = ? AND customer_id IN (SELECT value FROM json_each(?)) ORDER BY number",
                                                      (policy_id, json.dumps(list(members)))).fetchall()]


_WITHOUT_END = """NOT EXISTS (SELECT 1 FROM recovery_decisions d WHERE d.recovery_id = recoveries.id AND d.outcome <> 'approved')
    AND (NOT EXISTS (SELECT 1 FROM proceedings p WHERE p.recovery_id = recoveries.id) OR EXISTS (SELECT 1 FROM proceedings p WHERE p.recovery_id = recoveries.id
        AND NOT EXISTS (SELECT 1 FROM proceeding_entries e WHERE e.proceeding_id = p.id AND e.ends = 1)))"""


def running(db):
    """Vorschläge und eingereichte Verfahren, die nicht beendet sind."""
    return [_described(db, row) for row in db.execute(f"{_SELECT} WHERE {_WITHOUT_END} ORDER BY number").fetchall()]


def finished(db, limit):
    """Zuletzt beendete Forderungssachen und die Gesamtzahl aller."""
    rows = db.execute(f"{_SELECT} WHERE NOT ({_WITHOUT_END}) ORDER BY recorded_at DESC, number DESC LIMIT ?", (limit,)).fetchall()
    return [_described(db, row) for row in rows], db.execute("SELECT COUNT(*) FROM recoveries").fetchone()[0]


def _titled(recovery):
    """Steht dem Versicherer aus dem letzten Verfahren ein Betrag zu? Er lässt sich nicht erneut geltend machen."""
    last = recovery["proceedings"][-1] if recovery["proceedings"] else None
    return recovery["state"] == "completed" and last["outcome"] in proceedings.PAYING


def taken(db, policy_id, claim_id=None, but=()):
    """Forderungen zu diesem Vertrag oder Schaden, die schon geltend gemacht oder zugesprochen sind. ``but`` nennt Sachen, die nicht zählen."""
    known = [_described(db, row) for row in db.execute(f"{_SELECT} WHERE policy_id = ? OR claim_id = ?", (policy_id, claim_id)).fetchall()]
    return {item["key"] for recovery in known if recovery["id"] not in but and (recovery["state"] in RUNNING or _titled(recovery))
            for item in recovery["items"]}


def is_open(db, policy_id, members):
    return any(recovery["state"] in RUNNING for recovery in of_policy(db, policy_id, members))


def last_record(db, policy_id, members):
    """Tag des letzten Eintrags zu Forderungssachen dieses Kunden am Vertrag. Leer ohne Eintrag."""
    own = "SELECT id FROM recoveries WHERE policy_id = :policy AND customer_id IN (SELECT value FROM json_each(:members))"
    inside = f"SELECT id FROM proceedings WHERE recovery_id IN ({own})"
    last = db.execute(f"""
        SELECT MAX(recorded_at) FROM (SELECT recorded_at FROM recoveries WHERE id IN ({own})
            UNION ALL SELECT recorded_at FROM recovery_decisions WHERE recovery_id IN ({own})
            UNION ALL SELECT recorded_at FROM proceedings WHERE id IN ({inside})
            UNION ALL SELECT recorded_at FROM proceeding_entries WHERE proceeding_id IN ({inside})
            UNION ALL SELECT recorded_at FROM proceeding_costs WHERE proceeding_id IN ({inside}))
    """, {"policy": policy_id, "members": json.dumps(list(members))}).fetchone()[0]
    return business_day(last) if last else ""
