"""Gemeinsame Prüfungen und Einträge für Anträge und Verträge."""
import json
from uuid import uuid4

from . import application_calculations as calculations
from . import clock
from .store import encode
from ..modules.customers import identity
from ..modules.policies import holders
from ..modules.policies.limits import peak_overlap, rule_for
from ..modules.products.catalog import product_version


def _decision(db, application_id, start, end, rule, outcome, reason, details=None):
    recorded = clock.utc_now()
    db.execute("""
        UPDATE application_decisions SET technical_valid_to = ?
        WHERE application_id = ? AND technical_valid_to IS NULL
    """, (recorded, application_id))
    db.execute("""
        INSERT INTO application_decisions
        (application_id, recorded_at, effective_at, business_valid_to, outcome, reason, ruleset, maximum, details)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (application_id, recorded, start, end, outcome, reason, rule["ruleset"], rule["maximum"],
          encode(details) if details is not None else None))


def _termination_request(db, application_id, policy_id, kind, recorded, effective, deadline,
                         ruleset, outcome, reason, request_reason, catalog, actor=None):
    request_id = str(uuid4())
    db.execute("""
        INSERT INTO termination_requests
        (id, application_id, policy_id, kind, recorded_at, effective_at, deadline, ruleset, outcome, reason,
         request_reason, reason_code, reason_catalog_version, line_reason_catalog_version, recorded_by)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (request_id, application_id, policy_id, kind, recorded, effective, str(deadline),
          ruleset, outcome, reason, request_reason.label, request_reason.code, catalog.version,
          catalog.line.version, actor))
    return request_id


def _eligibility(db, customer_id, rule, start, end, exclude=None):
    members = identity.members(db, customer_id)
    if not members:
        raise ValueError("Kunde nicht gefunden.")
    held, values = holders.held_by(members)
    rows = db.execute(f"""
        SELECT i.business_valid_from, i.business_valid_to
        FROM policy_time_intervals i
        JOIN policy_versions v ON v.id = i.version_id
        JOIN issued_policies p ON p.id = i.policy_id
        JOIN applications a ON a.id = p.application_id
        WHERE {held} AND a.line_id = ?
          AND json_extract(v.snapshot, '$.status') = 'active'
          AND i.technical_valid_to IS NULL
          AND (i.business_valid_to IS NULL OR i.business_valid_to > ?)
          AND (? IS NULL OR i.business_valid_from < ?)
          AND (? IS NULL OR p.id <> ?)
    """, (*values, rule["line"], start, end, end, exclude, exclude)).fetchall()
    peak = peak_overlap([(row[0], row[1]) for row in rows], start, end)
    if peak >= rule["maximum"]:
        return "rejected", "Die zulässige Anzahl gleichzeitig aktiver Verträge dieser Sparte wird überschritten."
    return "accepted", "Die Vertragsgrenze wird im beantragten Zeitraum eingehalten."


def _assess(db, customer_id, quote, inputs, start, end, exclude=None):
    version = product_version(quote["product"], quote["version"])
    rule = rule_for(quote["product"], quote["version"])
    outcome, reason, checks = version.acceptance_rules.evaluate(inputs)
    details = {"product": quote["product"], "product_version": quote["version"], "checks": checks,
               "product_outcome": outcome, "product_reason": reason}
    if outcome == "accepted":
        outcome, reason = _eligibility(db, customer_id, rule, start, end, exclude)
        details["contract_limit"] = outcome
    return rule, outcome, reason, details


def _application(row, db):
    calculation = calculations.latest(db, row["id"])
    return {"id": row["id"], "recorded_at": row["recorded_at"], "effective_at": row["effective_at"],
            "calculation_id": calculation["id"], "inputs": calculation["inputs"], "quote": calculation["quote"],
            "customer_id": row["customer_id"], "line_id": row["line_id"], "effective_until": row["effective_until"],
            "payment_frequency": row["payment_frequency"]}


def _reference_calculation(db, snapshot):
    """Neue Snapshots verweisen auf die flach gespeicherte Berechnung."""
    snapshot = dict(snapshot)
    if "calculation_id" not in snapshot:
        snapshot["calculation_id"] = calculations.latest(db, snapshot["application_id"])["id"]
    snapshot.pop("inputs", None)
    snapshot.pop("quote", None)
    return snapshot


def _check_policy_span(db, policy_id, start, end):
    """Prüft die Vertragsgrenze je Versicherungsnehmer. Liefert den letzten vor dem Ende."""
    row = db.execute("""
        SELECT v.snapshot FROM issued_policies p
        JOIN policy_versions v ON v.policy_id = p.id AND v.change_key = 'issue'
        WHERE p.id = ?
    """, (policy_id,)).fetchone()
    if not row:
        raise ValueError("Police nicht gefunden.")
    snapshot = json.loads(row["snapshot"])
    quote = snapshot.get("quote")
    if quote is None:
        quote = calculations.by_id(db, snapshot["calculation_id"])["quote"]
    rule = rule_for(quote["product"], quote["version"])
    spans = holders.recorded_spans(db, policy_id, start, end)
    for span in spans:
        outcome, reason = _eligibility(db, span["customer_id"], rule, span["from"], span["to"], policy_id)
        if outcome == "rejected":
            raise ValueError(reason)
    return spans[-1]["customer_id"]
