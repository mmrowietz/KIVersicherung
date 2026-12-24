"""Protokoll der Tarifwechsel, auch der abgelehnten."""
import json

from .store import encode


def record(db, policy_id, change, recorded, change_id=None):
    db.execute("""
        INSERT INTO policy_tariff_requests
        (policy_id, customer_id, change_id, product_id, previous_version, tariff_version, previous_premium, premium, currency,
         outcome, decision_reason, ruleset, acceptance_ruleset, details, reason, recorded_by, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (policy_id, change["customer_id"], change_id, change["source"].product.id, change["source"].version, change["version"],
          change["previous_premium"], change["premium"], change["currency"], change["outcome"], change["decision_reason"],
          change["ruleset"], change["acceptance_ruleset"], encode(change["details"]), change["reason"], change["actor"],
          recorded, change["effective_at"]))


def history(db, policy_id):
    return [dict(row, details=json.loads(row["details"])) for row in db.execute("""
        SELECT id, customer_id, previous_version, tariff_version, previous_premium, premium, currency, outcome,
               decision_reason, ruleset, acceptance_ruleset, details, reason, recorded_at, effective_at
        FROM policy_tariff_requests WHERE policy_id = ? ORDER BY id
    """, (policy_id,))]
