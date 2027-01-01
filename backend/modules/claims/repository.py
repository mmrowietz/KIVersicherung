"""Protokoll der Schäden: Angaben des Kunden, Teilschäden, Zuordnungen, Prüfungen und Entscheidungen des Versicherers und interne Notizen."""
import json
from decimal import Decimal
from uuid import uuid4

from . import payments
from ..disputes import proceedings
from ...database.clock import business_day

STATUS = {"reported": "Gemeldet", "in_review": "In Prüfung", "decided": "Entschieden", "closed": "Abgeschlossen"}

# Die zuletzt erfasste Zuordnung gilt.
_CURRENT = """
    FROM claims c JOIN claim_assignments a ON a.id = (SELECT MAX(id) FROM claim_assignments WHERE claim_id = c.id)
"""


class UnknownClaim(ValueError):
    pass


def _insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
                      tuple(values.values())).lastrowid


def _next_number(db, year):
    count = db.execute("SELECT COUNT(*) FROM claims WHERE number LIKE ?", (f"SCH-{year}-%",)).fetchone()[0]
    return f"SCH-{year}-{count + 1:06d}"


def _entry(actor, recorded, effective):
    return {"recorded_by": actor, "recorded_at": recorded, "effective_at": effective}


def create(db, customer_id, report, channel, actor, recorded):
    """Legt den Schaden mit den unveränderten Angaben der Meldung an, noch ohne Teilschäden."""
    claim_id = str(uuid4())
    entry = _entry(actor, recorded, report.occurred_on)
    _insert(db, "claims", {"id": claim_id, "number": _next_number(db, business_day(recorded)[:4]), "customer_id": customer_id,
                           "channel": channel, **entry})
    _insert(db, "claim_statements", {"claim_id": claim_id, "kind": "report", "channel": channel, "occurred_on": report.occurred_on,
                                     "description": report.description, "location": report.location, **entry})
    return claim_id


def add_item(db, claim_id, item, channel, actor, recorded):
    position = db.execute("SELECT COUNT(*) FROM claim_items WHERE claim_id = ?", (claim_id,)).fetchone()[0] + 1
    return _insert(db, "claim_items", {
        "claim_id": claim_id, "position": position, "channel": channel, "damage_kind": item.damage_kind,
        "description": item.description, "claimant": item.claimant, "estimated_amount": item.estimated_amount,
        **_entry(actor, recorded, business_day(recorded))})


def supplement(db, claim_id, description, channel, actor, recorded):
    return _insert(db, "claim_statements", {"claim_id": claim_id, "kind": "supplement", "channel": channel,
                                            "description": description, **_entry(actor, recorded, business_day(recorded))})


def note(db, claim_id, content, actor, recorded):
    return _insert(db, "claim_notes", {"claim_id": claim_id, "content": content, **_entry(actor, recorded, business_day(recorded))})


def assign(db, claim_id, policy_id, day, reason, actor, recorded):
    return _insert(db, "claim_assignments", {"claim_id": claim_id, "policy_id": policy_id, "reason": reason,
                                             **_entry(actor, recorded, day)})


def assess(db, item_id, assignment_id, day, damage_kind, assessment, actor, recorded, finding, source=None):
    """Deckungsprüfung mit allen Leistungen und dem Befund dazu. ``source`` ist der abgeschlossene Dialog, auf dem er beruht."""
    entry, finding_id = _entry(actor, recorded, day), str(uuid4())
    assessment_id = _assessment(db, item_id, assignment_id, damage_kind, dict(assessment, finding_id=finding_id), entry)
    for item in finding["coverages"]:
        _insert(db, "claim_item_coverages", {"assessment_id": assessment_id, **item, "recorded_at": recorded, "effective_at": day})
    by_dialogue = source if finding["basis"] == "dialogue" else None
    _insert(db, "claim_item_findings", {
        "id": finding_id, "assessment_id": assessment_id, "reasons": json.dumps(finding["reasons"], ensure_ascii=False),
        **{key: finding[key] for key in ("outcome", "basis", "reason", "ruleset")},
        "dialogue_entry_id": by_dialogue and by_dialogue["entry_id"], "features": by_dialogue and by_dialogue["features"], **entry})
    return assessment_id


