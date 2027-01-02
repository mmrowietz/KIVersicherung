"""Protokoll des Rückgriffs: Beteiligte, Prüfungen der Regel, Fälle, Forderungen, Antworten und Eingänge. Der Stand folgt aus den Einträgen."""
import json
from decimal import Decimal

from . import recourse
from ...database.clock import business_day

ZERO = recourse.ZERO


class UnknownCase(ValueError):
    pass


def insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


# Beteiligte

def _party(row):
    item = dict(row)
    return dict(item, root_id=item["root_id"] or item["id"], kind_label=recourse.KINDS[item["kind"]], relation_label=recourse.RELATIONS[item["relation"]], liable_label=recourse.LIABLE[item["liable"]])


_PARTY = "SELECT id, claim_id, root_id, kind, name, street, postal_code, city, relation, liable, facts, channel, recorded_by, recorded_at FROM claim_third_parties"


def parties(db, claim_id):
    """Geltende Fassung je Beteiligtem, in der Reihenfolge der ersten Meldung."""
    found = {}
    for row in db.execute(f"{_PARTY} WHERE claim_id = ? ORDER BY id", (claim_id,)):
        item = _party(row)
        found[item["root_id"]] = dict(item, versions=found.get(item["root_id"], {"versions": 0})["versions"] + 1)
    return list(found.values())


def party(db, root_id):
    return _party(db.execute(f"{_PARTY} WHERE id = ?1 OR root_id = ?1 ORDER BY id DESC LIMIT 1", (root_id,)).fetchone())


def reported_by_customer(db, claim_id):
    """Was der Kunde selbst gemeldet hat, in seiner Fassung."""
    return [dict(row, kind_label=recourse.KINDS[row["kind"]], relation_label=recourse.RELATIONS[row["relation"]]) for row in db.execute(
        "SELECT kind, name, relation, facts, recorded_at FROM claim_third_parties WHERE claim_id = ? AND channel = 'customer' ORDER BY id", (claim_id,))]


# Prüfungen

_PAID = """SELECT i.claim_id, d.recorded_at FROM claim_payment_decisions d JOIN claim_payments p ON p.id = d.payment_id JOIN claim_items i ON i.id = p.item_id WHERE d.outcome = 'approved'
    UNION ALL SELECT a.claim_id, p.recorded_at FROM annuity_payments p JOIN annuities a ON a.id = p.annuity_id"""


def due(db):
    """Schäden mit einer Zahlung, zu denen seit der letzten Prüfung Zahlungen, Rückzahlungen oder Angaben zu Beteiligten hinzukamen."""
    return [row[0] for row in db.execute(f"""
        WITH paid AS ({_PAID}), moved AS (SELECT claim_id, recorded_at FROM paid
            UNION ALL SELECT i.claim_id, r.recorded_at FROM claim_repayments r JOIN claim_items i ON i.id = r.item_id
            UNION ALL SELECT claim_id, recorded_at FROM claim_third_parties)
        SELECT m.claim_id FROM moved m WHERE m.claim_id IN (SELECT claim_id FROM paid) GROUP BY m.claim_id
        HAVING MAX(m.recorded_at) > COALESCE((SELECT MAX(recorded_at) FROM recourse_checks WHERE claim_id = m.claim_id), '') ORDER BY MIN(m.recorded_at)""")]


def annuities_paid(db, claim_id):
    return sum((Decimal(row[0]) for row in db.execute("SELECT p.amount FROM annuity_payments p JOIN annuities a ON a.id = p.annuity_id WHERE a.claim_id = ?", (claim_id,))), ZERO)


def record_check(db, claim_id, paid, outcome, reasons, actor, recorded):
    return insert(db, "recourse_checks", {"claim_id": claim_id, "paid": str(paid), "outcome": outcome, "reasons": json.dumps(reasons, ensure_ascii=False), "ruleset": recourse.RULES.version}, actor, recorded)


def checks(db, claim_id):
    return [dict(row, reasons=json.loads(row["reasons"])) for row in db.execute(
        "SELECT id, paid, outcome, reasons, ruleset, recorded_by, recorded_at FROM recourse_checks WHERE claim_id = ? ORDER BY id", (claim_id,))]


def missing(db):
    """Schäden, zu denen der Dritte fehlt, obwohl nach den Antworten ein anderer den Schaden verursacht hat."""
    return [dict(row) for row in db.execute("""SELECT k.claim_id, c.number, k.recorded_at FROM recourse_checks k JOIN claims c ON c.id = k.claim_id
        WHERE k.id = (SELECT MAX(id) FROM recourse_checks WHERE claim_id = k.claim_id) AND k.outcome = 'missing'
          AND NOT EXISTS (SELECT 1 FROM claim_third_parties WHERE claim_id = k.claim_id) ORDER BY k.id""")]


# Fälle

def create(db, claim_id, root_id, recorded):
    year = business_day(recorded)[:4]
    count = db.execute("SELECT COUNT(*) FROM recourse_cases WHERE number LIKE ?", (f"RUE-{year}-%",)).fetchone()[0]
    return insert(db, "recourse_cases", {"number": f"RUE-{year}-{count + 1:06d}", "claim_id": claim_id, "party_id": root_id, "ruleset": recourse.RULES.version}, recourse.ACTOR, recorded)


