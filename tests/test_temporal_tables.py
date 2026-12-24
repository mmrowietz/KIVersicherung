from demo_customers import DEMO_CUSTOMER
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from backend.automation.store import connect, record_policy_event
from backend.automation.worker import process_next
from backend.database.applications import open_store, submit, issue, cancel, withdraw_cancellation
from backend.database.calculation_history import record_calculation, migrate_existing
from backend.database.temporal import COLUMNS
from backend.modules.products.demo_tariff import calculate_demo


class TemporalTablesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "contracts.db"
        self.calc = Path(self.temp.name) / "calculations.db"
        self.inputs = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
        self.quote = calculate_demo(self.inputs)

    def test_all_tables_have_time_columns_and_populated_starts(self):
        app = submit(self.inputs, self.quote, "2027-01-01", self.path, customer=DEMO_CUSTOMER)
        policy = issue(app["id"], self.path)
        cancel(policy["policy_id"], "2027-06-01", self.path, reason="customer_request")
        withdraw_cancellation(policy["policy_id"], self.path)
        while process_next(self.path):
            pass
        record_calculation(self.inputs, self.quote, self.calc)
        for path in (self.path, self.calc):
            with closing(sqlite3.connect(path)) as db:
                names = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
                for name in names:
                    columns = {row[1] for row in db.execute('PRAGMA table_info("' + name + '")')}
                    self.assertTrue(set(COLUMNS) <= columns, name)
                    missing = db.execute('SELECT COUNT(*) FROM "' + name + '" WHERE technical_valid_from IS NULL OR business_valid_from IS NULL').fetchone()[0]
                    self.assertEqual(missing, 0, name)
                if path == self.path:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM event_outbox_history").fetchone()[0], 3)
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM policy_versions WHERE technical_valid_to IS NOT NULL").fetchone()[0], 1)
                    self.assertEqual(db.execute("SELECT business_valid_from FROM applications").fetchone()[0], "2027-01-01")

    def test_legacy_outbox_and_calculations_migrate_without_duplicate_history(self):
        with sqlite3.connect(self.path) as db:
            db.executescript("""
                CREATE TABLE policy_snapshots (id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL, recorded_at TEXT NOT NULL, snapshot TEXT NOT NULL);
                CREATE TABLE domain_events (id TEXT PRIMARY KEY, snapshot_id INTEGER NOT NULL, policy_id TEXT NOT NULL, kind TEXT NOT NULL, origin TEXT NOT NULL, occurred_at TEXT NOT NULL, recorded_at TEXT NOT NULL);
                CREATE TABLE event_outbox (event_id TEXT PRIMARY KEY, processed_at TEXT);
                CREATE TABLE action_decisions (id INTEGER PRIMARY KEY, event_id TEXT NOT NULL, action TEXT NOT NULL, outcome TEXT NOT NULL, reason TEXT NOT NULL, ruleset TEXT NOT NULL, decided_at TEXT NOT NULL);
                INSERT INTO policy_snapshots VALUES (1, 'p', '2026-01-01T10:00:00+00:00', '{"effective_at":"2027-01-01"}');
                INSERT INTO domain_events VALUES ('e', 1, 'p', 'PolicyCancelled', 'regular', '2027-01-01', '2026-01-01T10:00:00+00:00');
                INSERT INTO event_outbox VALUES ('e', '2026-01-02T10:00:00.123456+00:00');
                INSERT INTO action_decisions VALUES (1, 'e', 'confirm', 'ready', 'demo', 'v1', '2026-01-02T10:00:00.123456+00:00');
            """)
        for _ in range(2):
            with closing(connect(self.path)) as db:
                row = db.execute("SELECT * FROM event_outbox_history").fetchone()
                self.assertEqual(row["technical_valid_from"], "2026-01-01T10:00:00.000000+00:00")
                self.assertEqual(row["technical_valid_to"], "2026-01-02T10:00:00.123456+00:00")
                self.assertEqual(row["business_valid_from"], "2027-01-01")
                self.assertEqual(db.execute("SELECT COUNT(*) FROM event_outbox_history").fetchone()[0], 1)
        with sqlite3.connect(self.calc) as db:
            db.execute("CREATE TABLE premium_calculations (id INTEGER PRIMARY KEY, calculated_at TEXT)")
            db.execute("INSERT INTO premium_calculations VALUES (1, '2026-01-01T12:00:00+02:00')")
        migrate_existing(self.calc)
        with sqlite3.connect(self.calc) as db:
            self.assertEqual(db.execute("SELECT technical_valid_from FROM premium_calculations").fetchone()[0],
                             "2026-01-01T10:00:00.000000+00:00")
