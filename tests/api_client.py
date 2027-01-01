"""Aufruf der HTTP-Schicht ohne Server, mit angemeldetem Konto je Bereich."""
import io
import json
import threading
from unittest.mock import patch

from backend.api import routes
from backend.processes.policy_issuance import service as issuance

USERS = {area: {"username": area, "roles": [area], "customer_id": None}
         for area in ("customer", "internal", "technical")}

_replaced = threading.Lock()


class Handler:
    def __init__(self, path, body=None, headers=None):
        self.path = path
        raw = json.dumps(body).encode() if body is not None else b""
        self.headers = {"Host": "127.0.0.1:8000", "Content-Type": "application/json",
                        "Content-Length": str(len(raw)), **(headers or {})}
        self.rfile = io.BytesIO(raw)
        self.wfile = io.BytesIO()
        self.status = None
        self.sent = []

    def send_response(self, status):
        self.status = status

    def send_header(self, name, value):
        self.sent.append((name, value))

    def end_headers(self):
        pass

    def json(self):
        return json.loads(self.wfile.getvalue())


def request(url, body=None, user=None, headers=None):
    """Ohne ``user`` gilt die echte Anmeldung anhand des Cookies. Mit ``user`` steht ein festes Cookie für seine Sitzung.

    Mit ``user`` nie aus mehreren Threads aufrufen: Überschneiden sich die Aufrufe, bliebe die ersetzte Anmeldung für alle späteren Tests stehen.
    """
    if user is not None:
        headers = {"Cookie": f"{routes.COOKIE}=sitzung-{user['username']}", **(headers or {})}
    handler = Handler(url, body, headers)
    dispatch = routes.handle_api_request if body is None else routes.handle_api_post
    if user is None:
        dispatch(handler)
    else:
        if not _replaced.acquire(blocking=False):
            raise RuntimeError("request mit user läuft schon in einem anderen Thread.")
        try:
            with patch.object(routes.auth, "session_user", lambda token: user):
                dispatch(handler)
        finally:
            _replaced.release()
    return handler


def agree(documents):
    """Bestätigt Erhalt der Unterlagen und stimmt einem frühen Beginn zu."""
    return {"information": documents["reference"], "received": True, "early_start": documents["early_start"]}


def consents(inputs, start, **more):
    """Lässt sich die Unterlagen anzeigen und stimmt zu, wie es der öffentliche Antrag verlangt."""
    return agree(issuance.information({"inputs": inputs, "effective_at": start, **more}, "public"))
