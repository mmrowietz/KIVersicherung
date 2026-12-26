"""Mahnverfahren für überfällige Forderungen eines Vertrags.

Jeder Kunde wird nur für seine eigenen Forderungen gemahnt. Ein Verfahren umfasst die bei Beginn überfälligen Forderungen. Später überfällige erhalten ein eigenes
Verfahren, damit jede Forderung alle Stufen durchläuft. Es endet, sobald seine Forderungen ausgeglichen sind.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from . import payments
from ..customers import deaths, identity
from ..disputes import journal as disputes
from ..documents import deliveries
from ..documents import service as documents
from ..policies import holders
from ..policies.periods import next_working_day
from ..products.business_events import DELIVERY_DAYS


@dataclass(frozen=True)
class DunningRules:
    version: str
    deadlines: tuple[int, ...]  # Zahlungsfrist in Tagen je Stufe, die letzte einschließlich der Zeit bis zum Zugang


STATUTORY_DAYS = 14  # Mindestfrist ab Zugang der letzten Mahnung (§ 38 Abs. 1 VVG)
RULES = DunningRules("dunning-demo-v2", (14, STATUTORY_DAYS + DELIVERY_DAYS))
# Die zweite Mahnung nach v1 nennt keine Rechtsfolgen. Begonnene Verfahren erhalten deshalb eine dritte.
_VERSIONS = {rules.version: rules for rules in (RULES, DunningRules("dunning-demo-v1", (14, *RULES.deadlines)))}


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
        case["sources"] = {row[0] for row in db.execute(
            "SELECT COALESCE(invoice_id, payment_id) FROM dunning_case_items WHERE case_id = ?", (case["id"],))}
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


def active_hold(db, policy_id, today):
    return db.execute("""
        SELECT h.* FROM dunning_holds h WHERE h.policy_id = ? AND (h.last_day IS NULL OR h.last_day >= ?)
          AND NOT EXISTS (SELECT 1 FROM dunning_hold_releases r WHERE r.hold_id = h.id)
        ORDER BY h.id DESC LIMIT 1
    """, (policy_id, today)).fetchone()


def _paused(db, policy_id, customer_id):
    """Eine Todesfallmeldung hält nur die Verfahren dieses Kunden an, die Mahnsperre alle des Vertrags."""
    return deaths.restricted_since(db, "dunning", customer_id, policy_id)


def _contested(db, policy_id):
    """Bestrittene Forderungen nach Rechnung oder Zahlung: ``None`` bei offenem Einspruch, sonst der Tag, an dem der letzte endete."""
    result = {}
    for (kind, key), ended in disputes.contested(db, policy_id, ("invoice", "dunning_notice")).items():
        sources = [key] if kind == "invoice" else [row[0] for row in db.execute("""
            SELECT COALESCE(i.invoice_id, i.payment_id) FROM dunning_case_items i JOIN dunning_notices n ON n.case_id = i.case_id WHERE n.id = ?
        """, (key,))]
        for source in sources:
            result[source] = None if ended is None or source in result and result[source] is None else max(ended, result.get(source) or "")
    return result


def _is_open(contested, source):
    return source in contested and contested[source] is None


def _pauses(case, contested):
    """Ein bestrittener Betrag hält das ganze Verfahren an, denn eine Mahnung nennt nur eine Summe."""
    return any(_is_open(contested, source) for source in case["sources"])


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
    final, day = stage == len(rules.deadlines), date.fromisoformat(today)
    deadline = day + timedelta(days=rules.deadlines[stage - 1])
    deadline = str(next_working_day(deadline) if final else deadline)
    amount = str(sum((Decimal(c["open"]) for c in charges), payments.ZERO))
    document_id = documents.create_dunning_document(
        db, policy_id, stage, final and str(day + timedelta(days=DELIVERY_DAYS)), charges, amount, currency, deadline, customer, recorded)
    db.execute("""
        INSERT INTO dunning_notices (case_id, stage, amount, currency, deadline, document_id, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (case_id, stage, amount, currency, deadline, document_id, recorded, today))
    return {"case_id": case_id, "stage": stage, "amount": amount, "deadline": deadline}


def advance(db, policy_id, today, recorded):
    """Beendet ausgeglichene Verfahren und erstellt fällige Mahnungen, je Verfahren höchstens eine Stufe."""
    close_settled(db, policy_id, today, recorded)
    if active_hold(db, policy_id, today):
        return []
    return [notice for customer_id in holders.parties(db, policy_id, today) if not _paused(db, policy_id, customer_id)
            for notice in _advance_party(db, policy_id, customer_id, today, recorded)]


