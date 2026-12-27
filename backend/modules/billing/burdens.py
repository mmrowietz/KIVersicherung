"""Welche Forderungen eines Vertrags den Kunden besonders belasten (§ 366 Abs. 2 BGB) und welche der Erstbeitrag ist (§ 37 VVG)."""
from datetime import date, timedelta

from . import dunning_rules


def first_premium(db, policy_id):
    """Rechnung oder erste Rate, mit der der Vertrag begann. Jeder spätere Beitrag ist ein Folgebeitrag (§ 38 VVG)."""
    row = db.execute("""
        SELECT i.customer_id, COALESCE(r.id, i.id) AS id, COALESCE(r.due_date, i.due_date) AS due, COALESCE(r.amount, i.amount) AS amount FROM invoices i
        LEFT JOIN invoice_installments r ON r.invoice_id = i.id AND r.position = 1
        WHERE i.policy_id = ? AND i.kind = 'premium' ORDER BY i.recorded_at, i.rowid LIMIT 1
    """, (policy_id,)).fetchone()
    return row and dict(row)


def by_charge(db, policy_id):
    """Tag je Forderung, ab dem sie den Kunden stärker belastet als andere.

    Beim Erstbeitrag drohen ab Verzug Rücktritt und Verlust des Schutzes, nach der letzten Mahnung Kündigung und Verlust des Schutzes,
    ab einer Klage Zinsen und Kosten.
    """
    days = [(row["item"], row["day"]) for row in db.execute("""
        SELECT COALESCE(i.installment_id, i.invoice_id, i.payment_id) AS item, n.effective_at AS day, n.stage, c.ruleset
        FROM dunning_cases c JOIN dunning_case_items i ON i.case_id = c.id JOIN dunning_notices n ON n.case_id = c.id WHERE c.policy_id = ?
    """, (policy_id,)) if row["stage"] == len(dunning_rules.VERSIONS[row["ruleset"]].deadlines)]
    days += [tuple(row) for row in db.execute("""
        SELECT COALESCE(i.installment_id, i.invoice_id), p.effective_at FROM recoveries r JOIN recovery_items i ON i.recovery_id = r.id
        JOIN proceeding_recovery_items p ON p.item_id = i.id WHERE r.policy_id = ? AND i.invoice_id IS NOT NULL
    """, (policy_id,))]
    first = first_premium(db, policy_id)
    if first:
        days.append((first["id"], str(date.fromisoformat(first["due"]) + timedelta(days=1))))
    result = {}
    for item, day in days:
        result[item] = min(day, result.get(item, day))
    return result
