"""Anforderung: Kein Vertrag ohne Kunde, und kein Prozess führt dorthin."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from business_time import today
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store
from backend.modules.billing import service as billing
from backend.modules.documents import service as documents
from backend.modules.products.demo_tariff import calculate_demo

CONTRACT_TABLES = ("issued_policies", "policy_versions", "policy_time_intervals", "invoices", "documents")


class ContractCustomerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "contracts.db"
        use_empty_store(self.path)
        self.start = (today() + timedelta(days=30)).isoformat()
        self.later = (today() + timedelta(days=200)).isoformat()
        self.inputs = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}

    def submit(self, **customer):
        return store.submit(self.inputs, calculate_demo(self.inputs), self.start, self.path,
                            customer=dict(DEMO_CUSTOMER, **customer))

    def query(self, sql, *params):
        with closing(store.open_store(self.path)) as db:
            return [tuple(row) for row in db.execute(sql, params)]

    def contract_rows(self):
        return {table: self.query(f"SELECT COUNT(*) FROM {table}")[0][0] for table in CONTRACT_TABLES}

    def assert_every_contract_has_a_customer(self, step):
        self.assertEqual(self.query("""SELECT id FROM issued_policies p WHERE NOT EXISTS
            (SELECT 1 FROM customers c WHERE c.id = p.customer_id)"""), [], step)
        for (snapshot,) in self.query("SELECT snapshot FROM policy_versions"):
            data = json.loads(snapshot)
            self.assertTrue(data.get("customer_id"), f"{step}: {data}")

    def test_open_identity_cannot_become_a_contract(self):
        self.submit()
        review = self.submit(first_name="Anders")
        self.assertIsNone(review["customer_id"])
        with self.assertRaises(ValueError):
            store.issue(review["id"], self.path)
        self.assertEqual(set(self.contract_rows().values()), {0})

    def test_database_rejects_contracts_without_existing_customer(self):
        app = self.submit()
        with closing(sqlite3.connect(self.path)) as db:  # Fremdschlüsselprüfung ist hier aus.
            for customer_id in (None, "", "unbekannt"):
                with self.assertRaises(sqlite3.IntegrityError, msg=repr(customer_id)):
                    db.execute("""INSERT INTO issued_policies (id, application_id, customer_id)
                                  VALUES ('direkt', ?, ?)""", (app["id"], customer_id))
        store.issue(app["id"], self.path)
        with closing(sqlite3.connect(self.path)) as db:
            for statement in ("UPDATE issued_policies SET customer_id = NULL",
                              "UPDATE issued_policies SET customer_id = 'unbekannt'",
                              "DELETE FROM customers", "UPDATE customers SET id = 'neu'"):
                with self.assertRaises(sqlite3.IntegrityError, msg=statement):
                    db.execute(statement)

    def test_failed_issue_leaves_nothing_behind(self):
        app = self.submit()
        for module, name in ((billing, "create_premium_invoice"), (documents, "create_policy_document")):
            with patch.object(module, name, side_effect=ValueError("Abbruch")), self.assertRaises(ValueError):
                store.issue(app["id"], self.path)
            self.assertEqual(set(self.contract_rows().values()), {0}, name)

    def test_every_contract_process_keeps_the_assignment(self):
        app = self.submit()
        cid, pid = app["customer_id"], store.issue(app["id"], self.path)["policy_id"]
        other = self.submit(first_name="Zweite", last_name="Person", street="Nebenweg",
                            email="zweite@example.invalid")["customer_id"]
        merge = []
        steps = (
            ("issue", lambda: None),
            ("family", lambda: store.change_policy(pid, {"family": "Couple", "children": 1}, self.start,
                                                   "Zuwachs", self.path)),
            ("move", lambda: store.change_customer(cid, {"street": "Neuer Weg"}, self.start, "Umzug", self.path)),
            ("cancel", lambda: store.cancel(pid, self.later, self.path, reason="customer_request")),
            ("withdraw cancellation", lambda: store.withdraw_cancellation(pid, self.path)),
            ("merge", lambda: merge.append(store.merge_customers(cid, other, "Dublette", self.path))),
            ("reverse merge", lambda: store.reverse_merge(merge[0], "Irrtum", self.path)),
            ("revoke", lambda: store.revoke_application(app["id"], "customer_request", self.path)),
        )
        for name, step in steps:
            step()
            self.assert_every_contract_has_a_customer(name)
        self.assertEqual(self.query("SELECT customer_id FROM issued_policies"), [(cid,)])

    def test_existing_contract_without_customer_stops_the_migration(self):
        app = self.submit()
        store.issue(app["id"], self.path)
        with closing(sqlite3.connect(self.path)) as db:
            for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND name LIKE "
                                      "'%customer%'").fetchall():
                db.execute(f"DROP TRIGGER {name}")
            db.execute("UPDATE issued_policies SET customer_id = NULL")
            db.execute("PRAGMA user_version = 3")
            db.commit()
        with self.assertRaisesRegex(ValueError, "ohne Kunden"):
            store.open_store(self.path)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
