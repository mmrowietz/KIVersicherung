import os
import tempfile
import unittest
from datetime import date
from unittest.mock import patch

from api_client import USERS, request
from holder_case import use_empty_store
from backend.modules.billing.service import premium_for_period
from demo_customers import DEMO_CUSTOMER
from business_time import today

YEAR = today().year + 1  # Neue Anträge beginnen frühestens heute.


class BillingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()

    def call(self, url, body=None):
        handler = request("/api/internal/" + url, body, USERS["internal"])
        self.assertEqual(handler.status, 200, handler.wfile.getvalue())
        return handler.json()

    def test_application_to_invoice_and_documents_and_credit_on_withdrawal(self):
        app = self.call("applications", {"inputs": {"postal_code": "10115", "birth_date": "1990-05-01",
                        "family": "Single", "children": 0}, "effective_at": f"{YEAR}-01-01", "customer": DEMO_CUSTOMER})
        base = "policies/" + app["policy_id"]
        [invoice] = self.call(base + "/invoices")["invoices"]
        self.assertEqual((invoice["kind"], invoice["amount"], invoice["period_to"]),
                         ("premium", app["quote"]["premium"], f"{YEAR + 1}-01-01"))
        documents = self.call(base + "/documents")["documents"]
        self.assertEqual([d["kind"] for d in documents], ["policy", "invoice"])
        self.assertIn(DEMO_CUSTOMER["last_name"], documents[0]["content"])
        self.call(f"applications/{app['id']}/revoke", {"reason": "customer_request"})
        invoices = self.call(base + "/invoices")["invoices"]
        self.assertEqual(sum(float(i["amount"]) for i in invoices), 0)
        self.assertEqual(invoices[1]["related_invoice_id"], invoice["id"])
        self.assertEqual([d["kind"] for d in self.call(base + "/documents")["documents"]], ["policy", "invoice", "invoice", "withdrawal"])

    def test_short_contracts_are_charged_by_the_day(self):
        self.assertEqual(premium_for_period("365.00", date(2027, 1, 1), date(2027, 1, 11)), ("10.00", date(2027, 1, 11)))
        self.assertEqual(premium_for_period("50.00", date(2028, 2, 29))[1], date(2029, 3, 1))
