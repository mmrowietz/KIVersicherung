import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from demo_customers import DEMO_CUSTOMER
from backend.database import applications as store
from backend.modules.products.demo_tariff import calculate_demo


class PolicyOverviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "policies.db"
        self.day = lambda n: (date.today() + timedelta(days=n)).isoformat()
        self.inputs = dict(postal_code="10115", age=35, family="Single", children=0)

    def issue(self, customer, start=0, end=None):
        app = store.submit(self.inputs, calculate_demo(self.inputs), self.day(start), self.path,
                           customer=customer, end=self.day(end) if end else None)
        if app["status"] == "identity_review":
            store.resolve_identity(app["id"], None, True, "Eigenständiger Demo-Kunde", self.path)
        return app, store.issue(app["id"], self.path)["policy_id"]

    def test_customer_and_insurer_overviews(self):
        first, pid = self.issue(DEMO_CUSTOMER, end=30)
        second, other = self.issue(dict(DEMO_CUSTOMER, first_name="Berta", email="berta@example.invalid"), start=10)
        all_policies = store.list_policies(effective=self.day(0), path=self.path)
        self.assertEqual({p["id"] for p in all_policies}, {pid, other})
        selected = store.list_policies(first["customer_id"], self.day(0), self.path)
        self.assertEqual([p["id"] for p in selected], [pid])
        self.assertEqual({p["status"] for p in all_policies}, {"active", "scheduled"})
        self.assertEqual(store.list_policies(first["customer_id"], self.day(30), self.path)[0]["status"], "ended")
        with self.assertRaises(ValueError):
            store.list_policies("unbekannt", path=self.path)

    def test_overview_reflects_changes_and_revocation(self):
        app, pid = self.issue(DEMO_CUSTOMER)
        store.change_policy(pid, {"family": "Couple"}, self.day(2), "Heirat", self.path)
        overview = store.list_policies(app["customer_id"], self.day(3), self.path)[0]
        self.assertEqual(overview["inputs"]["family"], "Couple")
        store.revoke_application(app["id"], "customer_request", self.path)
        self.assertEqual(store.list_policies(app["customer_id"], self.day(3), self.path)[0]["status"], "revoked")
