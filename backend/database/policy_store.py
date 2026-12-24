"""Vertragsänderungen, Storno und Vertragsabfragen."""
import json
from datetime import date, timedelta

from . import application_calculations as calculations
from . import clock, consequences, events, projections, settlement
from .clock import effective_date, recorded_cutoff
from .store import encode, open_store
from ..modules.customers import identity
from ..modules.customers import repository as customers
from ..modules.policies import endorsements
from ..modules.products.catalog import product_version
from .rules_store import _termination_request, _reference_calculation, _check_policy_span


def change_policy(policy_id, changes, effective, reason, path=None):
    effective = effective_date(effective)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        result = endorsements.add(db, policy_id, "family", effective, changes, reason)
        settlement.after_change(db, policy_id, result["recorded_at"])
        return result


def policy_changes(policy_id, path=None):
    with open_store(path) as db:
        if not db.execute("SELECT 1 FROM issued_policies WHERE id = ?", (policy_id,)).fetchone():
            raise ValueError("Police nicht gefunden.")
        return {
            "changes": [dict(row) for row in db.execute(
                "SELECT * FROM policy_changes WHERE policy_id = ? ORDER BY recorded_at, id", (policy_id,))],
            "evaluations": [dict(row) for row in db.execute("""
                SELECT e.* FROM policy_change_evaluations e JOIN policy_changes c ON c.id = e.change_id
                WHERE c.policy_id = ? ORDER BY e.recorded_at, e.id
            """, (policy_id,))],
            "calculations": [calculations.unpack(row) for row in db.execute("""
                SELECT * FROM policy_premium_calculations WHERE policy_id = ? ORDER BY recorded_at, id
            """, (policy_id,))],
        }


def current_cancellation(db, policy_id):
    """Zuletzt erfasstes Vertragsende, sofern es nicht zurückgenommen wurde."""
    row = db.execute("""
        SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation'
        ORDER BY recorded_at DESC, id DESC LIMIT 1
    """, (policy_id,)).fetchone()
    return row if row and row["operation"] == "upsert" else None


def _by_insurer(row):
    return row is not None and json.loads(row["snapshot"]).get("cancelled_by") == "insurer"


def open_cancellation(db, policy_id, effective):
    """Gemeinsame Prüfungen jeder Kündigung. Liefert Erststand, Kunde und ob ein früheres Ende ersetzt wird."""
    issue_row = db.execute(
        "SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'", (policy_id,)
    ).fetchone()
    if issue_row is None:
        raise ValueError("Police nicht gefunden.")
    if db.execute("SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'application_revocation'",
                  (policy_id,)).fetchone():
        raise ValueError("Der Neugeschäftsantrag wurde widerrufen.")
    if _by_insurer(current_cancellation(db, policy_id)):
        raise ValueError("Der Versicherer hat den Vertrag bereits gekündigt.")
    if effective < issue_row["effective_at"]:
        raise ValueError("Das Stornodatum darf nicht vor dem Versicherungsbeginn liegen.")
    end = json.loads(issue_row["snapshot"]).get("effective_until")
    if end and effective >= end:
        raise ValueError("Das Stornodatum muss vor dem vereinbarten Vertragsende liegen.")
    customer_id = _check_policy_span(db, policy_id, issue_row["effective_at"], effective)
    previous = db.execute(
        "SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation'", (policy_id,)
    ).fetchone() is not None
    return issue_row, customer_id, previous


