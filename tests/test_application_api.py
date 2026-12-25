from demo_customers import DEMO_CUSTOMER
from business_time import today
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from api_client import USERS, request
from backend.database import applications

YEAR = today().year + 1  # Neue Anträge beginnen frühestens heute.


class ApplicationApiTests(unittest.TestCase):
    def test_database_specification_catalog(self):
        handler = request("/api/technical/database-specifications", user=USERS["technical"])
        self.assertEqual(handler.status, 200)
        data = handler.json()
        self.assertTrue(any(w["id"] == "policy-issuance" for w in data["workflows"]))
        self.assertTrue(any(d["id"] == "policy_intervals" for d in data["datasets"]))

    def test_portfolio_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"KIV_DATA_DIR": directory}):
                def call(url, body=None, expected=200):
                    handler = request(url.replace("/api/", "/api/internal/", 1), body, USERS["internal"])
                    self.assertEqual(handler.status, expected, handler.wfile.getvalue())
                    return handler.json()

                app = call("/api/applications", {"inputs": {"postal_code": "10115", "birth_date": "1990-05-01",
                           "family": "Single", "children": 0}, "effective_at": f"{YEAR}-01-01", "customer": DEMO_CUSTOMER})
                policy = app
                base = "/api/policies/" + policy["policy_id"]
                self.assertEqual(call("/api/policies?customer_id=" + app["customer_id"] + f"&effective_at={YEAR}-01-01")
                                 ["policies"][0]["id"], policy["policy_id"])
                call("/api/policies?customer_id=unbekannt", expected=400)
                call(base + "/changes", {"changes": {"family": "Couple"}, "effective_at": f"{YEAR}-02-01", "reason": "Heirat"})
                self.assertEqual(call(base + "/changes")["evaluations"][0]["repriced"], 1)
                self.assertEqual(call(base + f"/at?effective_at={YEAR}-02-01")["policy"]["inputs"]["family"], "Couple")
                call(base + "/changes", {"changes": {"age": 12}, "effective_at": f"{YEAR}-02-01", "reason": "Fehler"}, 400)
                call(base + "/cancel", {"effective_at": f"{YEAR}-03-01", "reason": "customer_request"})
                result = call("/api/applications/" + app["id"] + "/revoke", {"reason": "customer_request"})
                self.assertEqual(result["outcome"], "accepted")
                self.assertEqual(len(call("/api/applications/" + app["id"] + "/terminations")["terminations"]), 2)
                self.assertEqual(call(base + f"/at?effective_at={YEAR}-03-02")["policy"]["status"], "revoked")
                review = call("/api/applications", {"existing_customer": True, "inputs": {"postal_code": "10115", "birth_date": "1990-05-01",
                              "family": "Single", "children": 0}, "effective_at": f"{YEAR}-01-01",
                              "customer": dict(DEMO_CUSTOMER, last_name="Neuername")})
                self.assertEqual(review["status"], "identity_review")
                identity_url = "/api/applications/" + review["id"] + "/identity"
                call(identity_url, {"customer_id": app["customer_id"], "reason": "Freitext"}, 400)
                candidate = call(identity_url)["candidates"][0]
                resolved = call(identity_url, {"candidate_index": candidate["candidate_index"], "create_new": False})
                self.assertEqual(resolved["customer_id"], app["customer_id"])

    def test_complete_local_flow(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"KIV_DATA_DIR": directory}):
            def call(url, body=None, expected=200):
                handler = request(url.replace("/api/", "/api/internal/", 1), body, USERS["internal"])
                self.assertEqual(handler.status, expected, handler.wfile.getvalue())
                return handler.json()

            app = call("/api/applications", {"inputs": {"postal_code": "10115", "birth_date": "1990-05-01",
                       "family": "Single", "children": 0}, "effective_at": f"{YEAR}-01-01", "customer": DEMO_CUSTOMER})
            self.assertTrue(app["quote"]["contents"])
            self.assertTrue(call("/api/products/versions")["versions"])
            self.assertEqual(call("/api/applications/" + app["id"] + "/decisions")["decisions"][-1]["outcome"], "issued")
            policy = dict(app, recorded_at=applications.clock.utc_now())
            call("/api/applications/" + app["id"] + "/issue", {}, expected=400)
            base = "/api/policies/" + policy["policy_id"]
            call(base + "/cancel", {"effective_at": f"{YEAR}-02-01", "reason": "customer_request"})
            query = urlencode({"effective_at": f"{YEAR}-02-02", "known_at": policy["recorded_at"]})
            self.assertEqual(call(base + "/at?" + query)["policy"]["status"], "active")
            self.assertEqual(len(call(base + "/history")["versions"]), 2)
            self.assertTrue(call(base + "/intervals")["intervals"])
            call(base + "/withdraw-cancellation", {})
            self.assertEqual(call(base + f"/at?effective_at={YEAR}-02-02")["policy"]["status"], "active")
            self.assertEqual(call("/api/applications")["applications"][0]["policy_id"], policy["policy_id"])
            rejected = call("/api/applications", {"inputs": {"postal_code": "10115", "birth_date": "1990-05-01",
                            "family": "Single", "children": 0}, "effective_at": f"{YEAR}-02-01",
                            "customer": DEMO_CUSTOMER})
            self.assertEqual(rejected["status"], "rejected")
            self.assertEqual(rejected["customer_id"], app["customer_id"])
            customers = call("/api/customers")["customers"]
            self.assertEqual(len(customers), 1)
            self.assertEqual(customers[0]["policy_ids"], [policy["policy_id"]])
            call(base + "/at?effective_at=invalid", expected=400)
