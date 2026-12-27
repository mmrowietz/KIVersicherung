"""Abschläge auf versicherte Teilschäden, deren Prüfung länger als einen Monat dauert (§ 14 Abs. 2 VVG).

Ob der Kunde einen Abschlag verlangen kann, entscheidet die Regel. Den Mindestbetrag schätzt eine Person, ebenso ob der Kunde die Verzögerung
verschuldet hat. Ein gewährter Abschlag ist ein Eintrag in ``claim_decisions`` mit ``advance``: Er lässt sich auszahlen, der Teilschaden bleibt offen.
"""
from datetime import date
from decimal import Decimal

from . import models
from ..policies.periods import months_later
from ...database.clock import business_day

RULESET = "claim-advance-demo-v1"
GROUNDS = {"customer_delay": "Die Prüfung lässt sich durch Ihr Verschulden nicht beenden",
           "no_minimum": "Ein Betrag, den wir voraussichtlich mindestens zahlen müssen, steht noch nicht fest"}
_REQUIRED = {"position", "assessment_id", "amount"}


def due_from(item):
    """Erster Tag, an dem ein Monat seit der Anzeige des Teilschadens vorbei ist."""
    reported = date.fromisoformat(business_day(item["recorded_at"]))
    return str(date.fromordinal(months_later(reported, 1).toordinal() + 1))


def undecided(claim):
    """Teilschäden, zu denen ein Abschlag in Betracht kommt."""
    return [item for item in claim["items"] if item["outcome"] == "insured" and item["decision"] is None]


def state(claim, today):
    """Stand für Kunde und Bearbeitung. ``request`` ist das offene Verlangen, es erledigt sich mit der Entscheidung über alle Teilschäden."""
    items = undecided(claim)
    first = min(map(due_from, items), default=None)
    request = claim["advance_request"] if items else None
    return {"from": first, "possible": first is not None and first <= today and request is None, "request": request}


def check_request(claim, today):
    current = state(claim, today)
    if current["from"] is None:
        raise ValueError("Zu diesem Schaden ist kein versicherter Teilschaden mehr offen. Ein Abschlag kommt nicht in Betracht.")
    if current["request"]:
        raise ValueError("Ein Abschlag ist bereits verlangt und wird geprüft.")
    if not current["possible"]:
        raise ValueError(f"Ein Abschlag lässt sich einen Monat nach der Meldung verlangen, hier ab dem {current['from']}.")


def read_answer(outcome, items, ground, reason):
    """Prüft Eingaben der entscheidenden Person. Liefert Beträge je Teilschaden, bei einer Ablehnung keine."""
    reason = models.text(reason, "Eine Begründung", models.MAX_ITEM, required=True)
    if outcome == "refused":
        if items or not isinstance(ground, str) or ground not in GROUNDS:
            raise ValueError("Eine Ablehnung nennt den gesetzlichen Grund und keinen Betrag.")
        return [], reason
    if outcome != "granted" or ground is not None or not isinstance(items, list) or not 1 <= len(items) <= models.MAX_ITEMS:
        raise ValueError("Bitte den Abschlag mit Beträgen gewähren oder mit Grund ablehnen.")
    result = []
    for item in items:
        if not isinstance(item, dict) or set(item) != _REQUIRED or type(item["position"]) is not int or type(item["assessment_id"]) is not int:
            raise ValueError("Jeder Abschlag benötigt Teilschaden, Deckungsprüfung und Betrag.")
        amount = models.amount(item["amount"], "Der Betrag")
        if amount is None or Decimal(amount) <= 0:
            raise ValueError("Ein Abschlag liegt über null.")
        result.append(dict(item, amount=amount))
    if len({item["position"] for item in result}) != len(result):
        raise ValueError("Je Teilschaden ist nur ein Abschlag möglich.")
    return result, reason


def check_amounts(claim, granted, today):
    """``amount`` ist die Summe aller Abschläge zum Teilschaden, ein weiterer muss den bisherigen deshalb übersteigen."""
    open_items = {item["position"]: item for item in undecided(claim) if due_from(item) <= today}
    for entry in granted:
        item = open_items.get(entry["position"])
        if item is None:
            raise ValueError(f"Zu Teilschaden Nr. {entry['position']} kommt derzeit kein Abschlag in Betracht.")
        if item["advance"] and Decimal(entry["amount"]) <= Decimal(item["advance"]["amount"]):
            raise ValueError(f"Zu Teilschaden Nr. {entry['position']} sind bereits {item['advance']['amount']} {item['currency']} Abschlag gewährt. "
                             "Der neue Gesamtbetrag muss höher sein.")


def _entry(actor, recorded):
    return {"recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}


def _insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def request(db, claim_id, channel, actor, recorded):
    return _insert(db, "claim_advance_requests", {"claim_id": claim_id, "channel": channel, "ruleset": RULESET, **_entry(actor, recorded)})


def answer(db, request_id, outcome, ground, reason, actor, recorded):
    return _insert(db, "claim_advance_answers", {"request_id": request_id, "outcome": outcome, "ground": ground, "reason": reason, **_entry(actor, recorded)})


def history(db, claim_id):
    """Alle Verlangen mit ihrer Antwort, das älteste zuerst."""
    return [dict(row, ground_label=GROUNDS.get(row["ground"])) for row in db.execute("""
        SELECT r.id, r.channel, r.recorded_by, r.recorded_at, a.outcome, a.ground, a.reason, a.recorded_by AS answered_by, a.recorded_at AS answered_at
        FROM claim_advance_requests r LEFT JOIN claim_advance_answers a ON a.request_id = r.id WHERE r.claim_id = ? ORDER BY r.id
    """, (claim_id,))]


def pending(db):
    """Schäden mit unbeantwortetem Verlangen, das älteste zuerst."""
    return [row[0] for row in db.execute("""SELECT claim_id FROM claim_advance_requests r
        WHERE NOT EXISTS (SELECT 1 FROM claim_advance_answers a WHERE a.request_id = r.id) ORDER BY r.id""")]