def _assessment(db, item_id, assignment_id, damage_kind, assessment, entry):
    return _insert(db, "claim_item_assessments", {"item_id": item_id, "assignment_id": assignment_id, "damage_kind": damage_kind,
                                                  **assessment, **entry})


def dialogues(db, item_ids):
    """Transkripte je Teilschaden, älteste Einträge zuerst."""
    result = {item_id: [] for item_id in item_ids}
    for row in db.execute("""
        SELECT d.item_id, e.id, e.kind, e.channel, e.question, e.question_text, e.answer, e.answer_text, e.content, e.tree, e.features,
               e.product_version, e.recorded_by, e.recorded_at
        FROM claim_dialogue_entries e JOIN claim_dialogues d ON d.id = e.dialogue_id
        WHERE d.item_id IN (SELECT value FROM json_each(?)) ORDER BY e.id
    """, (json.dumps(list(item_ids)),)):
        entry = dict(row)
        result[entry.pop("item_id")].append(entry)
    return result


def record_answer(db, item_id, values, channel, actor, recorded):
    entry = _entry(actor, recorded, business_day(recorded))
    known = db.execute("SELECT id FROM claim_dialogues WHERE item_id = ?", (item_id,)).fetchone()
    dialogue_id = known["id"] if known else str(uuid4())
    if not known:
        _insert(db, "claim_dialogues", {"id": dialogue_id, "item_id": item_id, **entry})
    return _insert(db, "claim_dialogue_entries", {"dialogue_id": dialogue_id, "channel": channel, **values, **entry})


def reported(db, item_id):
    """Angaben zum Teilschaden aus der Meldung."""
    return db.execute("SELECT damage_kind, estimated_amount FROM claim_items WHERE id = ?", (item_id,)).fetchone()


def start_review(db, claim_id, actor, recorded):
    return _insert(db, "claim_reviews", {"claim_id": claim_id, **_entry(actor, recorded, business_day(recorded))})


def decide(db, decision, currency, actor, recorded, *, advance=False):
    return _insert(db, "claim_decisions", {"assessment_id": decision.assessment_id, "outcome": decision.outcome,
                                           "amount": decision.amount, "currency": currency, "reason": decision.reason, "advance": int(advance),
                                           **_entry(actor, recorded, business_day(recorded))})


def reserve(db, item, values, actor, recorded):
    return _insert(db, "claim_reserves", {"item_id": item["id"], "assessment_id": item["assessment_id"], **values,
                                          **_entry(actor, recorded, business_day(recorded))})


def duplicate(db, members, policy_id, report):
    """Schadennummer einer gleichen Meldung oder ``None``."""
    marks = ", ".join("?" for _ in members)
    row = db.execute(f"""
        SELECT c.number FROM claims c JOIN claim_statements s ON s.claim_id = c.id AND s.kind = 'report'
        WHERE c.customer_id IN ({marks}) AND s.occurred_on = ? AND s.description = ?
          AND ? IN (SELECT policy_id FROM claim_assignments WHERE claim_id = c.id)
    """, (*members, report.occurred_on, report.description, policy_id)).fetchone()
    return row["number"] if row else None


_ITEM_COLUMNS = ("id", "position", "channel", "reported_kind", "description", "claimant", "estimated_amount", "recorded_at",
                 "damage_kind", "outcome", "decision_reason", "product_id", "product_version", "coverage_id", "coverage_limit",
                 "currency", "ruleset", "assessment_id", "decision_id", "decided_by")