def cancel(policy_id, effective, path=None, reason=None):
    """Kündigung durch den Kunden."""
    effective = effective_date(effective)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        issue_row, customer_id, previous = open_cancellation(db, policy_id, effective)
        recorded = clock.utc_now()
        issue_snapshot = json.loads(issue_row["snapshot"])
        quote = (issue_snapshot.get("quote") or
                 calculations.by_id(db, issue_snapshot["calculation_id"])["quote"])
        product = product_version(quote["product"], quote["version"])
        event = product.business_events.resolve("customer_cancellation", "customer")
        terms, catalog = product.termination_terms, product.termination_reasons
        selected = catalog.resolve("cancellation", reason)
        deadline = (date.fromisoformat(effective) + timedelta(days=terms.cancellation_backdating_days)
                    if effective < recorded[:10] else
                    date.fromisoformat(effective) - timedelta(days=terms.cancellation_notice_days))
        allowed = terms.cancellation_allowed(recorded, effective)
        message = ("Die produktbezogene Stornofrist ist eingehalten." if allowed else
                   "Das Stornodatum verletzt die produktbezogene Vor- oder Rückdatierungsfrist.")
        application_id = db.execute("SELECT application_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
        _termination_request(db, application_id, policy_id, "cancellation", recorded, effective, deadline,
                             terms.version, "accepted" if allowed else "rejected", message, selected, catalog)
        if not allowed:
            db.commit()
            raise ValueError(message)
        snapshot = dict(_reference_calculation(db, issue_snapshot), customer_id=customer_id, status="cancelled",
                        effective_at=effective, recorded_at=recorded, cancellation_reason=selected.label,
                        cancellation_reason_code=selected.code, reason_catalog_version=catalog.version,
                        termination_ruleset=terms.version, cancelled_by="customer")
        return consequences.apply(db, event, consequences.Context(policy_id, recorded, snapshot, previous))


def withdraw_cancellation(policy_id, path=None, *, by_customer=False):
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("""
            SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation'
            ORDER BY recorded_at DESC, id DESC LIMIT 1
        """, (policy_id,)).fetchone()
        if previous is None or previous["operation"] == "withdraw":
            raise ValueError("Keine zurücknehmbare Stornoänderung vorhanden.")
        if by_customer and _by_insurer(previous):
            raise ValueError("Eine Kündigung durch den Versicherer kann nur dieser zurücknehmen.")
        issue_row = db.execute("""
            SELECT effective_at, snapshot FROM policy_versions
            WHERE policy_id = ? AND change_key = 'issue'
        """, (policy_id,)).fetchone()
        _check_policy_span(db, policy_id, issue_row["effective_at"],
                           json.loads(issue_row["snapshot"]).get("effective_until"))
        recorded = clock.utc_now()
        snapshot = dict(_reference_calculation(db, json.loads(previous["snapshot"])), recorded_at=recorded, withdrawn=True)
        version_id = db.execute("""
            INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, operation)
            VALUES (?, 'cancellation', ?, ?, ?, 'withdraw')
        """, (policy_id, recorded, previous["effective_at"], encode(snapshot))).lastrowid
        if db.execute("SELECT 1 FROM policy_changes WHERE policy_id = ?", (policy_id,)).fetchone():
            endorsements.rebuild(db, policy_id, recorded)
        events.record(db, policy_id, version_id, snapshot, "PolicyCancellationWithdrawn", "correction", recorded)
        projections.refresh_intervals(db, policy_id)
        settlement.after_reinstatement(db, policy_id, previous["effective_at"], recorded)
        return dict(snapshot, version_id=version_id)


def policy_intervals(policy_id, path=None):
    with open_store(path) as db:
        rows = db.execute("""
            SELECT i.*, v.change_key, v.recorded_at, v.snapshot
            FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
            WHERE i.policy_id = ?
            ORDER BY i.technical_valid_from, i.business_valid_from
        """, (policy_id,)).fetchall()
    return [{
        "version_id": row["version_id"], "change_key": row["change_key"],
        "source_recorded_at": row["recorded_at"],
        "technical_valid_from": row["technical_valid_from"], "technical_valid_to": row["technical_valid_to"],
        "business_valid_from": row["business_valid_from"], "business_valid_to": row["business_valid_to"],
        "snapshot": json.loads(row["snapshot"]),
    } for row in rows]


def policy_at(policy_id, effective, known_at=None, path=None):
    effective, cutoff = effective_date(effective), recorded_cutoff(known_at)
    for interval in policy_intervals(policy_id, path=path):
        if (interval["technical_valid_from"] <= cutoff
                and (interval["technical_valid_to"] is None or cutoff < interval["technical_valid_to"])
                and interval["business_valid_from"] <= effective
                and (interval["business_valid_to"] is None or effective < interval["business_valid_to"])):
            result = dict(interval["snapshot"], **{key: value for key, value in interval.items()
                                                   if key != "snapshot"})
            if "calculation_id" in result and "quote" not in result:
                with open_store(path) as db:
                    calculation = calculations.by_id(db, result["calculation_id"])
                result.update(inputs=calculation["inputs"], quote=calculation["quote"])
            if result.get("policy_calculation_id"):
                with open_store(path) as db:
                    row = db.execute("SELECT * FROM policy_premium_calculations WHERE id = ?",
                                     (result["policy_calculation_id"],)).fetchone()
                    calculation = calculations.unpack(row)
                result.update(inputs=calculation["inputs"], quote=calculation["quote"])
            if all("risk_" + field in result for field in endorsements.RISK):
                result["pricing_inputs"] = result.get("inputs")
                result["inputs"] = {field: result["risk_" + field] for field in endorsements.RISK}
            if not result.get("customer_id"):
                with open_store(path) as db:
                    assignment = db.execute("""
                        SELECT c.customer_id FROM customer_assignments c
                        JOIN issued_policies p ON p.application_id = c.application_id
                        WHERE p.id = ? AND c.technical_valid_from <= ?
                          AND c.business_valid_from <= ?
                        ORDER BY c.technical_valid_from DESC, c.id DESC LIMIT 1
                    """, (policy_id, cutoff, effective)).fetchone()
                if assignment:
                    result["customer_id"] = assignment["customer_id"]
            return result
    return None


def list_policies(customer_id=None, effective=None, path=None):
    effective = effective_date(effective) if effective is not None else clock.utc_now()[:10]
    with open_store(path) as db:
        params = ()
        condition = ""
        if customer_id is not None:
            if not isinstance(customer_id, str) or not db.execute(
                "SELECT 1 FROM customers WHERE id = ?", (customer_id,)
            ).fetchone():
                raise ValueError("Kunde nicht gefunden.")
            members = identity.members(db, customer_id)
            condition = f"WHERE p.customer_id IN ({','.join('?' for _ in members)})"
            params = tuple(members)
        rows = db.execute(f"""
            SELECT p.id, p.customer_id, v.effective_at, v.snapshot FROM issued_policies p
            JOIN policy_versions v ON v.policy_id = p.id AND v.change_key = 'issue'
            {condition} ORDER BY v.effective_at DESC, p.id
        """, params).fetchall()
        names, roots, result = {}, {}, []
        for row in rows:
            if row["customer_id"]:
                cid = row["customer_id"]
                if cid not in roots:
                    roots[cid] = identity.canonical(db, cid)
                root = roots[cid]
                if root not in names:
                    names[root] = identity.version_at(db, root)
            issue = json.loads(row["snapshot"])
            start, end = row["effective_at"], issue.get("effective_until")
            query_day = max(effective, start)
            if end and query_day >= end:
                query_day = (date.fromisoformat(end) - timedelta(days=1)).isoformat()
            interval = db.execute("""
                SELECT i.business_valid_from, i.business_valid_to, v.snapshot
                FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
                WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from <= ?
                  AND (i.business_valid_to IS NULL OR ? < i.business_valid_to)
            """, (row["id"], query_day, query_day)).fetchone()
            if not interval:
                continue
            stand = json.loads(interval["snapshot"])
            if stand.get("policy_calculation_id"):
                calculation = calculations.unpack(db.execute(
                    "SELECT * FROM policy_premium_calculations WHERE id = ?", (stand["policy_calculation_id"],)
                ).fetchone())
            elif "calculation_id" in stand:
                calculation = calculations.by_id(db, stand["calculation_id"])
            else:
                calculation = {"quote": stand.get("quote"), "inputs": stand.get("inputs")}
            inputs = ({f: stand["risk_" + f] for f in endorsements.RISK}
                      if all("risk_" + f in stand for f in endorsements.RISK) else calculation["inputs"])
            status = stand["status"]
            if status == "active":
                status = "scheduled" if effective < start else ("ended" if end and effective >= end else "active")
            root = roots.get(row["customer_id"])
            customer = names.get(root) or {}
            result.append({"id": row["id"], "customer_id": root or row["customer_id"],
                           "customer_name": " ".join(customer.get(f, "") for f in ("first_name", "last_name")).strip(),
                           "effective_at": start, "effective_until": end, "status": status,
                           "quote": calculation["quote"], "inputs": inputs,
                           "business_valid_from": interval["business_valid_from"],
                           "business_valid_to": interval["business_valid_to"]})
    return result


def policy_history(policy_id, path=None):
    with open_store(path) as db:
        return [dict(json.loads(row["snapshot"]), version_id=row["id"], change_key=row["change_key"],
                     operation=row["operation"])
                for row in db.execute(
                    "SELECT * FROM policy_versions WHERE policy_id = ? ORDER BY recorded_at, id", (policy_id,)
                )]


def owns_policy(customer_id, policy_id, path=None):
    """Gehört die Police zu diesem Kunden oder einem mit ihm zusammengeführten Datensatz?"""
    with open_store(path) as db:
        row = db.execute("SELECT customer_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()
        return bool(row and row["customer_id"]
                    and identity.canonical(db, row["customer_id"]) == identity.canonical(db, customer_id))
