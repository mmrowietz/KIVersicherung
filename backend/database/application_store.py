"""Anträge, Identitätsklärung, Policierung und Widerruf."""
import json
from datetime import date
from uuid import uuid4

from . import application_calculations as calculations
from . import clock, events, offer_store, projections, settlement
from .clock import effective_date
from .store import encode, open_store
from ..modules.billing import installments
from ..modules.billing import service as billing
from ..modules.customers import identity
from ..modules.customers.privacy import erasure_journal, measures
from ..modules.customers import repository as customers
from ..modules.customers.service import FIELDS, birth_dates_conflict, normalize
from ..modules.documents import service as documents
from ..modules.policies.limits import rule_for
from ..modules.products.catalog import product_version
from .rules_store import _decision, _termination_request, _assess, _application, _reference_calculation


def _require_data(db, application_id):
    if erasure_journal.application_erased(db, application_id):
        raise ValueError("Die Angaben zur Person in diesem Antrag wurden gelöscht.")


def termination_history(application_id, path=None):
    with open_store(path) as db:
        if not db.execute("SELECT 1 FROM applications WHERE id = ?", (application_id,)).fetchone():
            raise ValueError("Antrag nicht gefunden.")
        return [dict(row) for row in db.execute("""
            SELECT * FROM termination_requests WHERE application_id = ? ORDER BY recorded_at, rowid
        """, (application_id,))]


def submit(inputs, quote, start, path=None, *, customer=None, end=None, policy_reference=None,
           payment_frequency="yearly", offer_id=None):
    if policy_reference is not None:
        raise ValueError("Eine Policenreferenz kann im Neuantrag nicht vorgegeben werden.")
    start = effective_date(start)
    end = effective_date(end) if end is not None else None
    if end is not None and end <= start:
        raise ValueError("Das fachliche Ende muss nach dem Beginn liegen.")
    if isinstance(customer, dict):
        customer = dict(customer, birth_date=inputs.get("birth_date"))
    customer = normalize(customer)
    if customer["postal_code"] != inputs["postal_code"]:
        raise ValueError("Tarif-PLZ und Anschrift müssen übereinstimmen.")
    product_version(quote["product"], quote["version"]).payment_plan_rules.surcharge(payment_frequency)
    rule = rule_for(quote["product"], quote["version"])
    application = {"id": str(uuid4()), "recorded_at": clock.utc_now(), "effective_at": start,
                   "inputs": inputs, "quote": quote, "payment_frequency": payment_frequency}
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""
            INSERT INTO applications
            (id, recorded_at, effective_at, effective_until, customer_id, line_id, business_valid_to,
             payment_frequency)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (application["id"], application["recorded_at"], start, end, None, rule["line"], end, payment_frequency))
        if offer_id is not None:
            offer_store.accept(db, offer_id, application["id"], application["recorded_at"])
        calculation_id = calculations.insert(db, application["id"], application["recorded_at"], start, inputs, quote, end)
        matches = identity.candidates(db, customer)
        identity.record_request(db, application["id"], customer, start, application["recorded_at"], matches)
        _decision(db, application["id"], start, end, rule, "submitted", "Antrag wurde eingereicht.")
        exact = [cid for cid, kind in matches.items() if kind == "exact"]
        if not matches:
            customer_id = customers.create_customer(db, customer, min(start, clock.utc_now()[:10]))
            identity.record_decision(db, application["id"], customer_id, "new", "Kein passender Kunde gefunden.", start)
        elif len(exact) == 1 and not any(kind == "historical" for kind in matches.values()):
            customer_id = exact[0]
            identity.record_decision(db, application["id"], customer_id, "automatic_existing",
                                     "Eindeutiger aktueller Volltreffer.", start)
        else:
            customer_id = None
        if customer_id:
            outcome, reason = _complete_identity(db, application["id"], customer_id, start, end, inputs, quote, rule)
        else:
            outcome, reason = "identity_review", "Mögliche bestehende Kunden müssen bestätigt werden."
            _decision(db, application["id"], start, end, rule, outcome, reason)
    application.update(calculation_id=calculation_id, customer_id=customer_id, customer=customer, line_id=rule["line"],
                       effective_until=end, status=outcome, reason=reason)
    return application


def _complete_identity(db, application_id, customer_id, start, end, inputs, quote, rule):
    identity.adopt_birth_date(db, customer_id, inputs.get("birth_date"))
    db.execute("UPDATE applications SET customer_id = ?, line_id = ? WHERE id = ?",
               (customer_id, rule["line"], application_id))
    db.execute("""
        INSERT INTO customer_assignments
        (application_id, customer_id, recorded_at, effective_at, business_valid_to) VALUES (?, ?, ?, ?, ?)
    """, (application_id, customer_id, clock.utc_now(), start, end))
    rule, outcome, reason, details = _assess(db, customer_id, quote, inputs, start, end)
    _decision(db, application_id, start, end, rule, outcome, reason, details)
    return outcome, reason


