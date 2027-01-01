"""Gemeinsamer Aufbau der Tests zur Post: nachgestelltes Modell auf einem eigenen Server und die Anmeldungen."""
from unittest.mock import patch

from api_client import request
from model_server import FakeModel, assign, measured, serve
from backend.jobs import readings

ANNA = {"username": "anna", "roles": ["internal"], "customer_id": None}
APPLICATIONS = tuple(readings.TASKS)


class ReadingModel:
    """Mixin: Ein gemessenes und freigegebenes Modell liest die Post, der Hintergrundlauf beginnt nur im Test."""
    def start_model(self, reply=None):
        self.model = FakeModel(reply, assigned=False)
        server = serve(self.model, KIV_MODEL_LOCATION="own")
        server.__enter__()
        self.addCleanup(server.__exit__, None, None, None)
        measured(path="own", applications=APPLICATIONS)
        assign("own", applications=APPLICATIONS)
        wake = patch.object(readings._WAKE, "set")
        wake.start()
        self.addCleanup(wake.stop)

    def post(self, path, body=None, user=ANNA):
        return request("/api/internal/" + path, {} if body is None else body, user)

    def refused(self, answer, reason):
        self.assertEqual(answer.status, 400, answer.json())
        self.assertIn(reason, answer.json()["error"])
