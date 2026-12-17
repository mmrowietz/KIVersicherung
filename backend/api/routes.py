"""HTTP-Routen der Demo-API."""

import json

from ..modules.registry import MODULES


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
    _send_json(handler, 404, {"error": "API-Route nicht gefunden"})
    return True