def resolve_identity(application_id, customer_id, create_new, path=None):
    if type(create_new) is not bool or bool(customer_id) == create_new:
        raise ValueError("Bestehenden Kunden wählen oder Neuanlage bestätigen.")
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
        last = db.execute("SELECT outcome FROM application_decisions WHERE application_id = ? ORDER BY id DESC LIMIT 1",
                          (application_id,)).fetchone()
        if not row or not last or last["outcome"] != "identity_review" or row["customer_id"]:
            raise ValueError("Der Antrag wartet auf keine Identitätsentscheidung.")
        _require_data(db, application_id)
        details = identity.request_details(db, application_id)
        if create_new:
            if any(c["match_kind"] in ("exact", "historical") for c in details["candidates"]):
                raise ValueError("Für diese Merkmale besteht bereits ein vollständiger Treffer. Bitte Zuordnung klären.")
            customer_id = customers.create_customer(db, details["submitted"], min(row["effective_at"], clock.utc_now()[:10]))
        else:
            if not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
                raise ValueError("Kunde nicht gefunden.")
        identity.record_decision(db, application_id, customer_id, "manual_new" if create_new else "manual_existing",
                                 "Interne Prüfung bestätigt Neuanlage." if create_new else
                                 "Interne Prüfung bestätigt bestehenden Kunden.", row["effective_at"])
        app = _application(row, db)
        rule = rule_for(app["quote"]["product"], app["quote"]["version"])
        outcome, message = _complete_identity(db, application_id, customer_id, row["effective_at"],
                                              row["effective_until"], app["inputs"], app["quote"], rule)
    return {"customer_id": customer_id, "status": outcome, "reason": message}


def resolve_identity_choice(application_id, candidate_index=None, create_new=False, path=None):
    if type(create_new) is not bool or (create_new and candidate_index is not None):
        raise ValueError("Eine gültige interne Zuordnung wird benötigt.")
    if create_new:
        return resolve_identity(application_id, None, True, path)
    if type(candidate_index) is not int or candidate_index < 0:
        raise ValueError("Bitte einen vorgeschlagenen Kunden auswählen.")
    candidates = identity_details(application_id, path)["candidates"]
    candidate = next((c for c in candidates if c["candidate_index"] == candidate_index), None)
    if candidate is None:
        raise ValueError("Der vorgeschlagene Kunde wurde nicht gefunden.")
    return resolve_identity(application_id, candidate["customer_id"], False, path)


def identity_details(application_id, path=None):
    with open_store(path) as db:
        return identity.request_details(db, application_id)


def list_applications(path=None):
    with open_store(path) as db:
        rows = db.execute("""
            SELECT a.*, p.id AS policy_id, d.outcome, d.reason,
                   c.first_name, c.last_name, c.street, c.house_number, c.postal_code, c.city, c.email
            FROM applications a
            LEFT JOIN issued_policies p ON p.application_id = a.id
            LEFT JOIN customers c ON c.id = a.customer_id
            LEFT JOIN application_decisions d ON d.id = (
                SELECT id FROM application_decisions WHERE application_id = a.id ORDER BY id DESC LIMIT 1
            )
            ORDER BY a.recorded_at DESC, a.id
        """).fetchall()
        fields = ("first_name", "last_name", "street", "house_number", "postal_code", "city", "email")
        return [dict(_application(row, db), policy_id=row["policy_id"],
                     customer=(identity.version_at(db, identity.canonical(db, row["customer_id"]))
                               or {key: row[key] for key in fields}) if row["customer_id"] else None,
                     status="revoked" if row["outcome"] == "revoked" else ("issued" if row["policy_id"] else ("accepted" if row["outcome"] == "eligible" else row["outcome"] or "legacy")),
                     reason=row["reason"]) for row in rows]


def decision_history(application_id, path=None):
    with open_store(path) as db:
        if not db.execute("SELECT 1 FROM applications WHERE id = ?", (application_id,)).fetchone():
            raise ValueError("Antrag nicht gefunden.")
        rows = db.execute("""
            SELECT * FROM application_decisions WHERE application_id = ? ORDER BY id
        """, (application_id,)).fetchall()
    return [dict(row, details=json.loads(row["details"]) if row["details"] else None) for row in rows]


def calculation_history(application_id, path=None):
    with open_store(path) as db:
        if not db.execute("SELECT 1 FROM applications WHERE id = ?", (application_id,)).fetchone():
            raise ValueError("Antrag nicht gefunden.")
        return calculations.history(db, application_id)