def _items(db, claim_ids):
    """Teilschäden je Schaden mit geltender Deckungsprüfung und Entscheidung. ``reported_kind`` ist die gemeldete Schadenart,
    ``defended``: Zum Teilschaden läuft eine Klage gegen den Kunden.

    Eine Entscheidung und ein Abschlag gelten nur, solange ihre Deckungsprüfung die neueste ist.
    """
    result = {claim_id: [] for claim_id in claim_ids}
    paid, repaid, waived = payments.by_item(db, claim_ids)
    defended = proceedings.defended(db, claim_ids)
    for row in db.execute("""
        SELECT i.claim_id, i.id, i.position, i.channel, i.damage_kind AS reported_kind, i.description, i.claimant,
               i.estimated_amount, i.recorded_at, s.damage_kind, s.outcome, s.decision_reason, s.product_id, s.product_version,
               s.coverage_id, s.coverage_limit, s.currency, s.ruleset, s.id AS assessment_id,
               d.id AS decision_id, d.recorded_by AS decided_by,
               d.outcome AS decided_outcome, d.amount AS decided_amount, d.currency AS decided_currency,
               d.reason AS decided_reason, d.recorded_at AS decided_at, d.advance,
               r.amount AS reserve_amount, r.currency AS reserve_currency, r.basis AS reserve_basis,
               r.method AS reserve_method, r.ruleset AS reserve_ruleset,
               f.outcome AS finding_outcome, f.basis AS finding_basis, f.reasons AS finding_reasons, f.reason AS finding_reason,
               f.ruleset AS finding_ruleset, f.recorded_by AS finding_by,
               (SELECT json_group_array(json_object('coverage_id', v.coverage_id, 'title', v.title, 'coverage_limit', v.coverage_limit, 'leading', v.leading))
                FROM (SELECT * FROM claim_item_coverages WHERE assessment_id = s.id ORDER BY leading DESC, id) v) AS coverages
        FROM claim_items i JOIN claim_item_assessments s
            ON s.id = (SELECT MAX(id) FROM claim_item_assessments WHERE item_id = i.id)
        JOIN claim_item_findings f ON f.id = s.finding_id
        LEFT JOIN claim_decisions d ON d.id = (SELECT MAX(id) FROM claim_decisions WHERE assessment_id = s.id)
        LEFT JOIN claim_reserves r ON r.id = (SELECT MAX(id) FROM claim_reserves WHERE item_id = i.id)
        WHERE i.claim_id IN (SELECT value FROM json_each(?)) ORDER BY i.claim_id, i.position
    """, (json.dumps(claim_ids),)):
        item = {key: row[key] for key in row.keys() if key in _ITEM_COLUMNS}
        granted = {"outcome": row["decided_outcome"], "amount": row["decided_amount"], "currency": row["decided_currency"],
                   "reason": row["decided_reason"], "recorded_at": row["decided_at"]} if row["decided_outcome"] else None
        # Ein Abschlag entscheidet nicht über den Teilschaden, lässt sich aber auszahlen.
        item["decision"], item["advance"] = (None, granted) if row["advance"] else (granted, None)
        item["reserve"] = {key: row["reserve_" + key] for key in ("amount", "currency", "basis", "method", "ruleset")
                           } if row["reserve_amount"] is not None else None
        item["finding"] = {"outcome": row["finding_outcome"], "basis": row["finding_basis"], "reasons": json.loads(row["finding_reasons"]),
                           "reason": row["finding_reason"], "ruleset": row["finding_ruleset"], "recorded_by": row["finding_by"],
                           "coverages": json.loads(row["coverages"])}
        item["payments"] = paid.get(item["id"], [])
        item["defended"] = item["id"] in defended.get(row["claim_id"], ())
        item.update(payments.summary(granted, item["payments"], repaid.get(item["id"], payments.ZERO), waived.get(item["id"], payments.ZERO)))
        result[row["claim_id"]].append(item)
    return result


def _status(reviewer, items):
    if reviewer is None:
        return "reported"
    if any(item["decision"] is None for item in items):
        return "in_review"
    return "closed" if all(payments.settled(item) and not item["defended"] for item in items) else "decided"


def outcome(items):
    """Ergebnis über alle Teilschäden."""
    found = {item["outcome"] for item in items}
    return found.pop() if len(found) == 1 else "partly_insured"


