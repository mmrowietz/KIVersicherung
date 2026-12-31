"""Nachgestellter Modellserver mit OpenAI-kompatibler Schnittstelle. ``reply`` erhält die Anfrage und liefert die Antwort des Modells."""
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

NAME, VERSION = "testmodell", "Q4 abc123"
LABEL = f"{NAME} · {VERSION}"


class FakeModel:
    """Merkt sich alle Anfragen. ``status`` und ``finish`` stellen Störungen nach."""
    def __init__(self, reply=None):
        self.reply, self.requests, self.headers, self.status, self.finish, self.names, self.raw = reply, [], [], 200, "stop", [NAME], None


def data(body):
    """Unterlagen einer Anfrage."""
    return json.loads(body["messages"][1]["content"])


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
            yield model
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
