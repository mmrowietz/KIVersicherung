"""Zahlung nach einer Kündigung wegen Zahlungsverzugs: Betrag, Frist und Ergebnis (§ 38 Abs. 3 VVG)."""
from datetime import date
from decimal import Decimal

from . import payments
from ..customers import identity
from ..documents import deliveries
from ..policies.periods import month_after_receipt
from ...database.clock import business_day

RULESET = "cancellation-cure-demo-v1"
LABELS = {"open": "offen", "expired": "Frist abgelaufen", "reinstated": "Kündigung unwirksam", "blocked": "Klärung nötig"}


def offer(db, policy_id, request_id, document_id, cure, recorded):
    """Hält zur Kündigung fest, welche Zahlung sie unwirksam macht."""
    db.execute("""
        INSERT INTO cancellation_cures (policy_id, customer_id, request_id, document_id, amount, currency, ruleset, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (policy_id, cure["customer_id"], request_id, document_id, cure["amount"], cure["currency"], RULESET, recorded, business_day(recorded)))


def latest(db, policy_id):
    """Angebot zur jüngsten Kündigung wegen Zahlungsverzugs mit letztem Zahlungstag, sonst ``None``.

    ``deadline`` fehlt, solange das Kündigungsschreiben nicht zugestellt ist. Die Frist hat dann nicht begonnen.
    """
    row = db.execute("SELECT * FROM cancellation_cures WHERE policy_id = ? ORDER BY id DESC LIMIT 1", (policy_id,)).fetchone()
    if row is None:
        return None
    received = deliveries.by_policy(db, policy_id).get(row["document_id"], {}).get("delivered_on")
    return dict(row, deadline=received and str(month_after_receipt(date.fromisoformat(received))))


def paid(db, cure):
    """Rechtzeitig gezahlter Betrag seit der Kündigung. Auszahlungen seitdem und Rückbuchungen mindern ihn."""
    members = identity.members(db, cure["customer_id"])
    total = payments.ZERO
    for row in db.execute(f"""
        SELECT p.kind, p.amount, p.effective_at FROM payments p
        WHERE p.policy_id = ? AND p.customer_id IN ({', '.join('?' for _ in members)}) AND p.recorded_at > ? AND p.related_payment_id IS NULL
          AND NOT EXISTS (SELECT 1 FROM payments r WHERE r.related_payment_id = p.id)
    """, (cure["policy_id"], *members, cure["recorded_at"])):
        if row["kind"] != "receipt" or cure["deadline"] is None or row["effective_at"] <= cure["deadline"]:
            total += Decimal(row["amount"])
    return total


def result(db, cure):
    """Letztes Ergebnis einer Zahlung zu diesem Angebot."""
    return db.execute("SELECT outcome, reason, effective_at FROM cancellation_cure_results WHERE cure_id = ? ORDER BY id DESC LIMIT 1",
                      (cure["id"],)).fetchone()


def record(db, cure, payment_id, outcome, reason, recorded):
    db.execute("""
        INSERT INTO cancellation_cure_results (cure_id, payment_id, outcome, reason, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?, ?)
    """, (cure["id"], payment_id, outcome, reason, recorded, business_day(recorded)))
