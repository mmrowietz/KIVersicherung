"""Mahnverfahren für überfällige Forderungen eines Vertrags.

Jeder Kunde wird nur für seine eigenen Forderungen gemahnt. Ein Verfahren umfasst die bei Beginn überfälligen Forderungen. Später überfällige erhalten ein eigenes
Verfahren, damit jede Forderung alle Stufen durchläuft. Es endet, sobald seine Forderungen ausgeglichen sind.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from . import payments
from ..customers import deaths, identity
from ..documents import service as documents
from ..policies import holders


@dataclass(frozen=True)
class DunningRules:
    version: str
    deadlines: tuple[int, ...]  # Zahlungsfrist in Tagen je Stufe


RULES = DunningRules("dunning-demo-v1", (14, 14))


def policies_to_check(db, today):
    """Verträge mit offenem Saldo und überfälliger Forderung oder mit laufendem Verfahren."""
    return [row[0] for row in db.execute("""
        SELECT policy_id FROM (
            SELECT policy_id, customer_id, SUM(cents) AS balance, MAX(relevant) AS relevant FROM (
                SELECT policy_id, customer_id, due_date < ? AS relevant,
                       CAST(ROUND(CAST(amount AS REAL) * 100) AS INTEGER) AS cents FROM invoices
                UNION ALL
                SELECT policy_id, customer_id, kind = 'payout', -CAST(ROUND(CAST(amount AS REAL) * 100) AS INTEGER) FROM payments
            ) GROUP BY policy_id, customer_id
        ) WHERE balance > 0 AND relevant
        UNION
        SELECT c.policy_id FROM dunning_cases c
        WHERE NOT EXISTS (SELECT 1 FROM dunning_closures e WHERE e.case_id = c.id)
        ORDER BY 1
    """, (today,))]


def _cases(db, policy_id, customer_id):
    cases = [dict(row) for row in db.execute("""
        SELECT c.id, c.customer_id, c.ruleset, c.effective_at AS started_at, e.effective_at AS ended_at, e.reason AS ended_reason
        FROM dunning_cases c LEFT JOIN dunning_closures e ON e.case_id = c.id
        WHERE c.policy_id = ? ORDER BY c.id
    """, (policy_id,)) if holders.same(db, row["customer_id"], customer_id)]
    for case in cases:
        del case["customer_id"]
        case["items"] = [row[0] for row in db.execute(
            "SELECT COALESCE(installment_id, invoice_id, payment_id) FROM dunning_case_items WHERE case_id = ? ORDER BY id",
            (case["id"],))]
        case["notices"] = [dict(row) for row in db.execute("""
            SELECT stage, amount, currency, deadline, effective_at, document_id
            FROM dunning_notices WHERE case_id = ? ORDER BY stage
        """, (case["id"],))]
    return cases


def _open_charges(current):
    """Offene Forderungen: Rechnungen oder ihre Raten und zurückzufordernde Auszahlungen."""
    charges = []
    for i in current["invoices"]:
        label, parts = f"Rechnung {i['number']}", i["installments"]
        charges += [dict(id=r["id"], columns={"invoice_id": i["id"], "installment_id": r["id"]}, due=r["due_date"],
                         label=f"{label}, Rate {r['position']} von {len(parts)}", open=r["open"]) for r in parts
                    ] or [dict(id=i["id"], columns={"invoice_id": i["id"]}, label=label, due=i["due_date"], open=i["open"])]
    charges += [dict(id=p["id"], columns={"payment_id": p["id"]}, label="Rückforderung der Auszahlung",
                     due=p["effective_at"], open=p["open"]) for p in current["payments"]]
    return {c["id"]: c for c in charges if Decimal(c["open"]) > 0}


def _active_hold(db, policy_id, today):
    return db.execute("""
        SELECT h.* FROM dunning_holds h WHERE h.policy_id = ? AND (h.last_day IS NULL OR h.last_day >= ?)
          AND NOT EXISTS (SELECT 1 FROM dunning_hold_releases r WHERE r.hold_id = h.id)
        ORDER BY h.id DESC LIMIT 1
    """, (policy_id, today)).fetchone()


def _paused(db, policy_id, customer_id):
    """Eine Todesfallmeldung hält nur die Verfahren dieses Kunden an, die Mahnsperre alle des Vertrags."""
    return deaths.restricted_since(db, "dunning", customer_id, policy_id)


def close_settled(db, policy_id, today, recorded):
    """Beendet Verfahren ohne offene Forderung. Eine spätere Rücklastschrift beginnt ein neues Verfahren."""
    for customer_id in holders.parties(db, policy_id, today):
        running = [case for case in _cases(db, policy_id, customer_id) if not case["ended_at"]]
        if not running:
            continue
        charges = _open_charges(payments.account(db, policy_id, today, customer_id))
        for case in running:
            if not any(item in charges for item in case["items"]):
                db.execute("INSERT INTO dunning_closures (case_id, reason, recorded_at, effective_at) VALUES (?, ?, ?, ?)",
                           (case["id"], "settled", recorded, today))


def _notice(db, policy_id, case_id, stage, charges, currency, customer, today, recorded, rules):
    deadline = str(date.fromisoformat(today) + timedelta(days=rules.deadlines[stage - 1]))
    amount = str(sum((Decimal(c["open"]) for c in charges), payments.ZERO))
    document_id = documents.create_dunning_document(
        db, policy_id, stage, stage == len(rules.deadlines), charges, amount, currency, deadline, customer, recorded)
    db.execute("""
        INSERT INTO dunning_notices (case_id, stage, amount, currency, deadline, document_id, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (case_id, stage, amount, currency, deadline, document_id, recorded, today))
    return {"case_id": case_id, "stage": stage, "amount": amount, "deadline": deadline}