def _advance_party(db, policy_id, customer_id, today, recorded):
    current = payments.account(db, policy_id, today, customer_id)
    customer = dict(identity.version_at(db, customer_id), id=customer_id)
    charges, contested = _open_charges(current), _contested(db, policy_id)
    result, covered = [], set()
    for case in _cases(db, policy_id, customer_id):
        if case["ended_at"]:
            continue
        covered.update(case["items"])
        if _pauses(case, contested):
            continue
        last, rules = case["notices"][-1], _VERSIONS[case["ruleset"]]
        if last["deadline"] < today and last["stage"] < len(rules.deadlines):
            result.append(_notice(db, policy_id, case["id"], last["stage"] + 1,
                                  [charges[item] for item in case["items"] if item in charges],
                                  current["currency"], customer, today, recorded, rules))
    overdue = [c for c in charges.values() if c["due"] < today and c["id"] not in covered
               and not _is_open(contested, c["columns"].get("invoice_id") or c["columns"].get("payment_id"))]
    if overdue:
        case_id = db.execute(
            "INSERT INTO dunning_cases (policy_id, customer_id, ruleset, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?)",
            (policy_id, customer_id, RULES.version, recorded, today)).lastrowid
        for charge in overdue:
            item = {"case_id": case_id, **charge["columns"], "amount": charge["open"],
                    "recorded_at": recorded, "effective_at": today}
            db.execute(f"INSERT INTO dunning_case_items ({', '.join(item)}) VALUES ({', '.join('?' for _ in item)})",
                       tuple(item.values()))
        result.append(_notice(db, policy_id, case_id, 1, overdue, current["currency"], customer, today, recorded, RULES))
    return result


def _completed(case, delivered, contested, today):
    """Die letzte Mahnung ist zugestellt, ihre Zahlungsfrist und die gesetzliche Mindestfrist ab Zugang sind abgelaufen.

    Nach dem Ende eines Einspruchs läuft die Mindestfrist erneut. Solange er offen ist, ist das Verfahren nicht abgeschlossen.
    """
    if _pauses(case, contested):
        return False
    last, day = case["notices"][-1], None
    if last["document_id"] in delivered:
        day = max([delivered[last["document_id"]]["delivered_on"]] + [contested[source] for source in case["sources"] if source in contested])
    return bool(day and last["stage"] == len(_VERSIONS[case["ruleset"]].deadlines) and last["deadline"] < today
                and str(next_working_day(date.fromisoformat(day) + timedelta(days=STATUTORY_DAYS))) < today)


def expired_final_notices(db, today, *, proposed=False):
    """Verträge mit laufendem Verfahren, dessen letzte Frist abgelaufen ist, mit ``proposed`` auch schon zur Kündigung vorgeschlagene."""
    stages = [value for rules in _VERSIONS.values() for value in (rules.version, len(rules.deadlines))]
    return [row[0] for row in db.execute(f"""
        SELECT DISTINCT c.policy_id FROM dunning_cases c JOIN dunning_notices n ON n.case_id = c.id
        WHERE NOT EXISTS (SELECT 1 FROM dunning_closures e WHERE e.case_id = c.id)
          {'' if proposed else 'AND NOT EXISTS (SELECT 1 FROM termination_proposals p WHERE p.case_id = c.id)'}
          AND ({' OR '.join('(c.ruleset = ? AND n.stage = ?)' for _ in _VERSIONS)}) AND n.deadline < ? ORDER BY 1
    """, (*stages, today))]


def open_premium(db, policy_id, today, case_ids):
    """Noch offene Beiträge aus diesen Verfahren des heutigen Versicherungsnehmers."""
    current = payments.account(db, policy_id, today)
    charges = _open_charges(current)
    items = {item for case in _cases(db, policy_id, current["customer_id"]) if case["id"] in case_ids for item in case["items"]}
    amount = sum((Decimal(charges[i]["open"]) for i in items if i in charges and "invoice_id" in charges[i]["columns"]), payments.ZERO)
    return {"customer_id": current["customer_id"], "amount": str(amount), "currency": current["currency"]}


