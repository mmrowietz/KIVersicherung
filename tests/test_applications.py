import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.database import applications as store
from backend.modules.products.demo_tariff import calculate_demo
from backend.processes.policy_issuance import service
from backend.automation.store import history
from backend.automation.worker import process_next


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "local.db"
        self.inputs = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
        self.quote = calculate_demo(self.inputs)

    def test_submit_freezes_inputs_and_quote(self):
        app = store.submit(self.inputs, self.quote, "2027-01-01", self.path)
        saved = store.list_applications(self.path)[0]
        self.assertEqual(saved["id"], app["id"])
        self.assertEqual(saved["quote"], self.quote)
        self.assertEqual(saved["inputs"], self.inputs)
        self.assertIsNone(saved["policy_id"])
        self.assertIn("+00:00", saved["recorded_at"])
        with self.assertRaises(ValueError):
            service.submit({"inputs": self.inputs, "effective_at": "2027-02-30"})
        with self.assertRaises(ValueError):
            service.submit({"inputs": {}, "effective_at": "2027-01-01"})

    def test_bitemporal_history_and_correction(self):
        app = store.submit(self.inputs, self.quote, "2027-01-01", self.path)
        with patch.object(store, "utc_now", return_value="2026-12-01T10:00:00.000000+00:00"):
            policy = store.issue(app["id"], self.path)
        pid = policy["policy_id"]
        with patch.object(store, "utc_now", return_value="2027-03-01T10:00:00.000000+00:00"):
            store.cancel(pid, "2027-02-01", self.path)
        with patch.object(store, "utc_now", return_value="2027-03-02T10:00:00.000000+00:00"):
            store.cancel(pid, "2027-04-01", self.path)
        self.assertIsNone(store.policy_at(pid, "2026-12-31", path=self.path))
        self.assertIsNone(store.policy_at(pid, "2027-01-01", "2026-12-01T09:00:00Z", self.path))
        self.assertEqual(store.policy_at(pid, "2027-02-15", "2027-02-20T00:00:00Z", self.path)["status"], "active")
        self.assertEqual(store.policy_at(pid, "2027-02-15", "2027-03-01T10:00:00Z", self.path)["status"], "cancelled")
        self.assertEqual(store.policy_at(pid, "2027-02-15", "2027-03-02T10:00:00Z", self.path)["status"], "active")
        self.assertEqual(store.policy_at(pid, "2027-04-01", "2027-03-03T00:00:00Z", self.path)["status"], "cancelled")
        self.assertEqual(len(store.policy_history(pid, self.path)), 3)
        self.assertTrue(process_next(self.path))
        self.assertEqual(len(history(self.path)), 3)

    def test_duplicate_and_atomic_event(self):
        app = store.submit(self.inputs, self.quote, "2027-01-01", self.path)
        with patch.object(store, "_event", side_effect=sqlite3.OperationalError("demo")):
            with self.assertRaises(sqlite3.Error):
                store.issue(app["id"], self.path)
        self.assertIsNone(store.list_applications(self.path)[0]["policy_id"])
        policy = store.issue(app["id"], self.path)
        with self.assertRaises(ValueError):
            store.issue(app["id"], self.path)
        with self.assertRaises(ValueError):
            store.cancel(policy["policy_id"], "2026-12-31", self.path)
        self.assertEqual(len(history(self.path)), 1)

    def test_requires_timezone_and_valid_dates(self):
        with self.assertRaises(ValueError):
            store.recorded_cutoff("2027-01-01T10:00:00")
        self.assertEqual(store.recorded_cutoff("2027-01-01T11:00:00+01:00"),
                         "2027-01-01T10:00:00.000000+00:00")
        for value in (None, "2027-02-30", "20270101"):
            with self.assertRaises(ValueError):
                store.effective_date(value)
