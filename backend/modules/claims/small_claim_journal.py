"""Protokoll der Regel für kleine Schäden: Ergebnisse, Auffälligkeiten mit Prüfung und der Vergleich mit Personen."""
import json
from datetime import date, timedelta
from decimal import Decimal

from . import small_claims
from ...database.clock import business_day

_ALWAYS = ("", "~")  # Zeitraum ohne Grenzen


def _insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def changed_since(db, claim_id, since):
    """Kamen nach diesem Zeitpunkt Angaben, Dateien, Antworten oder Teilschäden hinzu?"""
    return db.execute("""
        SELECT EXISTS (SELECT 1 FROM claim_statements WHERE claim_id = :claim AND recorded_at > :since)
            OR EXISTS (SELECT 1 FROM attachments WHERE claim_id = :claim AND recorded_at > :since)
            OR EXISTS (SELECT 1 FROM claim_items WHERE claim_id = :claim AND recorded_at > :since)
            OR EXISTS (SELECT 1 FROM claim_dialogue_entries e JOIN claim_dialogues d ON d.id = e.dialogue_id JOIN claim_items i ON i.id = d.item_id
                       WHERE i.claim_id = :claim AND e.recorded_at > :since)
    """, {"claim": claim_id, "since": since}).fetchone()[0] == 1


def in_contact(db, claim_id):
    return db.execute("SELECT EXISTS (SELECT 1 FROM conversations WHERE claim_id = :claim) OR EXISTS (SELECT 1 FROM disputes WHERE claim_id = :claim)",
                      {"claim": claim_id}).fetchone()[0] == 1


def granted_on(db, day):
    """Summe aller Zahlungen, die die Regel an diesem Tag freigegeben hat."""
    return sum((Decimal(row[0]) for row in db.execute("""
        SELECT p.amount FROM claim_payment_decisions r JOIN claim_payments p ON p.id = r.payment_id
        WHERE r.outcome = 'approved' AND r.recorded_by = ? AND r.effective_at = ?""", (small_claims.ACTOR, day))), Decimal(0))


# Auffälligkeiten

def find_hints(db, claim, demand, members):
    """Andere Schäden je Tatsache. Verglichen werden nur Datei, Rechnung und Schadentag."""
    files, keys = ([entry[name] for entry in demand["items"]] for name in ("attachment_id", "invoice_key"))
    queries = (
        ("same_file", """SELECT DISTINCT o.claim_id FROM attachments o WHERE o.claim_id <> :claim AND o.sender = 'customer'
            AND o.sha256 IN (SELECT sha256 FROM attachments WHERE id IN (SELECT value FROM json_each(:files)))"""),
        ("same_invoice", """SELECT DISTINCT d.claim_id FROM claim_demand_items i JOIN claim_demands d ON d.id = i.demand_id
            WHERE d.claim_id <> :claim AND i.invoice_key IN (SELECT value FROM json_each(:keys))"""),
        ("same_day", """SELECT DISTINCT c.id FROM claims c JOIN claim_assignments a ON a.id = (SELECT MAX(id) FROM claim_assignments WHERE claim_id = c.id)
            WHERE c.id <> :claim AND a.policy_id = :policy AND a.effective_at = :day AND c.customer_id IN (SELECT value FROM json_each(:members))"""))
    values = {"claim": claim["id"], "files": json.dumps(files), "keys": json.dumps(keys), "policy": claim["policy_id"], "day": claim["occurred_on"],
              "members": json.dumps(list(members))}
    return [(kind, row[0]) for kind, query in queries for row in db.execute(query, values)]


def record_hints(db, claim_id, found, recorded):
    """Hält neue Tatsachen fest. Eine bekannte entsteht nicht noch einmal."""
    for kind, other in found:
        if not db.execute("SELECT 1 FROM claim_hints WHERE claim_id = ? AND other_claim_id = ? AND kind = ?", (claim_id, other, kind)).fetchone():
            _insert(db, "claim_hints", {"claim_id": claim_id, "other_claim_id": other, "kind": kind, "ruleset": small_claims.RULES.version}, small_claims.ACTOR, recorded)


def hints(db, claim_id):
    return [dict(row, label=small_claims.HINTS[row["kind"]], outcome_label=small_claims.HINT_OUTCOMES.get(row["outcome"])) for row in db.execute("""
        SELECT h.id, h.kind, h.other_claim_id, c.number AS other_number, h.recorded_at, r.outcome, r.reason, r.recorded_by AS reviewed_by, r.recorded_at AS reviewed_at
        FROM claim_hints h JOIN claims c ON c.id = h.other_claim_id LEFT JOIN claim_hint_reviews r ON r.hint_id = h.id WHERE h.claim_id = ? ORDER BY h.id""", (claim_id,))]


def review_hint(db, hint_id, outcome, reason, actor, recorded):
    return _insert(db, "claim_hint_reviews", {"hint_id": hint_id, "outcome": outcome, "reason": reason}, actor, recorded)


