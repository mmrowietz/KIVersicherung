from demo_customers import DEMO_CUSTOMER
import io
import json
import tempfile
import unittest
from contextlib import ExitStack
from functools import partial
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from backend.api.routes import handle_api_post, handle_api_request
from backend.database import applications


class Handler:
    def __init__(self, path, body=None):
        self.path = path
        raw = json.dumps(body).encode() if body is not None else b""
        self.headers = {"Content-Length": str(len(raw))}
        self.rfile = io.BytesIO(raw)
        self.wfile = io.BytesIO()
        self.status = None

    def send_response(self, status):
        self.status = status

    def send_header(self, *args):
        pass

    def end_headers(self):
        pass


class ApplicationApiTests(unittest.TestCase):
    def test_database_specification_catalog(self):
        handler = Handler("/api/database-specifications")
        handle_api_request(handler)
        self.assertEqual(handler.status, 200)
        data = json.loads(handler.wfile.getvalue())
        self.assertTrue(any(w["id"] == "policy-issuance" for w in data["workflows"]))
        self.assertTrue(any(d["id"] == "policy_intervals" for d in data["datasets"]))

    def test_portfolio_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "demo.db"
            original = applications.open_store
            with patch.object(applications, "open_store", lambda *args, **kwargs: original(path)):
                def call(url, body=None, expected=200):
                    handler = Handler(url, body)
                    (handle_api_request if body is None else handle_api_post)(handler)
                    self.assertEqual(handler.status, expected)
                    return json.loads(handler.wfile.getvalue())

                app = call("/api/applications", {"inputs": {"postal_code": "10115", "age": 35,
                           "family": "Single", "children": 0}, "effective_at": "2027-01-01", "customer": DEMO_CUSTOMER})
                policy = call("/api/applications/" + app["id"] + "/issue", {})
                base = "/api/policies/" + policy["policy_id"]
                self.assertEqual(call("/api/policies?customer_id=" + app["customer_id"] + "&effective_at=2027-01-01")
                                 ["policies"][0]["id"], policy["policy_id"])
                call("/api/policies?customer_id=unbekannt", expected=400)
                call(base + "/changes", {"changes": {"family": "Couple"}, "effective_at": "2027-02-01", "reason": "Heirat"})
                self.assertEqual(call(base + "/changes")["evaluations"][0]["repriced"], 1)
                self.assertEqual(call(base + "/at?effective_at=2027-02-01")["policy"]["inputs"]["family"], "Couple")
                call(base + "/changes", {"changes": {"age": 12}, "effective_at": "2027-02-01", "reason": "Fehler"}, 400)
                call(base + "/cancel", {"effective_at": "2027-03-01", "reason": "customer_request"})
                result = call("/api/applications/" + app["id"] + "/revoke", {"reason": "customer_request"})
                self.assertEqual(result["outcome"], "accepted")
                self.assertEqual(len(call("/api/applications/" + app["id"] + "/terminations")["terminations"]), 2)
                self.assertEqual(call(base + "/at?effective_at=2027-03-02")["policy"]["status"], "revoked")
                review = call("/api/applications", {"inputs": {"postal_code": "10115", "age": 35,
                              "family": "Single", "children": 0}, "effective_at": "2027-01-01",
                              "customer": dict(DEMO_CUSTOMER, last_name="Neuername")})
                self.assertEqual(review["status"], "identity_review")
                identity_url = "/api/applications/" + review["id"] + "/identity"
                call(identity_url, {"customer_id": app["customer_id"], "reason": "Freitext"}, 400)
                candidate = call(identity_url)["candidates"][0]
                resolved = call(identity_url, {"candidate_index": candidate["candidate_index"], "create_new": False})
                self.assertEqual(resolved["customer_id"], app["customer_id"])

    def test_complete_local_flow(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            path = Path(directory) / "demo.db"
            for name in ("submit", "issue", "cancel", "list_applications", "policy_history", "policy_at", "policy_intervals", "withdraw_cancellation", "decision_history", "resolve_identity", "identity_details"):
                stack.enter_context(patch.object(applications, name, partial(getattr(applications, name), path=path)))

            def call(url, body=None, expected=200):
                handler = Handler(url, body)
                (handle_api_request if body is None else handle_api_post)(handler)
                self.assertEqual(handler.status, expected)
                return json.loads(handler.wfile.getvalue())

            app = call("/api/applications", {"inputs": {"postal_code": "10115", "age": 35,
                       "family": "Single", "children": 0}, "effective_at": "2027-01-01", "customer": DEMO_CUSTOMER})
            self.assertTrue(app["quote"]["contents"])
            self.assertTrue(call("/api/products/versions")["versions"])
            self.assertEqual(call("/api/applications/" + app["id"] + "/decisions")["decisions"][-1]["outcome"], "accepted")
            policy = call("/api/applications/" + app["id"] + "/issue", {})
            call("/api/applications/" + app["id"] + "/issue", {}, expected=400)
            base = "/api/policies/" + policy["policy_id"]
            call(base + "/cancel", {"effective_at": "2027-02-01", "reason": "customer_request"})
            query = urlencode({"effective_at": "2027-02-02", "known_at": policy["recorded_at"]})
            self.assertEqual(call(base + "/at?" + query)["policy"]["status"], "active")
            self.assertEqual(len(call(base + "/history")["versions"]), 2)
            self.assertTrue(call(base + "/intervals")["intervals"])
            call(base + "/withdraw-cancellation", {})
            self.assertEqual(call(base + "/at?effective_at=2027-02-02")["policy"]["status"], "active")
            self.assertEqual(call("/api/applications")["applications"][0]["policy_id"], policy["policy_id"])
            rejected = call("/api/applications", {"inputs": {"postal_code": "10115", "age": 35,
                            "family": "Single", "children": 0}, "effective_at": "2027-02-01",
                            "customer": DEMO_CUSTOMER})
            self.assertEqual(rejected["status"], "rejected")
            self.assertEqual(rejected["customer_id"], app["customer_id"])
            open_store = applications.open_store
            with patch.object(applications, "open_store", lambda: open_store(path)):
                customers = call("/api/customers")["customers"]
                self.assertEqual(len(customers), 1)
                self.assertEqual(customers[0]["policy_ids"], [policy["policy_id"]])
            call(base + "/at?effective_at=invalid", expected=400)
