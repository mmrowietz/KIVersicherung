import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from demo_customers import DEMO_CUSTOMER
from backend.database import applications as store
from backend.database import application_calculations as calculations
from backend.modules.customers.service import identity_parts
from backend.modules.products.demo_tariff import calculate_demo


class FlatStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "contracts.db"
        self.inputs = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
        self.quote = calculate_demo(self.inputs)

    def test_flat_columns_and_calculation_reference(self):
        app = store.submit(self.inputs, self.quote, "2027-01-01", self.path, customer=DEMO_CUSTOMER)
        policy = store.issue(app["id"], self.path)
        with closing(store.open_store(self.path)) as db:
            columns = {r["name"] for r in db.execute("PRAGMA table_info(applications)")}
            self.assertFalse({"inputs", "quote"} & columns)
            row = db.execute("SELECT * FROM application_calculations").fetchone()
            self.assertEqual((row["postal_code"], row["age"], row["product_version"], row["premium"]),
                             ("10115", 35, self.quote["version"], self.quote["premium"]))
            snapshot = json.loads(db.execute("SELECT snapshot FROM policy_versions WHERE change_key='issue'").fetchone()[0])
            self.assertEqual(snapshot["calculation_id"], row["id"])
            self.assertFalse({"inputs", "quote"} & set(snapshot))
            calculations.insert(db, app["id"], "2028-01-01T00:00:00.000000+00:00", "2027-01-01",
                                dict(self.inputs, age=36), self.quote)
            db.commit()
        self.assertEqual(len(store.calculation_history(app["id"], self.path)), 2)
        self.assertEqual(store.policy_at(policy["policy_id"], "2027-01-01", path=self.path)["inputs"]["age"], 35)

    def test_legacy_migration_preserves_values_and_customer_identity(self):
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE applications (id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, inputs TEXT NOT NULL, quote TEXT NOT NULL)")
            db.execute("INSERT INTO applications VALUES (?, ?, ?, ?, ?)",
                       ("old", "2026-01-01T10:00:00.000000+00:00", "2027-01-01",
                        json.dumps(self.inputs), json.dumps(self.quote)))
            db.execute("""CREATE TABLE customers (id TEXT PRIMARY KEY, identity_key TEXT NOT NULL UNIQUE,
                first_name TEXT NOT NULL, last_name TEXT NOT NULL, street TEXT NOT NULL,
                house_number TEXT NOT NULL, postal_code TEXT NOT NULL, city TEXT NOT NULL,
                email TEXT NOT NULL, recorded_at TEXT NOT NULL)""")
            key = json.dumps(identity_parts(DEMO_CUSTOMER), ensure_ascii=False, separators=(",", ":"))
            db.execute("INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       ("customer-old", key, *DEMO_CUSTOMER.values(), "2026-01-01T10:00:00.000000+00:00"))
        for _ in range(2):
            app = store.list_applications(self.path)[0]
            self.assertEqual(app["inputs"], self.inputs)
            self.assertEqual(app["quote"], self.quote)
            self.assertEqual(len(store.calculation_history("old", self.path)), 1)
        assigned = store.assign_legacy("old", DEMO_CUSTOMER, self.path)
        self.assertEqual(assigned["customer_id"], "customer-old")