def _rows(db, condition, params, limit=-1):
    rows = db.execute(f"""
        SELECT c.id, c.number, c.customer_id, c.channel, c.recorded_at, a.id AS assignment_id, a.policy_id,
               a.effective_at AS occurred_on,
               (SELECT recorded_by FROM claim_reviews WHERE claim_id = c.id ORDER BY id DESC LIMIT 1) AS reviewer,
               (SELECT MAX(recorded_at) FROM claim_reviews WHERE claim_id = c.id) AS reviewed_at,
               (SELECT MAX(d.recorded_at) FROM claim_decisions d JOIN claim_item_assessments s ON s.id = d.assessment_id
                JOIN claim_items i ON i.id = s.item_id WHERE i.claim_id = c.id) AS decided_at,
               (SELECT MAX(recorded_at) FROM (SELECT recorded_at FROM claim_statements WHERE claim_id = c.id AND kind = 'supplement'
                UNION ALL SELECT recorded_at FROM attachments WHERE claim_id = c.id AND sender = 'customer'
                UNION ALL SELECT e.recorded_at FROM claim_dialogue_entries e JOIN claim_dialogues g ON g.id = e.dialogue_id JOIN claim_items i ON i.id = g.item_id
                WHERE i.claim_id = c.id AND e.kind = 'completion' AND e.channel = 'customer')) AS supplemented_at,
               (SELECT json_object('id', q.id, 'recorded_at', q.recorded_at) FROM claim_advance_requests q WHERE q.claim_id = c.id
                AND NOT EXISTS (SELECT 1 FROM claim_advance_answers WHERE request_id = q.id)) AS advance_request
        {_CURRENT} WHERE {condition} ORDER BY c.recorded_at DESC, c.number DESC LIMIT ?
    """, (*params, limit)).fetchall()
    items = _items(db, [row["id"] for row in rows])
    return [_claim(dict(row), items[row["id"]]) for row in rows]


def _claim(row, items):
    """``new_information``: Seit der letzten Prüfung oder Entscheidung kam eine Ergänzung, Datei oder ein Schadendialog des Kunden hinzu."""
    checked = max(row["reviewed_at"] or "", row.pop("decided_at") or "")
    supplemented = row.pop("supplemented_at") or ""
    row["advance_request"] = json.loads(row["advance_request"]) if row["advance_request"] else None
    return dict(row, status=_status(row["reviewer"], items), items=items, outcome=outcome(items), in_defence=any(item["defended"] for item in items),
                new_information=bool(checked) and supplemented > checked)


def get(db, claim_id):
    rows = _rows(db, "c.id = ?", (claim_id,)) if isinstance(claim_id, str) else []
    if not rows:
        raise UnknownClaim("Schaden nicht gefunden.")
    return rows[0]


def listed(db, claim_ids):
    return _rows(db, "c.id IN (SELECT value FROM json_each(?))", (json.dumps(sorted(claim_ids)),))


def of_policy(db, policy_id, since):
    """Schäden, die heute diesem Vertrag zugeordnet sind, ab diesem Schadentag."""
    return _rows(db, "a.policy_id = ? AND a.effective_at >= ?", (policy_id, since))


def of_customer(db, members):
    return _rows(db, f"c.customer_id IN ({', '.join('?' for _ in members)})", tuple(members))


def reclaimed(db):
    """Schäden mit offener Rückforderung. Sie entsteht nur durch eine Entscheidung nach einer Zahlung."""
    found = _rows(db, """c.id IN (SELECT i.claim_id FROM claim_items i JOIN claim_payments p ON p.item_id = i.id
        JOIN claim_payment_decisions r ON r.payment_id = p.id AND r.outcome = 'approved'
        WHERE EXISTS (SELECT 1 FROM claim_decisions d JOIN claim_item_assessments s ON s.id = d.assessment_id WHERE s.item_id = i.id AND d.id > p.decision_id))""", ())
    return [claim for claim in found if any(Decimal(item["reclaim"]) for item in claim["items"])]


def recent(db, search, limit):
    """Neueste Schäden und die Gesamtzahl aller Treffer."""
    condition, params = "1", ()
    if search:
        prefix = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        condition, params = "(c.number LIKE ? ESCAPE '\\' OR a.policy_id LIKE ? ESCAPE '\\')", (prefix, prefix)
    return _rows(db, condition, params, limit), db.execute(f"SELECT COUNT(*) {_CURRENT} WHERE {condition}", params).fetchone()[0]


