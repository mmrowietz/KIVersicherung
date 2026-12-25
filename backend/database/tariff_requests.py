"""Protokoll der Tarifwechsel, auch der abgelehnten."""
import json

from ..modules.policies import change_reviews


def record(db, policy_id, change, recorded, change_id=None):
    change_reviews.record(
        db, "tariff_change", change["outcome"], change["decision_reason"], change["ruleset"], recorded, change["effective_at"],
        policy_id=policy_id, customer_id=change["customer_id"], change_id=change_id, product_id=change["source"].product.id,
        previous_version=change["source"].version, tariff_version=change["version"],
        previous_premium=change["previous_premium"], premium=change["premium"], currency=change["currency"],
        acceptance_ruleset=change["acceptance_ruleset"], details=change["details"], reason=change["reason"],
        recorded_by=change["actor"])


def history(db, policy_id):
    return [dict(row, details=json.loads(row["details"])) for row in db.execute(f"""
        SELECT id, customer_id, previous_version, tariff_version, previous_premium, premium, currency, outcome,
               decision_reason, ruleset, acceptance_ruleset, details, reason, recorded_at, effective_at
        FROM {change_reviews.TARIFF.rows} WHERE policy_id = ? ORDER BY id
    """, (policy_id,))]
