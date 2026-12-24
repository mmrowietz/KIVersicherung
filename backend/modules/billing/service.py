"""Beitragsrechnungen und Gutschriften innerhalb der Vertragstransaktion."""
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

PAYMENT_DAYS = 14


def _next_number(db, year):
    count = db.execute("SELECT COUNT(*) FROM invoices WHERE number LIKE ?", (f"RE-{year}-%",)).fetchone()[0]
    return f"RE-{year}-{count + 1:06d}"


def _one_year_later(start):
    try:
        return start.replace(year=start.year + 1)
    except ValueError:  # 29. Februar
        return date(start.year + 1, 3, 1)


def premium_for_period(annual, start, contract_end=None):
    """Jahresbeitrag, bei kürzerer Vertragslaufzeit taggenau anteilig. Ende ist ausschließlich."""
    full_end = _one_year_later(start)
    end = min(full_end, contract_end) if contract_end else full_end
    amount = Decimal(annual) * (end - start).days / (full_end - start).days
    return str(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)), end


def _insert(db, **values):
    values["id"] = str(uuid4())
    values["number"] = _next_number(db, values["recorded_at"][:4])
    values["effective_at"] = values["recorded_at"][:10]
    columns = ", ".join(values)
    db.execute(f"INSERT INTO invoices ({columns}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))
    return values


def create_premium_invoice(db, policy, quote, recorded):
    """Erstrechnung für das erste Versicherungsjahr. ``policy`` ist der Stand bei Policierung."""
    start = date.fromisoformat(policy["effective_at"])
    end = date.fromisoformat(policy["effective_until"]) if policy.get("effective_until") else None
    amount, period_end = premium_for_period(quote["premium"], start, end)
    due = max(start, date.fromisoformat(recorded[:10]) + timedelta(days=PAYMENT_DAYS))
    return _insert(db, policy_id=policy["policy_id"], kind="premium", recorded_at=recorded, due_date=str(due),
                   period_from=str(start), period_to=str(period_end), amount=amount, currency=quote["currency"],
                   calculation_id=policy.get("calculation_id"), related_invoice_id=None)


def credit_open_invoices(db, policy_id, recorded):
    """Hebt alle noch nicht gutgeschriebenen Rechnungen der Police vollständig auf."""
    rows = db.execute("""
        SELECT * FROM invoices i WHERE policy_id = ? AND kind = 'premium'
        AND NOT EXISTS (SELECT 1 FROM invoices c WHERE c.related_invoice_id = i.id) ORDER BY number
    """, (policy_id,)).fetchall()
    return [_insert(db, policy_id=policy_id, kind="credit", recorded_at=recorded, due_date=recorded[:10],
                    period_from=row["period_from"], period_to=row["period_to"], amount="-" + row["amount"],
                    currency=row["currency"], calculation_id=row["calculation_id"], related_invoice_id=row["id"])
            for row in rows]


def list_invoices(db, policy_id):
    return [dict(row) for row in db.execute("""
        SELECT id, number, kind, recorded_at, due_date, period_from, period_to, amount, currency, related_invoice_id
        FROM invoices WHERE policy_id = ? ORDER BY number
    """, (policy_id,))]