def statements(db, claim_id):
    return [dict(row) for row in db.execute("""
        SELECT id, kind, channel, occurred_on, description, location, recorded_at
        FROM claim_statements WHERE claim_id = ? ORDER BY id
    """, (claim_id,))]


def assignments(db, claim_id):
    """Alle Zuordnungen mit den Deckungsprüfungen, die darauf beruhen."""
    result = [dict(row, items=[]) for row in db.execute("""
        SELECT id, policy_id, effective_at AS occurred_on, reason, recorded_by, recorded_at
        FROM claim_assignments WHERE claim_id = ? ORDER BY id
    """, (claim_id,))]
    by_id = {item["id"]: item for item in result}
    for row in db.execute("""
        SELECT s.assignment_id, i.position, s.damage_kind, s.outcome, s.decision_reason, s.product_version, s.coverage_limit,
               s.currency, s.ruleset, s.recorded_by, s.recorded_at
        FROM claim_item_assessments s JOIN claim_items i ON i.id = s.item_id WHERE i.claim_id = ? ORDER BY s.id
    """, (claim_id,)):
        by_id[row["assignment_id"]]["items"].append(dict(row))
    return result


def reviews(db, claim_id):
    return [dict(row) for row in db.execute(
        "SELECT id, recorded_by, recorded_at FROM claim_reviews WHERE claim_id = ? ORDER BY id", (claim_id,))]


def decisions(db, claim_id):
    """Alle Entscheidungen, auch ersetzte und aufgehobene."""
    return [dict(row, advance=bool(row["advance"])) for row in db.execute("""
        SELECT d.id, i.position, d.assessment_id, d.outcome, d.amount, d.currency, d.reason, d.advance, d.recorded_by, d.recorded_at
        FROM claim_decisions d JOIN claim_item_assessments s ON s.id = d.assessment_id JOIN claim_items i ON i.id = s.item_id
        WHERE i.claim_id = ? ORDER BY d.id
    """, (claim_id,))]


def reserves(db, claim_id):
    """Verlauf der Reserven aller Teilschäden."""
    return [dict(row) for row in db.execute("""
        SELECT r.id, i.position, r.amount, r.currency, r.basis, r.method, r.ruleset, r.recorded_by, r.recorded_at
        FROM claim_reserves r JOIN claim_items i ON i.id = r.item_id WHERE i.claim_id = ? ORDER BY r.id
    """, (claim_id,))]


def reserve_totals(db):
    """Summe der geltenden Reserven aller Schäden je Währung, in Cent addiert."""
    return [{"currency": row["currency"], "amount": str((Decimal(row["cents"]) / 100).quantize(Decimal("0.01")))} for row in db.execute("""
        SELECT currency, SUM(CAST(ROUND(CAST(amount AS REAL) * 100) AS INTEGER)) AS cents FROM claim_reserves r
        WHERE id = (SELECT MAX(id) FROM claim_reserves WHERE item_id = r.item_id) GROUP BY currency ORDER BY currency
    """)]


def notes(db, claim_id):
    return [dict(row) for row in db.execute(
        "SELECT id, content, recorded_by, recorded_at FROM claim_notes WHERE claim_id = ? ORDER BY id", (claim_id,))]


def _ids_on_policy(db, policy_id, members):
    return [claim_id for (claim_id,) in db.execute(f"SELECT c.id {_CURRENT} WHERE a.policy_id = ? AND c.customer_id IN (SELECT value FROM json_each(?))",
                                                   (policy_id, json.dumps(list(members))))]


def defence_since(db, policy_id, members, today):
    """Tag, ab dem die Kündigungsfrist nach einem Rechtsstreit zählt (§ 111 VVG): heute, solange er läuft, sonst sein Ende. ``None`` ohne Rechtsstreit."""
    claim_ids = _ids_on_policy(db, policy_id, members)
    if proceedings.defended(db, claim_ids):
        return today
    ended = proceedings.last_defence_end(db, claim_ids)
    return business_day(ended) if ended else None


