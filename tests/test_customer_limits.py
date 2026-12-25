import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store
from backend.modules.policies.limits import peak_overlap
from backend.modules.products.demo_tariff import calculate_demo


class CustomerLimitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "contracts.db"
        use_empty_store(self.path)
        self.inputs = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
        self.quote = calculate_demo(self.inputs)

    def submit(self, start, end=None, customer=None):
        app = store.submit(self.inputs, self.quote, start, self.path,
                           customer=customer or DEMO_CUSTOMER, end=end)
        if app["status"] == "identity_review":
            matches = store.identity_details(app["id"], self.path)["candidates"]
            if len(matches) == 1 and matches[0]["match_kind"] == "exact":
                decision = store.resolve_identity(app["id"], matches[0]["customer_id"], False, self.path)
                app.update(decision)
        return app

    def test_identity_normalization_and_overlap(self):
        first = self.submit("2027-01-01", "2027-06-01")
        policy = store.issue(first["id"], self.path)
        self.assertEqual(policy["customer_id"], first["customer_id"])
        same = dict(DEMO_CUSTOMER, first_name="  ADA ", email="ADA@EXAMPLE.INVALID")
        overlap = self.submit("2027-05-01", customer=same)
        self.assertEqual(overlap["customer_id"], first["customer_id"])
        self.assertEqual(overlap["status"], "rejected")
        with self.assertRaises(ValueError):
            store.issue(overlap["id"], self.path)
        adjacent = self.submit("2027-06-01", customer=same)
        self.assertEqual(adjacent["status"], "accepted")
        store.issue(adjacent["id"], self.path)
        other = self.submit("2027-01-01", customer=dict(DEMO_CUSTOMER, email="other@example.invalid"))
        self.assertEqual(other["status"], "identity_review")
        resolved = store.resolve_identity(other["id"], None, True, self.path)
        self.assertNotEqual(resolved["customer_id"], first["customer_id"])
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM customers").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM application_decisions WHERE outcome='rejected'").fetchone()[0], 1)

    def test_concurrent_issue_rechecks_and_records_rejection(self):
        apps = [self.submit("2027-01-01") for _ in range(2)]
        def attempt(app):
            try:
                return store.issue(app["id"], self.path)["status"]
            except ValueError:
                return "rejected"
        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(attempt, apps))
        self.assertCountEqual(outcomes, ["active", "rejected"])
        self.assertCountEqual([a["status"] for a in store.list_applications(self.path)], ["issued", "rejected"])

    def test_parallel_submissions_share_customer(self):
        store.open_store(self.path).close()
        with ThreadPoolExecutor(max_workers=4) as executor:
            apps = list(executor.map(lambda _: self.submit("2027-01-01"), range(4)))
        self.assertEqual(len({app["customer_id"] for app in apps}), 1)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM customers").fetchone()[0], 1)

    def test_cancellation_releases_span_and_withdrawal_cannot_create_overlap(self):
        first = self.submit("2027-01-01")
        p = store.issue(first["id"], self.path)
        store.cancel(p["policy_id"], "2027-06-01", self.path, reason="customer_request")
        second = self.submit("2027-06-01")
        self.assertEqual(second["status"], "accepted")
        store.issue(second["id"], self.path)
        with self.assertRaises(ValueError):
            store.withdraw_cancellation(p["policy_id"], self.path)
        with self.assertRaises(ValueError):
            store.cancel(p["policy_id"], "2027-07-01", self.path, reason="customer_request")
        self.assertEqual(store.policy_at(p["policy_id"], "2027-06-01", path=self.path)["status"], "cancelled")

    def test_legacy_assignment_and_validation(self):
        self.path.unlink()  # Der Altbestand entsteht vor der ersten Migration.
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE applications (id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, inputs TEXT NOT NULL, quote TEXT NOT NULL)")
            db.execute("INSERT INTO applications (id, recorded_at, effective_at, inputs, quote) VALUES (?, ?, ?, ?, ?)",
                       ("legacy", "2026-01-01T00:00:00.000000+00:00", "2027-01-01",
                        store.encode(self.inputs), store.encode(self.quote)))
            db.commit()
        with self.assertRaises(ValueError):
            store.issue("legacy", self.path)
        store.assign_legacy("legacy", DEMO_CUSTOMER, self.path)
        self.assertTrue(store.issue("legacy", self.path)["customer_id"])
        with self.assertRaises(ValueError):
            store.assign_legacy("legacy", DEMO_CUSTOMER, self.path)
        with self.assertRaises(ValueError):
            self.submit("2027-01-01", "2027-01-01")
        with self.assertRaises(ValueError):
            self.submit("2027-01-01", customer=dict(DEMO_CUSTOMER, postal_code="99999"))

    def test_peak_counts_simultaneous_intervals(self):
        self.assertEqual(peak_overlap([("2027-01-01", "2027-03-01"), ("2027-03-01", None)], "2027-02-01"), 1)
        self.assertEqual(peak_overlap([("2027-01-01", None), ("2027-03-01", None)], "2027-02-01", "2027-04-01"), 2)