def revoke_application(application_id, reason, path=None):
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        app = db.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
        if not app:
            raise ValueError("Antrag nicht gefunden.")
        data = _application(app, db)
        quote = data["quote"]
        product = product_version(quote["product"], quote["version"])
        terms, catalog = product.termination_terms, product.termination_reasons
        selected = catalog.resolve("withdrawal", reason)
        recorded = clock.utc_now()
        deadline = terms.withdrawal_deadline(app["recorded_at"])
        policy = db.execute("SELECT id FROM issued_policies WHERE application_id = ?", (application_id,)).fetchone()
        last = db.execute("""
            SELECT outcome FROM application_decisions WHERE application_id = ? ORDER BY id DESC LIMIT 1
        """, (application_id,)).fetchone()
        if last and last["outcome"] in ("revoked", "rejected"):
            outcome, message = "rejected", "Der Antrag ist bereits widerrufen oder abgelehnt."
        elif date.fromisoformat(recorded[:10]) > deadline:
            outcome, message = "rejected", "Die produktbezogene Widerrufsfrist ist abgelaufen."
        else:
            outcome, message = "accepted", "Der Antragswiderruf liegt innerhalb der Produktfrist."
        request_id = _termination_request(db, application_id, policy["id"] if policy else None,
                                          "application_withdrawal", recorded, app["effective_at"], deadline,
                                          terms.version, outcome, message, selected, catalog)
        if outcome == "accepted":
            rule = rule_for(quote["product"], quote["version"])
            _decision(db, application_id, app["effective_at"], app["effective_until"], rule, "revoked",
                      "Neugeschäftsantrag widerrufen.", {"request_id": request_id, "ruleset": terms.version})
            if policy:
                policy_id = policy["id"]
                issue_row = db.execute("""
                    SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'
                    ORDER BY recorded_at DESC, id DESC LIMIT 1
                """, (policy_id,)).fetchone()
                latest = {}
                for row in db.execute("SELECT * FROM policy_versions WHERE policy_id = ? ORDER BY recorded_at, id",
                                      (policy_id,)):
                    latest[row["change_key"]] = row
                for key, row in latest.items():
                    if key != "issue" and row["operation"] == "upsert":
                        db.execute("""
                            INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, operation, change_code)
                            VALUES (?, ?, ?, ?, ?, 'withdraw', 'application_withdrawal')
                        """, (policy_id, key, recorded, row["effective_at"], row["snapshot"]))
                snapshot = dict(_reference_calculation(db, json.loads(issue_row["snapshot"])),
                                status="revoked", recorded_at=recorded, revocation_reason=selected.label,
                                revocation_reason_code=selected.code, reason_catalog_version=catalog.version,
                                termination_ruleset=terms.version)
                version_id = db.execute("""
                    INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, change_code)
                    VALUES (?, 'application_revocation', ?, ?, ?, 'application_withdrawal')
                """, (policy_id, recorded, issue_row["effective_at"], encode(snapshot))).lastrowid
                events.record(db, policy_id, version_id, snapshot, "PolicyApplicationRevoked", "regular", recorded)
                projections.refresh_intervals(db, policy_id)
                settlement.settle(db, policy_id, recorded)
        return {"request_id": request_id, "outcome": outcome, "reason": message,
                "deadline": str(deadline), "ruleset": terms.version}


def assign_legacy(application_id, customer, path=None, *, customer_id=None, reason=None):
    if not isinstance(customer, dict) or set(customer) - set(FIELDS):
        raise ValueError("Nicht vorgesehene Kundenangaben.")
    customer = normalize(customer)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
        if row is None:
            raise ValueError("Antrag nicht gefunden.")
        if row["customer_id"]:
            raise ValueError("Dem Antrag ist bereits ein Kunde zugeordnet.")
        if db.execute("SELECT 1 FROM identity_requests WHERE application_id = ?", (application_id,)).fetchone():
            raise ValueError("Bitte die vorhandene Identitätsprüfung verwenden.")
        _require_data(db, application_id)
        app = _application(row, db)
        if customer["postal_code"] != app["inputs"]["postal_code"]:
            raise ValueError("Tarif-PLZ und Anschrift müssen übereinstimmen.")
        customer["birth_date"] = app["inputs"].get("birth_date")
        rule = rule_for(app["quote"]["product"], app["quote"]["version"])
        matches = identity.candidates(db, customer)
        if customer_id:
            if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
                raise ValueError("Eine Begründung wird benötigt.")
            if not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
                raise ValueError("Kunde nicht gefunden.")
            customer_id = identity.canonical(db, customer_id)
        else:
            customer_id = customers.get_or_create(db, customer, min(app["effective_at"], clock.utc_now()[:10]))
        identity.adopt_birth_date(db, customer_id, app["inputs"].get("birth_date"))
        rule, outcome, reason, details = _assess(db, customer_id, app["quote"], app["inputs"],
                                                app["effective_at"], app["effective_until"])
        db.execute("UPDATE applications SET customer_id = ?, line_id = ? WHERE id = ?",
                   (customer_id, rule["line"], application_id))
        db.execute("""
            INSERT INTO customer_assignments
            (application_id, customer_id, recorded_at, effective_at, business_valid_to) VALUES (?, ?, ?, ?, ?)
        """, (application_id, customer_id, clock.utc_now(), app["effective_at"], app["effective_until"]))
        identity.record_request(db, application_id, customer, app["effective_at"], clock.utc_now(), matches)
        identity.record_decision(db, application_id, customer_id, "legacy_assignment",
                                 reason.strip() if reason else "Altzuordnung durch Bearbeitung bestätigt.", app["effective_at"])
        _decision(db, application_id, app["effective_at"], app["effective_until"], rule, outcome, reason, details)
    return {"customer_id": customer_id, "status": outcome, "reason": reason}