def _on_policy(db, policy_id, members):
    return _rows(db, f"a.policy_id = ? AND c.customer_id IN ({', '.join('?' for _ in members)})", (policy_id, *members))


def on_policy(db, policy_id):
    return _rows(db, "a.policy_id = ?", (policy_id,))


def is_open(db, policy_id, members):
    """Offener Schaden dieser Kunden zum Vertrag? Ausstehende Zahlungen, Rückforderungen, laufende Klagen und ungeprüfte Ergänzungen halten ihn offen."""
    return any(claim["status"] != "closed" or claim["new_information"] for claim in _on_policy(db, policy_id, members))


def benefit_since(db, policy_id, members, day):
    """Wurde seit diesem Tag eine noch geltende Leistung an diese Kunden zum Vertrag entschieden?"""
    return any(item["decision"] and item["decision"]["amount"] and business_day(item["decision"]["recorded_at"]) >= day
               for claim in _on_policy(db, policy_id, members) for item in claim["items"])


def last_decision(db, policy_id, members):
    """Zeitpunkt der letzten Entscheidung über einen Schaden dieser Kunden zum Vertrag, auch wenn sie inzwischen ersetzt ist. Ein Abschlag zählt nicht."""
    return db.execute(f"""
        SELECT MAX(d.recorded_at) FROM claim_decisions d JOIN claim_item_assessments s ON s.id = d.assessment_id
        JOIN claim_assignments a ON a.id = s.assignment_id JOIN claims c ON c.id = a.claim_id
        WHERE a.policy_id = ? AND d.outcome <> 'closed' AND d.advance = 0 AND c.customer_id IN ({', '.join('?' for _ in members)})
    """, (policy_id, *members)).fetchone()[0]


def last_record(db, policy_id, members):
    """Tag des letzten Eintrags zu Schäden dieser Kunden am Vertrag."""
    parts = " UNION ALL ".join(f"SELECT MAX(recorded_at) AS recorded_at FROM {table} WHERE claim_id = c.id" for table in (
        "claim_statements", "claim_items", "claim_assignments", "claim_notes", "claim_reviews", "attachments", "claim_demands", "claim_rule_checks"))
    parts += """ UNION ALL SELECT MAX(d.recorded_at) FROM claim_decisions d JOIN claim_item_assessments s ON s.id = d.assessment_id
        JOIN claim_items i ON i.id = s.item_id WHERE i.claim_id = c.id
        UNION ALL SELECT MAX(s.recorded_at) FROM claim_item_assessments s JOIN claim_items i ON i.id = s.item_id WHERE i.claim_id = c.id
        UNION ALL SELECT MAX(e.recorded_at) FROM claim_dialogue_entries e JOIN claim_dialogues g ON g.id = e.dialogue_id
        JOIN claim_items i ON i.id = g.item_id WHERE i.claim_id = c.id
        UNION ALL SELECT MAX(p.recorded_at) FROM claim_payments p JOIN claim_items i ON i.id = p.item_id WHERE i.claim_id = c.id
        UNION ALL SELECT MAX(r.recorded_at) FROM claim_payment_decisions r JOIN claim_payments p ON p.id = r.payment_id
        JOIN claim_items i ON i.id = p.item_id WHERE i.claim_id = c.id
        UNION ALL SELECT MAX(recorded_at) FROM claim_advance_requests WHERE claim_id = c.id
        UNION ALL SELECT MAX(w.recorded_at) FROM claim_advance_answers w JOIN claim_advance_requests q ON q.id = w.request_id WHERE q.claim_id = c.id
        UNION ALL SELECT MAX(b.recorded_at) FROM claim_repayments b JOIN claim_items i ON i.id = b.item_id WHERE i.claim_id = c.id"""
    last = db.execute(f"""
        SELECT MAX((SELECT MAX(recorded_at) FROM ({parts}))) {_CURRENT}
        WHERE a.policy_id = ? AND c.customer_id IN ({', '.join('?' for _ in members)})
    """, (policy_id, *members)).fetchone()[0]
    last = max(last or "", proceedings.last_claim_record(db, _ids_on_policy(db, policy_id, members)))
    return business_day(last) if last else ""
