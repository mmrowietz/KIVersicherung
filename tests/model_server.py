"""Nachgestellter Modellserver mit OpenAI-kompatibler Schnittstelle. ``reply`` erhält die Anfrage und liefert die Antwort des Modells."""
import json
import os
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from backend.database import ai_store

NAME, VERSION = "testmodell", "Q4 abc123"
LABEL = f"{NAME} · {VERSION}"


class FakeModel:
    """Merkt sich alle Anfragen. ``status`` und ``finish`` stellen Störungen nach."""
    def __init__(self, reply=None, assigned=True):
        self.assigned = assigned  # Ob der Server den arbeitenden Anwendungen schon zugeordnet ist
        self.reply, self.requests, self.headers, self.status, self.finish, self.names, self.raw = reply, [], [], 200, "stop", [NAME], None


def data(body):
    """Unterlagen einer Anfrage."""
    return json.loads(body["messages"][1]["content"])


def switch_on(switch):
    """Schalter des Modellzugangs, nur im Ordner des Tests. Ohne eigenen Ordner bleibt der Bestand unberührt."""
    if os.environ.get("KIV_DATA_DIR") and not ai_store.enabled(switch):
        ai_store.set_switch(switch, True, "Test", "test", "2026-01-01T00:00:00+00:00")


def assign(path="rented", model=LABEL, applications=("legal-interpretation", "legal-review")):
    """Ordnet das Modell ohne Prüfung zu, nur im Ordner des Tests."""
    if os.environ.get("KIV_DATA_DIR"):
        for application in applications:
            if ai_store.assignments()[application] != (path, model):
                ai_store.assign(application, path, model, "Test", "test", "2026-01-01T00:00:00+00:00")


@contextmanager
def serve(model, **settings):
    """Startet den Server und stellt ihn in der Umgebung ein."""
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, content):
            self.send_response(status)
            if status == 302:
                self.send_header("Location", "http://example.invalid/")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            self._send(200, json.dumps({"data": [{"id": name} for name in model.names]}).encode())

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            model.requests.append(body)
            model.headers.append(dict(self.headers))
            if model.status != 200:
                return self._send(model.status, b"{}")
            answer = model.reply(body)
            text = answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
            self._send(200, model.raw or json.dumps({"choices": [{"message": {"content": text}, "finish_reason": model.finish}],
                                                     "usage": {"prompt_tokens": 100, "completion_tokens": 20}}).encode())

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    values = {"KIV_MODEL_URL": f"http://127.0.0.1:{server.server_port}/v1", "KIV_MODEL_NAME": NAME, "KIV_MODEL_VERSION": VERSION, "KIV_MODEL_KEY": "", "KIV_MODEL_LOCATION": ""} | settings
    try:
        with patch.dict("os.environ", values):
            switch_on("own")
            if model.assigned:
                assign(values["KIV_MODEL_LOCATION"] or "rented", f"{values['KIV_MODEL_NAME']} · {values['KIV_MODEL_VERSION']}")
            yield model
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
