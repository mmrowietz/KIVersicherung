"""HTTP-Routen der Demo-API."""

import json
import sqlite3
from urllib.parse import parse_qs, unquote, urlsplit

from ..modules.catalog import module_catalog
from ..modules.products.demo_tariff import calculate_demo
from ..modules.products.catalog import calculate_version, new_business_version, version_rules
from ..modules.products.presentation import product_catalog, product_details
from ..database.calculation_history import record_calculation
from ..database import applications
from ..database import explorer
from ..database.specifications.catalog import specification_catalog
from .channels import channel_path
from ..modules.customers import repository as customer_repository
from ..processes.policy_issuance import service as issuance
from ..automation.store import history
from ..processes.catalog import process_catalog
from ..modules.law_compliance_reporting.assessment import RULES, RULESET_ID, assess


def _send_json(handler, status, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def handle_api_request(handler):
    url = urlsplit(handler.path)
    path = channel_path(url.path, "GET")
    if path in ("/api/product-catalog", "/api/public-product-catalog"):
        _send_json(handler, 200, {"lines": product_catalog(public=path == "/api/public-product-catalog")})
        return True
    if path.startswith("/api/product-catalog/"):
        parts = path.strip("/").split("/")
        try:
            if len(parts) != 5:
                raise ValueError("Sparte, Produkt und Version werden benötigt.")
            _send_json(handler, 200, {"product": product_details(*parts[2:])})
        except ValueError as error:
            _send_json(handler, 404, {"error": str(error)})
        return True
    if path == "/api/policies":
        try:
            query = parse_qs(url.query)
            _send_json(handler, 200, {"policies": applications.list_policies(
                query.get("customer_id", [None])[0], query.get("effective_at", [None])[0])})
        except ValueError as error:
            _send_json(handler, 400, {"error": str(error)})
        except (sqlite3.Error, OSError):
            _send_json(handler, 503, {"error": "Policen konnten nicht geladen werden."})
        return True
    if path == "/api/products/versions":
        _send_json(handler, 200, {"versions": version_rules()})
        return True
    parts = path.strip("/").split("/")
    if len(parts) == 4 and parts[:2] == ["api", "applications"] and parts[3] in ("decisions", "calculations", "terminations"):
        try:
            result = {"decisions": applications.decision_history, "calculations": applications.calculation_history,
                      "terminations": applications.termination_history}[parts[3]](parts[2])
            _send_json(handler, 200, {parts[3]: result})
        except ValueError as error:
            _send_json(handler, 400, {"error": str(error)})
        except (sqlite3.Error, OSError):
            _send_json(handler, 503, {"error": "Prüfhistorie konnte nicht geladen werden."})
        return True
    if path == "/api/customers":
        try:
            with applications.open_store() as db:
                _send_json(handler, 200, {"customers": customer_repository.list_customers(db)})
        except (sqlite3.Error, OSError):
            _send_json(handler, 503, {"error": "Kundendaten konnten nicht geladen werden."})
        return True
    if path == "/api/customers/merges":
        try:
            _send_json(handler, 200, {"merges": applications.merge_history()})
        except (sqlite3.Error, OSError):
            _send_json(handler, 503, {"error": "Zusammenführungen konnten nicht geladen werden."})
        return True
    parts = path.strip("/").split("/")
    if len(parts) == 4 and parts[:2] == ["api", "customers"] and parts[3] == "versions":
        try:
            query = parse_qs(url.query)
            _send_json(handler, 200, applications.customer_versions(
                parts[2], query.get("effective_at", [None])[0], query.get("known_at", [None])[0]))
        except ValueError as error:
            _send_json(handler, 400, {"error": str(error)})
        except (sqlite3.Error, OSError):
            _send_json(handler, 503, {"error": "Kundenhistorie konnte nicht geladen werden."})
        return True
    if len(parts) == 4 and parts[:2] == ["api", "applications"] and parts[3] == "identity":
        try:
            _send_json(handler, 200, applications.identity_details(parts[2]))
        except ValueError as error:
            _send_json(handler, 400, {"error": str(error)})
        except (sqlite3.Error, OSError):
            _send_json(handler, 503, {"error": "Identitätsprüfung konnte nicht geladen werden."})
        return True
    if path == "/api/database" or path.startswith("/api/database/"):
        try:
            parts = [unquote(part) for part in path.strip("/").split("/")]
            if len(parts) == 2:
                result = {"databases": explorer.catalog()}
            elif len(parts) == 4 and parts[3] == "tables":
                result = {"tables": explorer.tables(parts[2])}
            elif len(parts) == 5 and parts[3] == "tables":
                query = parse_qs(url.query)
                result = explorer.records(parts[2], parts[4],
                                          int(query.get("page", ["1"])[0]),
                                          int(query.get("size", ["25"])[0]),
                                          query.get("q", [""])[0])
            else:
                _send_json(handler, 404, {"error": "API-Route nicht gefunden"})
                return True
            _send_json(handler, 200, result)
        except ValueError as error:
            _send_json(handler, 400, {"error": str(error)})
        except (sqlite3.Error, OSError):
            _send_json(handler, 503, {"error": "Datenbank konnte nicht gelesen werden."})
        return True
    if path == "/api/applications" or path.startswith("/api/policies/"):
        try:
            if path == "/api/applications":
                result = {"applications": applications.list_applications()}
            else:
                parts = path.strip("/").split("/")
                if len(parts) != 4 or parts[3] not in ("history", "intervals", "at", "changes"):
                    _send_json(handler, 404, {"error": "API-Route nicht gefunden"})
                    return True
                versions = applications.policy_history(parts[2])
                if not versions:
                    _send_json(handler, 404, {"error": "Police nicht gefunden."})
                    return True
                if parts[3] == "history":
                    result = {"versions": versions}
                elif parts[3] == "intervals":
                    result = {"intervals": applications.policy_intervals(parts[2])}
                elif parts[3] == "changes":
                    result = applications.policy_changes(parts[2])
                else:
                    query = parse_qs(url.query)
                    result = {"policy": applications.policy_at(
                        parts[2], query.get("effective_at", [None])[0], query.get("known_at", [None])[0]
                    )}
            _send_json(handler, 200, result)
        except ValueError as error:
            _send_json(handler, 400, {"error": str(error)})
        except (sqlite3.Error, OSError):
            _send_json(handler, 503, {"error": "Vertragsdaten konnten nicht geladen werden."})
        return True
    if path == "/api/modules":
        _send_json(handler, 200, {"modules": module_catalog()})
        return True
    if path == "/api/health":
        _send_json(handler, 200, {"status": "ok", "service": "KIVersicherung"})
        return True
    if path == "/api/processes":
        _send_json(handler, 200, {"processes": process_catalog()})
        return True
    if path == "/api/database-specifications":
        _send_json(handler, 200, specification_catalog())
        return True
    if path == "/api/automation/history":
        try:
            _send_json(handler, 200, {"events": history()})
        except (sqlite3.Error, OSError):
            _send_json(handler, 503, {"error": "Historie konnte nicht geladen werden."})
        return True
    if path == "/api/law-compliance-reporting/rules":
        _send_json(handler, 200, {"ruleset": RULESET_ID, "rules": RULES, "example": True})
        return True
    _send_json(handler, 404, {"error": "API-Route nicht gefunden"})
    return True


def handle_api_post(handler):
    path = channel_path(handler.path.split("?", 1)[0], "POST")
    parts = path.strip("/").split("/")
    issue = len(parts) == 4 and parts[:2] == ["api", "applications"] and parts[3] == "issue"
    assign = len(parts) == 4 and parts[:2] == ["api", "applications"] and parts[3] == "customer"
    identity = len(parts) == 4 and parts[:2] == ["api", "applications"] and parts[3] == "identity"
    change = len(parts) == 4 and parts[:2] == ["api", "customers"] and parts[3] == "changes"
    merge = path == "/api/customers/merges"
    reverse = len(parts) == 5 and parts[:3] == ["api", "customers", "merges"] and parts[4] == "reverse"
    cancel = len(parts) == 4 and parts[:2] == ["api", "policies"] and parts[3] == "cancel"
    withdraw = len(parts) == 4 and parts[:2] == ["api", "policies"] and parts[3] == "withdraw-cancellation"
    endorsement = len(parts) == 4 and parts[:2] == ["api", "policies"] and parts[3] == "changes"
    revoke = len(parts) == 4 and parts[:2] == ["api", "applications"] and parts[3] == "revoke"
    if path not in ("/api/law-compliance-reporting/assessments", "/api/products/demo/premium", "/api/products/quote", "/api/applications") and not any((issue, assign, identity, change, merge, reverse, cancel, withdraw, endorsement, revoke)):
        _send_json(handler, 404, {"error": "API-Route nicht gefunden"})
        return
    try:
        length = int(handler.headers.get("Content-Length", "0"))
        if not 0 < length <= 16384:
            raise ValueError("Die Anfrage muss zwischen 1 und 16384 Bytes groß sein.")
        payload = json.loads(handler.rfile.read(length).decode("utf-8"))
        if path == "/api/applications":
            report = issuance.submit(payload)
        elif issue:
            report = applications.issue(parts[2])
        elif revoke:
            if not isinstance(payload, dict):
                raise ValueError("Ein Widerrufsobjekt wird benötigt.")
            report = applications.revoke_application(parts[2], payload.get("reason"))
        elif assign:
            if not isinstance(payload, dict):
                raise ValueError("Ein Kundenobjekt wird benötigt.")
            if set(payload) - {"customer"}:
                raise ValueError("Kunden-ID und Begründung werden bei der Zuordnung nicht vorgegeben.")
            report = applications.assign_legacy(parts[2], payload.get("customer"))
        elif identity:
            if not isinstance(payload, dict):
                raise ValueError("Eine Identitätsentscheidung wird benötigt.")
            if set(payload) - {"candidate_index", "create_new"}:
                raise ValueError("Bitte nur einen vorgeschlagenen Kandidaten oder die Neuanlage auswählen.")
            report = applications.resolve_identity_choice(parts[2], payload.get("candidate_index"),
                                                          payload.get("create_new", False))
        elif change:
            if not isinstance(payload, dict):
                raise ValueError("Eine Kundenänderung wird benötigt.")
            report = {"version_id": applications.change_customer(parts[2], payload.get("changes"),
                                                                 payload.get("effective_at"), payload.get("reason"))}
        elif merge:
            if not isinstance(payload, dict):
                raise ValueError("Eine Zusammenführung wird benötigt.")
            report = {"merge_id": applications.merge_customers(payload.get("source_id"), payload.get("target_id"),
                                                               payload.get("reason"))}
        elif reverse:
            if not isinstance(payload, dict):
                raise ValueError("Eine Rücknahme wird benötigt.")
            applications.reverse_merge(parts[3], payload.get("reason"))
            report = {"reversed": True}
        elif cancel:
            if not isinstance(payload, dict):
                raise ValueError("Ein Stornoobjekt wird benötigt.")
            report = applications.cancel(parts[2], payload.get("effective_at"), reason=payload.get("reason"))
        elif endorsement:
            if not isinstance(payload, dict):
                raise ValueError("Eine Vertragsänderung wird benötigt.")
            report = applications.change_policy(parts[2], payload.get("changes"), payload.get("effective_at"), payload.get("reason"))
        elif withdraw:
            report = applications.withdraw_cancellation(parts[2])
        elif path == "/api/products/quote":
            if not isinstance(payload, dict) or set(payload) != {"product", "version", "inputs"}:
                raise ValueError("Produkt, Version und Tarifeingaben werden benötigt.")
            new_business_version(payload["product"], payload["version"])
            _, report = calculate_version(payload["product"], payload["version"], payload["inputs"])
            report["calculation_id"] = record_calculation(payload["inputs"], report)
        elif path == "/api/products/demo/premium":
            report = calculate_demo(payload)
        else:
            report = assess(payload)
        if path == "/api/products/demo/premium":
            report["calculation_id"] = record_calculation(payload, report)
    except (ValueError, UnicodeDecodeError) as error:
        _send_json(handler, 400, {"error": str(error)})
        return
    except (sqlite3.Error, OSError):
        _send_json(handler, 503, {"error": "Die Daten konnten nicht gespeichert werden."})
        return
    _send_json(handler, 200, report)
