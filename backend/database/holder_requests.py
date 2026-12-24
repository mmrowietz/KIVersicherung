"""Protokoll der Versicherungsnehmerwechsel, auch der abgelehnten."""
import json

from .store import encode


def record(db, policy_id, request, outcome, recorded, effective, change_id=None):
    return db.execute("""
        INSERT INTO policy_holder_requests
        (policy_id, previous_customer_id, customer_id, change_id, outcome, decision_reason, ruleset, details, reason,
         recorded_by, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (policy_id, request["previous_customer_id"], request["customer_id"], change_id, outcome,
          request["decision_reason"], request["ruleset"], encode(request["details"]), request["reason"],
          request["actor"], recorded, effective)).lastrowid


def history(db, policy_id):
    return [dict(row, details=json.loads(row["details"])) for row in db.execute("""
        SELECT id, previous_customer_id, customer_id, outcome, decision_reason, ruleset, details, reason,
               recorded_by, recorded_at, effective_at
        FROM policy_holder_requests WHERE policy_id = ? ORDER BY id
    """, (policy_id,))]