def advance(db, policy_id, today, recorded, rules=RULES):
    """Beendet ausgeglichene Verfahren und erstellt fällige Mahnungen, je Verfahren höchstens eine Stufe."""
    close_settled(db, policy_id, today, recorded)
    if _active_hold(db, policy_id, today):
        return []
    return [notice for customer_id in holders.parties(db, policy_id, today) if not _paused(db, policy_id, customer_id)
            for notice in _advance_party(db, policy_id, customer_id, today, recorded, rules)]


def _advance_party(db, policy_id, customer_id, today, recorded, rules):
    current = payments.account(db, policy_id, today, customer_id)
    customer = dict(identity.version_at(db, customer_id), id=customer_id)
    charges = _open_charges(current)
    result, covered = [], set()
    for case in _cases(db, policy_id, customer_id):
        if case["ended_at"]:
            continue
        covered.update(case["items"])
        last = case["notices"][-1]
        if last["deadline"] < today and last["stage"] < len(rules.deadlines):
            result.append(_notice(db, policy_id, case["id"], last["stage"] + 1,
                                  [charges[item] for item in case["items"] if item in charges],
                                  current["currency"], customer, today, recorded, rules))
    overdue = [c for c in charges.values() if c["due"] < today and c["id"] not in covered]
    if overdue:
        case_id = db.execute(
            "INSERT INTO dunning_cases (policy_id, customer_id, ruleset, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?)",
            (policy_id, customer_id, rules.version, recorded, today)).lastrowid
        for charge in overdue:
            item = {"case_id": case_id, **charge["columns"], "amount": charge["open"],
                    "recorded_at": recorded, "effective_at": today}
            db.execute(f"INSERT INTO dunning_case_items ({', '.join(item)}) VALUES ({', '.join('?' for _ in item)})",
                       tuple(item.values()))
        result.append(_notice(db, policy_id, case_id, 1, overdue, current["currency"], customer, today, recorded, rules))
    return result


def completed_cases(db, policy_id, today, rules=RULES):
    """Verfahren des heutigen Versicherungsnehmers mit abgelaufener letzter Frist und offener Rechnung.

    Schulden eines früheren Kunden berechtigen nicht zur Kündigung des Vertrags. Eine Mahnsperre schließt alle aus.
    """
    if _active_hold(db, policy_id, today):
        return []
    current = payments.account(db, policy_id, today)
    if _paused(db, policy_id, current["customer_id"]):
        return []
    charges = _open_charges(current)
    result = []
    for case in _cases(db, policy_id, current["customer_id"]):
        last = case["notices"][-1]
        if (not case["ended_at"] and last["stage"] == len(rules.deadlines) and last["deadline"] < today
                and any(item in charges and "invoice_id" in charges[item]["columns"] for item in case["items"])):
            result.append(case["id"])
    return result


def overview(db, policy_id, today, customer_id, rules=RULES):
    """Verfahren und wirksame Sperre. ``completed`` heißt: letzte Frist abgelaufen und weiterhin offen."""
    cases = _cases(db, policy_id, customer_id)
    for case in cases:
        last = case["notices"][-1]
        case["status"] = ("ended" if case["ended_at"] else
                          "completed" if last["stage"] == len(rules.deadlines) and last["deadline"] < today else "running")
    hold = _active_hold(db, policy_id, today)
    paused = _paused(db, policy_id, customer_id)
    if hold:
        shown = dict({key: hold[key] for key in ("id", "reason", "last_day", "recorded_by", "effective_at")}, kind="manual")
    else:
        shown = {"kind": "death", "reason": "Todesfallmeldung", "last_day": None, "effective_at": paused} if paused else None
    return {"cases": cases, "hold": shown}


def place_hold(db, policy_id, reason, last_day, actor, today, recorded):
    if not db.execute("SELECT 1 FROM issued_policies WHERE id = ?", (policy_id,)).fetchone():
        raise ValueError("Police nicht gefunden.")
    if last_day is not None and last_day < today:
        raise ValueError("Das Ende der Mahnsperre darf nicht in der Vergangenheit liegen.")
    if _active_hold(db, policy_id, today):
        raise ValueError("Für diesen Vertrag besteht bereits eine Mahnsperre.")
    reason = payments.text_input(reason, "Eine Begründung", required=True)
    return {"id": db.execute("""
        INSERT INTO dunning_holds (policy_id, reason, last_day, recorded_by, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (policy_id, reason, last_day, actor, recorded, today)).lastrowid, "last_day": last_day}


def release_hold(db, policy_id, reason, actor, today, recorded):
    hold = _active_hold(db, policy_id, today)
    if not hold:
        raise ValueError("Für diesen Vertrag besteht keine Mahnsperre.")
    db.execute("""
        INSERT INTO dunning_hold_releases (hold_id, reason, recorded_by, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?)
    """, (hold["id"], payments.text_input(reason, "Eine Begründung", required=True), actor, recorded, today))
    return {"id": hold["id"], "released": True}


def customer_view(current):
    """Kunden sehen Stufe und Frist, aber keine internen Angaben zur Sperre."""
    return {"cases": current["cases"]}