def forget_hints(db, today, rules=small_claims.RULES):
    """Löscht Hinweise nach Ablauf ihrer Frist mit ihrer Prüfung. Liefert ihre Zahl."""
    before = lambda days: str(date.fromisoformat(today) - timedelta(days=days))
    due = [row[0] for row in db.execute("""
        SELECT h.id FROM claim_hints h LEFT JOIN claim_hint_reviews r ON r.hint_id = h.id
        WHERE CASE WHEN r.outcome = 'confirmed' THEN r.effective_at < ? ELSE h.effective_at < ? END""", (before(rules.confirmed_days), before(rules.unconfirmed_days)))]
    for table, column in (("claim_hint_reviews", "hint_id"), ("claim_hints", "id")):
        db.execute(f"DELETE FROM {table} WHERE {column} IN (SELECT value FROM json_each(?))", (json.dumps(due),))
    return len(due)


# Ergebnisse

def record_check(db, claim_id, demand, stage, result, granted_today, recorded):
    """Speichert ein Ergebnis, wenn es sich vom letzten unterscheidet. Liefert seine Nummer."""
    values = {"claim_id": claim_id, "demand_id": demand["id"], "ruleset": small_claims.RULES.version, "stage": stage, "outcome": result.outcome,
              "reasons": json.dumps(result.reasons, ensure_ascii=False), "amount": str(result.total)}
    last = db.execute("SELECT * FROM claim_rule_checks WHERE claim_id = ? ORDER BY id DESC LIMIT 1", (claim_id,)).fetchone()
    if last and all(last[key] == value for key, value in values.items()):
        return last["id"]
    return _insert(db, "claim_rule_checks", {**values, "granted_today": str(granted_today)}, small_claims.ACTOR, recorded)


def checks(db, claim_id):
    return [dict(row, reasons=json.loads(row["reasons"])) for row in db.execute(
        "SELECT id, demand_id, ruleset, stage, outcome, reasons, amount, recorded_at FROM claim_rule_checks WHERE claim_id = ? ORDER BY id", (claim_id,))]


def last_reasons(db):
    """Je Schaden die Gründe des letzten Ergebnisses aus Stufe 2, für den Arbeitskorb."""
    return {row["claim_id"]: [reason["text"] for reason in json.loads(row["reasons"])] for row in db.execute("""
        SELECT claim_id, reasons FROM claim_rule_checks WHERE id IN (SELECT MAX(id) FROM claim_rule_checks GROUP BY claim_id) AND stage = 'decision' AND outcome = 'person'""")}


def due(db):
    """Bestätigte Schäden, über die noch niemand entscheidet, älteste Bestätigung zuerst."""
    return [row[0] for row in db.execute("""
        SELECT d.claim_id FROM claim_demands d WHERE d.id = (SELECT MAX(id) FROM claim_demands WHERE claim_id = d.claim_id)
          AND NOT EXISTS (SELECT 1 FROM claim_reviews WHERE claim_id = d.claim_id) ORDER BY d.id""")]


def comparisons(db, start=_ALWAYS[0], end=_ALWAYS[1], ruleset=None):
    """Zusagen aus Stufe 1, über die inzwischen eine Person entschieden hat: ``same``, ``false_grant`` oder ``more``.

    Kam nach der Bestätigung eine neue Angabe hinzu, lag der Person ein anderer Fall vor. Er zählt nicht.
    """
    result = []
    for check in db.execute("""
        SELECT k.claim_id, k.demand_id, d.recorded_at AS confirmed_at FROM claim_rule_checks k JOIN claim_demands d ON d.id = k.demand_id
        WHERE k.id IN (SELECT MAX(id) FROM claim_rule_checks GROUP BY claim_id) AND k.stage = 'comparison' AND k.outcome = 'grant' AND (? IS NULL OR k.ruleset = ?)
    """, (ruleset, ruleset)).fetchall():
        found = db.execute("""
            SELECT i.amount AS demanded, d.outcome, d.amount, d.recorded_at FROM claim_demand_items i LEFT JOIN claim_decisions d ON d.id = (
                SELECT MAX(x.id) FROM claim_decisions x JOIN claim_item_assessments s ON s.id = x.assessment_id WHERE s.item_id = i.item_id AND x.advance = 0)
            WHERE i.demand_id = ?""", (check["demand_id"],)).fetchall()
        if any(row["outcome"] is None for row in found) or not start <= max(row["recorded_at"] for row in found) < end or changed_since(db, check["claim_id"], check["confirmed_at"]):
            continue
        amounts = [(Decimal(row["amount"] or 0), Decimal(row["demanded"])) for row in found]
        verdict = "false_grant" if any(paid < wanted for paid, wanted in amounts) or any(row["outcome"] != "full" for row in found) \
            else "more" if any(paid > wanted for paid, wanted in amounts) else "same"
        result.append({"claim_id": check["claim_id"], "verdict": verdict})
    return result


def hint_figures(db, start, end):
    """Je Tatsache die Zahl der geprüften und der harmlosen Hinweise."""
    found = {row[0]: (row[1], row[2]) for row in db.execute("""
        SELECT h.kind, COUNT(*), SUM(r.outcome = 'dismissed') FROM claim_hint_reviews r JOIN claim_hints h ON h.id = r.hint_id
        WHERE r.recorded_at >= ? AND r.recorded_at < ? GROUP BY h.kind""", (start, end))}
    return {kind: found.get(kind, (0, 0)) for kind in small_claims.HINTS}