def completed_cases(db, policy_id, today):
    """Verfahren des heutigen Versicherungsnehmers mit abgelaufener letzter Frist und offener Rechnung.

    Schulden eines früheren Kunden berechtigen nicht zur Kündigung des Vertrags. Eine Mahnsperre schließt alle aus,
    ein Einspruch die Verfahren mit bestrittenen Beträgen.
    """
    return [case_id for case_id, premiums in _completed_premiums(db, policy_id, None, today).items() if premiums]


def _completed_premiums(db, policy_id, customer_id, today):
    """Offene Beiträge je abgeschlossenem Verfahren eines Kunden, ohne Angabe des heutigen Versicherungsnehmers."""
    if active_hold(db, policy_id, today):
        return {}
    current = payments.account(db, policy_id, today, customer_id)
    if _paused(db, policy_id, current["customer_id"]):
        return {}
    charges, delivered, contested = _open_charges(current), deliveries.by_policy(db, policy_id), _contested(db, policy_id)
    return {case["id"]: [charges[item] for item in case["items"] if item in charges and "invoice_id" in charges[item]["columns"]]
            for case in _cases(db, policy_id, current["customer_id"]) if not case["ended_at"] and _completed(case, delivered, contested, today)}


def lapsed(db, policy_id, customer_id, day):
    """War der Kunde an diesem Tag nach Ablauf der letzten Mahnfrist im Verzug? Dann kann der Schutz entfallen sein (§ 38 Abs. 2 VVG).

    Sperren und Einsprüche schließen das nicht aus. Ob der Schutz wirklich entfiel, entscheidet eine Person.
    """
    delivered = deliveries.by_policy(db, policy_id)
    return any((not case["ended_at"] or case["ended_at"] >= day) and _completed(case, delivered, {}, day) for case in _cases(db, policy_id, customer_id))


def first_premium_open(db, policy_id, customer_id, day):
    """War die erste Rechnung an diesem Tag fällig und noch nicht ausgeglichen (§ 37 VVG)? Zahlungen zählen mit ihrem Tag."""
    first = db.execute("""SELECT id, amount, due_date FROM invoices WHERE policy_id = ? AND customer_id = ? AND CAST(amount AS REAL) > 0
        ORDER BY due_date, rowid LIMIT 1""", (policy_id, customer_id)).fetchone()
    if first is None or first["due_date"] >= day:
        return False
    paid = db.execute("""SELECT COALESCE(SUM(CAST(ROUND(CAST(amount AS REAL) * 100) AS INTEGER)), 0) FROM payments
        WHERE policy_id = ? AND customer_id = ? AND effective_at <= ?""", (policy_id, customer_id, day)).fetchone()[0]
    return paid < Decimal(first["amount"]) * 100


def collectable(db, policy_id, customer_id, today):
    """Offene Beiträge dieses Kunden, für die jede Mahnfrist abgelaufen ist, die älteste zuerst. Auch frühere Versicherungsnehmer schulden sie."""
    found = {charge["id"]: charge for premiums in _completed_premiums(db, policy_id, customer_id, today).values() for charge in premiums}
    return sorted(found.values(), key=lambda charge: (charge["due"], charge["label"]))


def open_amounts(db, policy_id, customer_id, today):
    """Offener Betrag je Rechnung oder Rate dieses Kunden."""
    return {key: charge["open"] for key, charge in _open_charges(payments.account(db, policy_id, today, customer_id)).items()}


def overview(db, policy_id, today, customer_id):
    """Verfahren und wirksame Sperre. ``completed`` heißt: letzte Frist abgelaufen und weiterhin offen."""
    contested = _contested(db, policy_id)
    cases, delivered = _cases(db, policy_id, customer_id), deliveries.by_policy(db, policy_id)
    for case in cases:
        case["status"] = "ended" if case["ended_at"] else "completed" if _completed(case, delivered, contested, today) else "running"
        case["disputed"] = _pauses(case, contested)
        del case["sources"]
    hold = active_hold(db, policy_id, today)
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
    if active_hold(db, policy_id, today):
        raise ValueError("Für diesen Vertrag besteht bereits eine Mahnsperre.")
    reason = payments.text_input(reason, "Eine Begründung", required=True)
    return {"id": db.execute("""
        INSERT INTO dunning_holds (policy_id, reason, last_day, recorded_by, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (policy_id, reason, last_day, actor, recorded, today)).lastrowid, "last_day": last_day}


def release_hold(db, policy_id, reason, actor, today, recorded):
    hold = active_hold(db, policy_id, today)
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
