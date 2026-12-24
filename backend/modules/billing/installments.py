"""Zahlweise je Vertrag und Aufteilung einer Beitragsrechnung in Raten.

Die Rechnung bleibt die Forderung über den ganzen Zeitraum. Raten legen nur fest, wann welcher Teil fällig ist.
"""
import calendar
from datetime import date
from decimal import Decimal
from uuid import uuid4

from ..products.payment_plan import FREQUENCIES

DEFAULT = {"frequency": "yearly", "surcharge_percent": "0", "ruleset": None}


def _add_months(start, months):
    years, month = divmod(start.month - 1 + months, 12)
    year, month = start.year + years, month + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def plan(amount, start, end, frequency, first_due):
    """Raten als ``(Fälligkeit, Betrag)``. Ihre Summe entspricht genau dem Betrag, Restcents trägt die erste Rate zuerst."""
    step = 12 // FREQUENCIES[frequency]
    starts = [day for day in (_add_months(start, step * n) for n in range(FREQUENCIES[frequency])) if day < end]
    share, rest = divmod(int(Decimal(amount) * 100), len(starts))
    parts = [(max(day, first_due), share + (n < rest)) for n, day in enumerate(starts)]
    return [(str(due), str((Decimal(cents) / 100).quantize(Decimal("0.01")))) for due, cents in parts if cents]


def store(db, invoice, frequency, first_due, end=None):
    """Speichert Raten nur bei unterjähriger Zahlung mit mehreren Fälligkeiten."""
    parts = plan(invoice["amount"], date.fromisoformat(invoice["period_from"]),
                 end or date.fromisoformat(invoice["period_to"]), frequency, first_due)
    if len(parts) < 2:
        return []
    rows = [{"id": str(uuid4()), "position": n, "due_date": due, "amount": amount}
            for n, (due, amount) in enumerate(parts, 1)]
    db.executemany("""
        INSERT INTO invoice_installments (id, invoice_id, position, due_date, amount, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, [(r["id"], invoice["id"], r["position"], r["due_date"], r["amount"], invoice["recorded_at"],
           invoice["effective_at"]) for r in rows])
    return rows


def by_invoice(db, policy_id):
    result = {}
    for row in db.execute("""
        SELECT r.invoice_id, r.id, r.position, r.due_date, r.amount
        FROM invoice_installments r JOIN invoices i ON i.id = r.invoice_id
        WHERE i.policy_id = ? ORDER BY r.invoice_id, r.position
    """, (policy_id,)):
        result.setdefault(row["invoice_id"], []).append({key: row[key] for key in ("id", "position", "due_date", "amount")})
    return result


def terms_at(db, policy_id, day):
    """Vereinbarte Zahlweise für einen Abrechnungszeitraum, der an ``day`` beginnt."""
    row = db.execute("""
        SELECT frequency, surcharge_percent, ruleset, effective_at FROM payment_frequencies
        WHERE policy_id = ? AND effective_at <= ? ORDER BY effective_at DESC, id DESC LIMIT 1
    """, (policy_id, str(day))).fetchone()
    return dict(row) if row else dict(DEFAULT, effective_at=None)


def agree(db, policy_id, frequency, rules, effective, actor, recorded, reason=None):
    db.execute("""
        INSERT INTO payment_frequencies
        (policy_id, frequency, surcharge_percent, ruleset, reason, recorded_by, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (policy_id, frequency, str(rules.surcharge(frequency)), rules.version, reason, actor, recorded, effective))


def restore_terms(db, policy_id, since, actor, recorded, reason):
    """Stellt die Zahlweise wieder her, die vor ``since`` vereinbart war."""
    for effective in [row[0] for row in db.execute("""
        SELECT DISTINCT effective_at FROM payment_frequencies WHERE policy_id = ? AND recorded_at >= ? ORDER BY 1
    """, (policy_id, since))]:
        db.execute("""
            INSERT INTO payment_frequencies
            (policy_id, frequency, surcharge_percent, ruleset, reason, recorded_by, recorded_at, effective_at)
            SELECT policy_id, frequency, surcharge_percent, ruleset, ?, ?, ?, ? FROM payment_frequencies
            WHERE policy_id = ? AND recorded_at < ? AND effective_at <= ? ORDER BY effective_at DESC, id DESC LIMIT 1
        """, (reason, actor, recorded, effective, policy_id, since, effective))


def next_period(db, policy_id):
    """Beginn des ersten noch nicht berechneten Zeitraums, sofern der Vertrag dann noch besteht."""
    start = db.execute("SELECT MAX(period_to) FROM invoices WHERE policy_id = ? AND kind = 'premium'",
                       (policy_id,)).fetchone()[0]
    active = start and db.execute("""
        SELECT 1 FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND json_extract(v.snapshot, '$.status') = 'active'
          AND i.business_valid_from <= ? AND (i.business_valid_to IS NULL OR i.business_valid_to > ?)
    """, (policy_id, start, start)).fetchone()
    return start if active else None


def overview(db, policy_id, today):
    """Heutige Zahlweise und die ab dem nächsten Zeitraum vereinbarte."""
    current = db.execute("""
        SELECT payment_frequency FROM invoices WHERE policy_id = ? AND kind = 'premium'
        ORDER BY period_from <= ? DESC, ABS(julianday(period_from) - julianday(?)) LIMIT 1
    """, (policy_id, today, today)).fetchone()
    start = next_period(db, policy_id)
    return {"frequency": (current and current[0]) or DEFAULT["frequency"],
            "next": {"frequency": terms_at(db, policy_id, start)["frequency"], "effective_at": start} if start else None}
