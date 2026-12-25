"""Protokoll der Versicherungsnehmerwechsel, auch der abgelehnten."""
import json

from ..modules.policies import change_reviews


def record(db, policy_id, change_code, request, outcome, recorded, effective, change_id=None):
    change_reviews.record(
        db, change_code, outcome, request["decision_reason"], request["ruleset"], recorded, effective, policy_id=policy_id,
        previous_customer_id=request["previous_customer_id"], customer_id=request["customer_id"], change_id=change_id,
        details=request["details"], reason=request["reason"], recorded_by=request["actor"])


def history(db, policy_id):
    return [dict(row, details=json.loads(row["details"])) for row in db.execute(f"""
        SELECT id, previous_customer_id, customer_id, outcome, decision_reason, ruleset, details, reason,
               recorded_by, recorded_at, effective_at
        FROM {change_reviews.HOLDER.rows} WHERE policy_id = ? ORDER BY id
    """, (policy_id,))]