def _rows(db, table, case_id):
    return [dict(row) for row in db.execute(f"SELECT * FROM {table} WHERE case_id = ? ORDER BY id", (case_id,))]


def _state(decisions, answers, remaining):
    if not decisions:
        return "open"
    last = decisions[-1]
    if last["kind"] == "drop":
        return "dropped"
    if remaining <= 0:
        return "settled"
    return "disputed" if answers and answers[-1]["outcome"] == "disputed" and answers[-1]["recorded_at"] > last["recorded_at"] else "demanded"


def receive(db, case_id, kind, amount, currency, reason, actor, recorded):
    return insert(db, "recourse_receipts", {"case_id": case_id, "kind": kind, "amount": amount, "currency": currency, "reason": reason}, actor, recorded)


_TECHNICAL = ("technical_valid_from", "technical_valid_to", "business_valid_from", "business_valid_to")


def _described(db, row):
    clean = lambda entries: [{key: value for key, value in entry.items() if key not in _TECHNICAL} for entry in entries]
    decisions, answers, receipts = (clean(_rows(db, table, row["id"])) for table in ("recourse_decisions", "recourse_answers", "recourse_receipts"))
    demand = next((entry for entry in reversed(decisions) if entry["kind"] == "demand"), None)
    received = sum((Decimal(entry["amount"]) for entry in receipts), ZERO)
    remaining = max(Decimal(demand["amount"]) - received, ZERO) if demand else ZERO
    state = _state(decisions, answers, remaining)
    paid = db.execute("SELECT paid FROM recourse_checks WHERE claim_id = ? ORDER BY id DESC LIMIT 1", (row["claim_id"],)).fetchone()
    return {**dict(row), "party": party(db, row["party_id"]), "decisions": decisions, "answers": [dict(entry, outcome_label=recourse.ANSWERS[entry["outcome"]]) for entry in answers],
            "receipts": [dict(entry, kind_label=recourse.RECEIPTS[entry["kind"]]) for entry in receipts], "demand": demand, "remaining": str(remaining), "state": state, "state_label": recourse.STATES[state],
            # Nach der Forderung wurde mehr oder weniger gezahlt. Auch ein erledigter Fall kann dadurch wieder offen sein.
            "changed": bool(demand and paid) and state != "dropped" and Decimal(paid[0]) != Decimal(demand["paid"])}


_CASES = """SELECT r.id, r.number, r.claim_id, r.party_id, r.recorded_at, c.number AS claim_number, c.customer_id, a.policy_id, a.effective_at AS occurred_on
    FROM recourse_cases r JOIN claims c ON c.id = r.claim_id JOIN claim_assignments a ON a.id = (SELECT MAX(id) FROM claim_assignments WHERE claim_id = c.id)"""


def find(db, case_id):
    row = db.execute(f"{_CASES} WHERE r.id = ?", (case_id,)).fetchone() if type(case_id) is int else None
    if row is None:
        raise UnknownCase("Rückgriff nicht gefunden.")
    return _described(db, row)


def of_claim(db, claim_id):
    return [_described(db, row) for row in db.execute(f"{_CASES} WHERE r.claim_id = ? ORDER BY r.id", (claim_id,)).fetchall()]


_LIVE = f"""COALESCE((SELECT kind FROM recourse_decisions WHERE case_id = r.id ORDER BY id DESC LIMIT 1), '') <> 'drop'"""


def live(db):
    """Alle Fälle, die niemand verworfen hat, auch erledigte mit geänderter Zahlung."""
    return [item for item in (_described(db, row) for row in db.execute(f"{_CASES} WHERE {_LIVE} ORDER BY r.id").fetchall()) if item["state"] in recourse.LIVE or item["changed"]]


def recent(db, limit):
    rows = db.execute(f"{_CASES} ORDER BY r.id DESC LIMIT ?", (limit,)).fetchall()
    return [_described(db, row) for row in rows], db.execute("SELECT COUNT(*) FROM recourse_cases").fetchone()[0]


def _claims_of(policy):
    return f"(SELECT claim_id FROM claim_assignments WHERE policy_id = {policy})"


def is_open(db, policy_id):
    """Läuft zu Schäden dieses Vertrags noch ein Rückgriff?"""
    return any(_described(db, row)["state"] in recourse.LIVE for row in db.execute(f"{_CASES} WHERE r.claim_id IN {_claims_of('?')}", (policy_id,)).fetchall())


def last_record(db, policy_id):
    """Tag des letzten Eintrags zu Beteiligten und Rückgriff dieses Vertrags, für die Aufbewahrung."""
    inside = f"SELECT id FROM recourse_cases WHERE claim_id IN {_claims_of('?1')}"
    parts = [f"SELECT MAX(recorded_at) AS stamp FROM {table} WHERE claim_id IN {_claims_of('?1')}" for table in ("claim_third_parties", "recourse_checks", "recourse_cases")]
    parts += [f"SELECT MAX(recorded_at) FROM {table} WHERE case_id IN ({inside})" for table in ("recourse_decisions", "recourse_answers", "recourse_receipts")]
    last = db.execute(f"SELECT MAX(stamp) FROM ({' UNION ALL '.join(parts)})", (policy_id,)).fetchone()[0]
    return business_day(last) if last else ""