def issue(application_id, path=None):
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
        if row is None:
            raise ValueError("Antrag nicht gefunden.")
        if db.execute("SELECT 1 FROM issued_policies WHERE application_id = ?", (application_id,)).fetchone():
            raise ValueError("Für diesen Antrag wurde bereits eine Police erstellt.")
        _require_data(db, application_id)
        application = _application(row, db)
        if not application["customer_id"] or not application["line_id"]:
            raise ValueError("Die Kundenidentität muss zuerst geklärt werden.")
        measures.require_open(db, application["customer_id"])
        decision = db.execute("""
            SELECT outcome FROM application_decisions WHERE application_id = ? ORDER BY id DESC LIMIT 1
        """, (application_id,)).fetchone()
        if decision and decision["outcome"] in ("rejected", "revoked"):
            raise ValueError("Der Antrag wurde abgelehnt oder widerrufen.")
        rule, outcome, reason, details = _assess(db, application["customer_id"], application["quote"],
                                                application["inputs"], application["effective_at"],
                                                application["effective_until"])
        if outcome == "rejected":
            _decision(db, application_id, application["effective_at"], application["effective_until"],
                      rule, outcome, reason, details)
            db.commit()
            raise ValueError(reason)
        current = identity.version_at(db, identity.canonical(db, application["customer_id"]))
        if current and birth_dates_conflict(current["birth_date"], application["inputs"].get("birth_date")):
            raise ValueError("Das Geburtsdatum wurde seit dem Antrag berichtigt. Bitte einen neuen Antrag erfassen.")
        policy_id, recorded = str(uuid4()), clock.utc_now()
        db.execute("""
            INSERT INTO issued_policies
            (id, application_id, customer_id, technical_valid_from, business_valid_from, business_valid_to)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (policy_id, application_id, application["customer_id"], recorded,
              application["effective_at"], application["effective_until"]))
        snapshot = {"policy_id": policy_id, "application_id": application_id, "status": "active",
                    "customer_id": application["customer_id"], "effective_until": application["effective_until"],
                    "effective_at": application["effective_at"], "recorded_at": recorded,
                    "calculation_id": application["calculation_id"]}
        product = product_version(application["quote"]["product"], application["quote"]["version"])
        renewal = product.renewal_rules if application["effective_until"] else None
        if renewal:
            snapshot["renewal_ruleset"] = renewal.version
        version_id = db.execute(
            "INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, change_code) "
            "VALUES (?, ?, ?, ?, ?, 'contract_issue')",
            (policy_id, "issue", recorded, snapshot["effective_at"], encode(snapshot)),
        ).lastrowid
        events.record(db, policy_id, version_id, snapshot, "PolicyIssued", "regular", recorded)
        projections.refresh_intervals(db, policy_id)
        _decision(db, application_id, application["effective_at"], application["effective_until"],
                  rule, "issued", "Police wurde dem Kunden zugeordnet und erstellt.", details)
        holder = dict(identity.version_at(db, application["customer_id"], max(application["effective_at"], recorded[:10])),
                      id=application["customer_id"])
        installments.agree(db, policy_id, row["payment_frequency"], product.payment_plan_rules,
                           application["effective_at"], "application", recorded)
        invoice = billing.create_premium_invoice(db, snapshot, application["quote"], recorded)
        documents.create_policy_document(db, snapshot, application["quote"], holder, recorded)
        documents.create_invoice_document(db, invoice, holder)
        return dict(snapshot, version_id=version_id, inputs=application["inputs"], quote=application["quote"])
