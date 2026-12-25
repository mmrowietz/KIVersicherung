from demo_customers import DEMO_CUSTOMER
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from holder_case import use_empty_store
from backend.database.migrations import v001_baseline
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
        use_empty_store(self.path)
        self.inputs = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
        self.quote = calculate_demo(self.inputs)

    def test_submit_freezes_inputs_and_quote(self):
        app = store.submit(self.inputs, self.quote, "2027-01-01", self.path, customer=DEMO_CUSTOMER)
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
        app = store.submit(self.inputs, self.quote, "2027-01-01", self.path, customer=DEMO_CUSTOMER)
        with patch.object(store.clock, "utc_now", return_value="2026-12-01T10:00:00.000000+00:00"):
            policy = store.issue(app["id"], self.path)
        pid = policy["policy_id"]
        with patch.object(store.clock, "utc_now", return_value="2027-03-01T10:00:00.000000+00:00"):
            store.cancel(pid, "2027-02-01", self.path, reason="customer_request")
        with patch.object(store.clock, "utc_now", return_value="2027-03-02T10:00:00.000000+00:00"):
            store.cancel(pid, "2027-04-01", self.path, reason="customer_request")
        self.assertIsNone(store.policy_at(pid, "2026-12-31", path=self.path))
        self.assertIsNone(store.policy_at(pid, "2027-01-01", "2026-12-01T09:00:00Z", self.path))
        self.assertEqual(store.policy_at(pid, "2027-02-15", "2027-02-20T00:00:00Z", self.path)["status"], "active")
        self.assertEqual(store.policy_at(pid, "2027-02-15", "2027-03-01T10:00:00Z", self.path)["status"], "cancelled")
        self.assertEqual(store.policy_at(pid, "2027-02-15", "2027-03-02T10:00:00Z", self.path)["status"], "active")
        self.assertEqual(store.policy_at(pid, "2027-04-01", "2027-03-03T00:00:00Z", self.path)["status"], "cancelled")
        self.assertEqual(len(store.policy_history(pid, self.path)), 3)
        with sqlite3.connect(self.path) as db:
            count = db.execute("SELECT COUNT(*) FROM policy_time_intervals WHERE policy_id = ?", (pid,)).fetchone()[0]
        self.assertEqual(count, len(store.policy_intervals(pid, self.path)))
        self.assertTrue(process_next(self.path))
        self.assertEqual(len(history(self.path)), 3)

    def test_duplicate_and_atomic_event(self):
        app = store.submit(self.inputs, self.quote, "2027-01-01", self.path, customer=DEMO_CUSTOMER)
        with patch.object(store.events, "record", side_effect=sqlite3.OperationalError("demo")):
            with self.assertRaises(sqlite3.Error):
                store.issue(app["id"], self.path)
        self.assertIsNone(store.list_applications(self.path)[0]["policy_id"])
        with patch.object(store.projections, "refresh_intervals", side_effect=sqlite3.OperationalError("demo")):
            with self.assertRaises(sqlite3.Error):
                store.issue(app["id"], self.path)
        self.assertEqual(len(history(self.path)), 0)
        policy = store.issue(app["id"], self.path)
        with self.assertRaises(ValueError):
            store.issue(app["id"], self.path)
        with self.assertRaises(ValueError):
            store.cancel(policy["policy_id"], "2026-12-31", self.path, reason="customer_request")
        self.assertEqual(len(history(self.path)), 1)

    def test_requires_timezone_and_valid_dates(self):
        with self.assertRaises(ValueError):
            store.recorded_cutoff("2027-01-01T10:00:00")
        self.assertEqual(store.recorded_cutoff("2027-01-01T11:00:00+01:00"),
                         "2027-01-01T10:00:00.000000+00:00")
        for value in (None, "2027-02-30", "20270101"):
            with self.assertRaises(ValueError):
                store.effective_date(value)

    def test_future_change_withdrawn_before_effective_date(self):
        with patch.object(store.clock, "utc_now", return_value="2026-12-01T10:00:00.000000+00:00"):
            app = store.submit(self.inputs, self.quote, "2027-01-01", self.path, customer=DEMO_CUSTOMER)
            pid = store.issue(app["id"], self.path)["policy_id"]
        with patch.object(store.clock, "utc_now", return_value="2026-12-02T10:00:00.000000+00:00"):
            store.cancel(pid, "2027-06-01", self.path, reason="customer_request")
        with patch.object(store.clock, "utc_now", return_value="2026-12-03T10:00:00.000000+00:00"):
            store.withdraw_cancellation(pid, self.path)
        before = store.policy_at(pid, "2027-07-01", "2026-12-02T12:00:00Z", self.path)
        after = store.policy_at(pid, "2027-07-01", "2026-12-03T10:00:00Z", self.path)
        self.assertEqual(before["status"], "cancelled")
        self.assertEqual(before["technical_valid_to"], "2026-12-03T10:00:00.000000+00:00")
        self.assertEqual(before["business_valid_from"], "2027-06-01")
        self.assertIsNone(before["business_valid_to"])
        self.assertEqual(after["status"], "active")
        self.assertEqual(after["technical_valid_from"], "2026-12-03T10:00:00.000000+00:00")
        self.assertIsNone(after["business_valid_to"])
        earlier = store.policy_at(pid, "2027-05-31", "2026-12-02T10:00:00Z", self.path)
        self.assertEqual(earlier["business_valid_to"], "2027-06-01")
        self.assertIsNone(store.policy_at(pid, "2027-01-01", "2026-12-01T09:59:59Z", self.path))
        with self.assertRaises(ValueError):
            store.withdraw_cancellation(pid, self.path)
        self.assertEqual(store.policy_history(pid, self.path)[-1]["operation"], "withdraw")

    def test_existing_database_migration(self):
        self.path.unlink()  # Der Altbestand entsteht vor der ersten Migration.
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE issued_policies (id TEXT PRIMARY KEY, application_id TEXT UNIQUE)")
            db.execute("INSERT INTO issued_policies VALUES ('p', 'a')")
            db.execute("""CREATE TABLE policy_versions (
                id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL, change_key TEXT NOT NULL,
                recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, snapshot TEXT NOT NULL
            )""")
            db.execute("INSERT INTO policy_versions VALUES (1, 'p', 'issue', '2026-01-01T00:00:00.000000+00:00', '2027-01-01', '{}')")
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            v001_baseline.apply(db)
            db.commit()
            self.assertEqual(db.execute("SELECT operation FROM policy_versions").fetchone()[0], "upsert")
            self.assertEqual(db.execute("SELECT business_valid_from FROM policy_time_intervals").fetchone()[0],
                             "2027-01-01")
        # Eine Police ohne Kunden wird nicht übernommen.
        with self.assertRaisesRegex(ValueError, "ohne Kunden"):
            store.policy_history("p", self.path)
