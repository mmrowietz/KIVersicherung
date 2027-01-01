"""Protokoll des Bankkontos: Auszüge, Umsätze, Zuordnungen, offene Klärungen und Tagesabgleiche. Nichts davon wird geändert."""
import json

from ..customers import identity
from ...database.clock import business_day

OUTCOMES = {"booked": "gebucht", "linked": "schon von Hand gebucht", "repaid": "Rückzahlung zu einem Schaden", "charged_back": "zurückgebucht",
            "returned_payout": "Auszahlung kam zurück", "confirmed": "Auszahlung bestätigt", "sent_back": "an den Absender zurück", "explained": "von einer Person erklärt"}
REASONS = {"unknown": "Weder Verwendungszweck noch Konto weisen auf eine Forderung hin.", "conflict": "Der Verwendungszweck nennt mehrere Rechnungen, Verträge oder Schäden.",
           "no_claim": "Der genannte Schaden hat keine offene Rückforderung in dieser Höhe.", "ambiguous": "Mehrere Forderungen oder Personen kommen infrage.",
           "not_payable": "Die genannte Rechnung ist eine Gutschrift.", "erased": "Die Daten des genannten Vertrags sind gelöscht.",
           "return_unmatched": "Zu dieser Rücklastschrift fehlt ein eindeutiger Zahlungseingang.", "debit_unknown": "Zu dieser Abbuchung fehlt ein Zahlungsauftrag.",
           "order_mismatch": "Der Betrag weicht vom Zahlungsauftrag ab oder der Auftrag ist schon erledigt.", "order_returned": "Eine Zahlung kam zurück, die eine Person neu veranlassen muss."}
_OPEN = "NOT EXISTS (SELECT 1 FROM bank_assignments a WHERE a.entry_id = e.id)"
_UNREVIEWED = f"{_OPEN} AND NOT EXISTS (SELECT 1 FROM bank_reviews r WHERE r.entry_id = e.id)"


def _insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def add_statement(db, statement, actor, recorded):
    """Speichert nur Umsätze, die noch kein Auszug nannte. Liefert die Zahl der neuen."""
    values = {key: value for key, value in statement.items() if key != "entries"}
    statement_id = _insert(db, "bank_statements", dict(values, entry_count=len(statement["entries"])), actor, recorded)
    new = 0
    for entry in statement["entries"]:
        known = db.execute("SELECT content_key FROM bank_entries WHERE bank_reference = ?", (entry["bank_reference"],)).fetchone()
        if known is None:
            _insert(db, "bank_entries", dict(entry, statement_id=statement_id), actor, recorded)
            new += 1
        elif len(known[0]) == len(entry["content_key"]) and known[0] != entry["content_key"]:  # Nach einer Löschung steht hier keine Prüfsumme mehr.
            raise ValueError("Der Auszug nennt zu einer bekannten Kennung der Bank andere Angaben. Er wurde nicht übernommen.")
    return new


def known_file(db, sha256):
    return db.execute("SELECT 1 FROM bank_statements WHERE sha256 = ?", (sha256,)).fetchone() is not None


def pending(db):
    """Umsätze, die noch keine Regel gesehen hat."""
    return [row[0] for row in db.execute(f"SELECT e.id FROM bank_entries e WHERE {_UNREVIEWED} ORDER BY e.booked_on, e.id")]


def entry(db, entry_id):
    row = db.execute(f"SELECT e.*, {_OPEN} AS open FROM bank_entries e WHERE e.id = ?", (entry_id,)).fetchone()
    return dict(row) if row else None


def paused_since(db, customer_id):
    """Tag, seit dem ein unklarer Umsatz zu dieser Person gehören kann oder nicht ausgewertete Eingänge warten, sonst ``None``."""
    days = [row[0] for row in db.execute(f"SELECT MIN(e.effective_at) FROM bank_entries e WHERE e.direction = 'credit' AND {_UNREVIEWED}") if row[0]]
    open_ones = db.execute(f"""SELECT c.customer_id, MIN(c.effective_at) AS day FROM bank_candidates c JOIN bank_entries e ON e.id = c.entry_id
                               WHERE {_OPEN} GROUP BY c.customer_id""").fetchall()
    root = identity.canonical(db, customer_id) if open_ones else None
    return min(days + [row["day"] for row in open_ones if identity.canonical(db, row["customer_id"]) == root], default=None)


