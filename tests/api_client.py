"""Aufruf der HTTP-Schicht ohne Server, mit angemeldetem Konto je Bereich."""
import io
import json
from unittest.mock import patch

from backend.api import routes

USERS = {area: {"username": area, "roles": [area], "customer_id": None}
         for area in ("customer", "internal", "technical")}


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
    """Ohne ``user`` gilt die echte Anmeldung anhand des Cookies."""
    handler = Handler(url, body, headers)
    dispatch = routes.handle_api_request if body is None else routes.handle_api_post
    if user is None:
        dispatch(handler)
    else:
        with patch.object(routes.auth, "session_user", lambda token: user):
            dispatch(handler)
    return handler
