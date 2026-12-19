"""HTTP-Routen der Demo-API."""

import json
import sqlite3

from ..modules.registry import MODULES
from ..modules.products.demo_tariff import calculate_demo
from ..database.calculation_history import record_calculation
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
    path = handler.path.split("?", 1)[0]
    if path == "/api/modules":
        _send_json(handler, 200, {"modules": MODULES})
        return True
    if path == "/api/health":
        _send_json(handler, 200, {"status": "ok", "service": "KIVersicherung"})
        return True
    if path == "/api/processes":
        _send_json(handler, 200, {"processes": process_catalog()})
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
    path = handler.path.split("?", 1)[0]
    if path not in ("/api/law-compliance-reporting/assessments", "/api/products/demo/premium"):
        _send_json(handler, 404, {"error": "API-Route nicht gefunden"})
        return
    try:
        length = int(handler.headers.get("Content-Length", "0"))
        if not 0 < length <= 16384:
            raise ValueError("Die Anfrage muss zwischen 1 und 16384 Bytes groß sein.")
        payload = json.loads(handler.rfile.read(length).decode("utf-8"))
        report = calculate_demo(payload) if path == "/api/products/demo/premium" else assess(payload)
        if path == "/api/products/demo/premium":
            report["calculation_id"] = record_calculation(payload, report)
    except (ValueError, UnicodeDecodeError) as error:
        _send_json(handler, 400, {"error": str(error)})
        return
    except (sqlite3.Error, OSError):
        _send_json(handler, 503, {"error": "Die Berechnungshistorie konnte nicht gespeichert werden."})
        return
    _send_json(handler, 200, report)
