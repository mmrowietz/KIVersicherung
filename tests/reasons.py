"""Entscheidungen in Tests: nennen die aktuelle Aufbereitung und begründen als Freitext, solange der Test keine eigene Wahl trifft."""
from backend.database import applications as store


def free(text="Geprüft", missing="Testfall"):
    return {"code": None, "text": text, "missing": missing}


def pick(preparation, code, **fields):
    """Wahl der freigegebenen Fassung aus der Aufbereitung."""
    found = next(item for item in preparation["reasons"] if item["code"] == code)
    return {"code": code, "version": found["version"], "fields": fields}


def _reason(value):
    return free(value) if isinstance(value, str) else value


def of_claim(claim_id):
    return store.claim_details(claim_id)["preparation"]


def of_contract(policy_id):
    return store.insurer_case(policy_id)["preparation"]


def decide_claim(claim_id, items, actor):
    items = [dict(item, reason=_reason(item["reason"])) if isinstance(item, dict) and "reason" in item else item for item in items] if isinstance(items, list) else items
    return store.decide_claim(claim_id, items, of_claim(claim_id)["fingerprint"], actor)


def answer_claim_advance(claim_id, request_id, outcome, reason, actor, items=None, ground=None):
    return store.answer_claim_advance(claim_id, request_id, outcome, _reason(reason), of_claim(claim_id)["fingerprint"], actor, items, ground)


def insurer_cancel(policy_id, reason, effective, actor, justification="Geprüft"):
    return store.insurer_cancel(policy_id, reason, effective, _reason(justification), of_contract(policy_id)["fingerprint"], actor)


def reject_proposal(policy_id, reason, actor):
    return store.reject_proposal(policy_id, _reason(reason), of_contract(policy_id)["fingerprint"], actor)