def assign(db, entry_id, outcome, origin, reason, ruleset, actor, recorded, **link):
    return _insert(db, "bank_assignments", {"entry_id": entry_id, "outcome": outcome, "origin": origin, "reason": reason, "ruleset": ruleset, **link}, actor, recorded)


def review(db, entry_id, reason, candidates, conversation_id, ruleset, actor, recorded):
    """Der Umsatz wartet auf eine Person. ``candidates`` nennt je möglichem Zahler, warum er infrage kommt."""
    _insert(db, "bank_reviews", {"entry_id": entry_id, "reason": reason, "conversation_id": conversation_id, "ruleset": ruleset}, actor, recorded)
    for customer_id, basis in candidates.items():
        _insert(db, "bank_candidates", {"entry_id": entry_id, "customer_id": customer_id, "basis": basis}, actor, recorded)


def waiting(db):
    """Nicht zugeordnete Umsätze, der älteste zuerst. Ohne ``reason`` hat ihn noch keine Regel ausgewertet."""
    return [dict(row) for row in db.execute(f"""
        SELECT e.*, r.reason, r.conversation_id, COALESCE(r.effective_at, e.effective_at) AS since
        FROM bank_entries e LEFT JOIN bank_reviews r ON r.entry_id = e.id WHERE {_OPEN} ORDER BY e.id""")]


def candidates(db, entry_id):
    return [dict(row) for row in db.execute("SELECT customer_id, basis FROM bank_candidates WHERE entry_id = ? ORDER BY id", (entry_id,))]


def receipt_of(db, end_to_end, amount):
    """Gebuchte Eingänge mit dieser Ende-zu-Ende-Kennung, die noch keine Gegenbuchung haben."""
    return [dict(row) for row in db.execute("""
        SELECT p.* FROM bank_entries e JOIN bank_assignments a ON a.entry_id = e.id AND a.outcome IN ('booked', 'linked') JOIN payments p ON p.id = a.payment_id
        WHERE e.end_to_end = ? AND e.direction = 'credit' AND p.amount = ? AND NOT EXISTS (SELECT 1 FROM payments x WHERE x.related_payment_id = p.id)""",
        (end_to_end, amount))]


def unlinked_receipts(db, policy_id, customer_ids, amount):
    """Von Hand erfasste Eingänge in dieser Höhe, zu denen noch kein Umsatz gehört."""
    return [dict(row) for row in db.execute("""
        SELECT p.* FROM payments p WHERE p.policy_id = ? AND p.customer_id IN (SELECT value FROM json_each(?)) AND p.kind = 'receipt' AND p.amount = ?
          AND NOT EXISTS (SELECT 1 FROM payments x WHERE x.related_payment_id = p.id) AND NOT EXISTS (SELECT 1 FROM bank_assignments a WHERE a.payment_id = p.id)
        ORDER BY p.effective_at""", (policy_id, json.dumps(list(customer_ids)), amount))]


def statements(db, limit=None):
    """Auszüge in der Reihenfolge ihrer Tage."""
    rows = db.execute("SELECT * FROM bank_statements ORDER BY opened_on, closed_on, id").fetchall()
    return [dict(row) for row in (rows[-limit:] if limit else rows)]


def recent(db, limit=50):
    return [dict(row) for row in db.execute("""
        SELECT e.id, e.booked_on, e.direction, e.amount, e.currency, e.party_name, e.iban, e.purpose, a.outcome, a.origin, a.reason, a.policy_id, a.recorded_by, a.recorded_at
        FROM bank_assignments a JOIN bank_entries e ON e.id = a.entry_id ORDER BY a.recorded_at DESC, e.id DESC LIMIT ?""", (limit,))]


def clear(db, kind, subject, reason, actor, recorded):
    return _insert(db, "bank_clearances", {"kind": kind, "subject": subject, "reason": reason}, actor, recorded)


def cleared(db):
    return {(row["kind"], row["subject"]) for row in db.execute("SELECT kind, subject FROM bank_clearances")}


def record_reconciliation(db, covered_until, compared, deviations, ruleset, actor, recorded):
    return _insert(db, "bank_reconciliations", {"covered_until": covered_until, "compared": compared, "deviations": json.dumps(deviations, ensure_ascii=False),
                                                "deviation_count": len(deviations), "ruleset": ruleset}, actor, recorded)


def last_reconciliation(db):
    row = db.execute("SELECT * FROM bank_reconciliations ORDER BY id DESC LIMIT 1").fetchone()
    return dict(row, deviations=json.loads(row["deviations"])) if row else None
