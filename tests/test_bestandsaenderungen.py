import sqlite3
import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from business_time import today
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store
from backend.modules.products.change_pricing import ChangePricingRules
from backend.modules.products.demo_tariff import calculate_demo
from backend.modules.products.demo_tariff import DEMO_VERSION


class BestandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "bestand.db"
        use_empty_store(self.path)
        self.inputs = dict(postal_code="10115", age=35, family="Single", children=0)
        self.day = lambda offset: (today() + timedelta(days=offset)).isoformat()
        app = store.submit(self.inputs, calculate_demo(self.inputs), self.day(0), self.path, customer=DEMO_CUSTOMER)
        policy = store.issue(app["id"], self.path)
        self.pid, self.cid = policy["policy_id"], app["customer_id"]

    def at(self, offset, known=None):
        return store.policy_at(self.pid, self.day(offset), known, self.path)

    def test_family_and_move_use_product_rules_and_preserve_calculations(self):
        before = store.utc_now()
        store.change_policy(self.pid, {"family": "Couple", "children": 2}, self.day(10), "Heirat", self.path)
        self.assertEqual(self.at(9)["inputs"]["family"], "Single")
        self.assertEqual(self.at(10)["inputs"]["family"], "Couple")
        self.assertEqual(self.at(10, before)["inputs"]["family"], "Single")
        store.change_customer(self.cid, {"street": "Neuer Weg"}, self.day(20), "Umzug", self.path)
        store.change_customer(self.cid, {"postal_code": "70115", "city": "Testort"}, self.day(30), "Umzug", self.path)
        history = store.policy_changes(self.pid, self.path)
        self.assertEqual([e["repriced"] for e in history["evaluations"]], [1, 0, 1])
        self.assertEqual(len(history["calculations"]), 2)
        self.assertEqual(self.at(20)["quote"]["premium"], self.at(10)["quote"]["premium"])
        self.assertEqual(self.at(30)["inputs"]["postal_code"], "70115")
        self.assertEqual(self.at(30)["address_street"], "Neuer Weg")
        self.assertNotEqual(self.at(30)["quote"]["premium"], self.at(20)["quote"]["premium"])

    def test_retroactive_change_replays_future_and_cancel_withdrawal(self):
        store.change_policy(self.pid, {"family": "Couple"}, self.day(30), "Heirat", self.path)
        before = store.utc_now()
        store.change_customer(self.cid, {"postal_code": "70115"}, self.day(10), "Umzug", self.path)
        self.assertEqual(self.at(35)["inputs"]["postal_code"], "70115")
        self.assertEqual(self.at(35)["inputs"]["family"], "Couple")
        self.assertEqual(self.at(35, before)["inputs"]["postal_code"], "10115")
        store.cancel(self.pid, self.day(20), self.path, reason="customer_request")
        self.assertEqual(self.at(35)["status"], "cancelled")
        self.assertEqual(self.at(35)["cancellation_reason"], "Kundenwunsch")
        with self.assertRaises(ValueError):
            store.change_policy(self.pid, {"children": 1}, self.day(40), "Änderung", self.path)
        store.withdraw_cancellation(self.pid, self.path)
        self.assertEqual(self.at(35)["status"], "active")
        self.assertEqual(self.at(35)["inputs"]["family"], "Couple")

    def test_invalid_change_is_atomic(self):
        with self.assertRaises(ValueError):
            store.change_policy(self.pid, {"children": -1}, self.day(1), "Fehler", self.path)
        with patch("backend.modules.policies.endorsements._price", side_effect=ValueError("Demo")):
            with self.assertRaises(ValueError):
                store.change_customer(self.cid, {"postal_code": "70115"}, self.day(1), "Umzug", self.path)
        self.assertEqual(store.customer_versions(self.cid, self.day(1), path=self.path)["current"]["postal_code"], "10115")
        self.assertEqual(store.policy_changes(self.pid, self.path)["changes"], [])

    def test_move_updates_multiple_sequential_contracts(self):
        store.cancel(self.pid, self.day(30), self.path, reason="customer_request")
        app = store.submit(self.inputs, calculate_demo(self.inputs), self.day(30), self.path, customer=DEMO_CUSTOMER)
        self.assertEqual(app["customer_id"], self.cid)
        second = store.issue(app["id"], self.path)["policy_id"]
        store.change_customer(self.cid, {"postal_code": "70115"}, self.day(10), "Umzug", self.path)
        self.assertEqual(self.at(15)["inputs"]["postal_code"], "70115")
        self.assertEqual(store.policy_at(second, self.day(35), path=self.path)["inputs"]["postal_code"], "70115")

    def test_product_requires_complete_rules(self):
        with self.assertRaises(ValueError):
            ChangePricingRules("v1", ("family",), ())

    def test_product_can_keep_family_price(self):
        rules = ChangePricingRules("alternative-v1", ("postal_code", "holder", "renewal", "tariff", "adjustment"),
                                   ("family", "children", "street", "house_number", "city", "birth_date"))
        with patch("backend.modules.policies.endorsements.version_of",
                   return_value=replace(DEMO_VERSION, change_pricing_rules=rules)):
            store.change_policy(self.pid, {"family": "Couple"}, self.day(1), "Heirat", self.path)
        history = store.policy_changes(self.pid, self.path)
        self.assertEqual(history["evaluations"][0]["ruleset"], "alternative-v1")
        self.assertEqual(history["evaluations"][0]["repriced"], 0)
        self.assertEqual(history["calculations"], [])
        self.assertEqual(self.at(1)["inputs"]["family"], "Couple")
        self.assertEqual(self.at(1)["pricing_inputs"]["family"], "Single")

    def test_move_after_planned_cancellation_restored_on_withdrawal(self):
        store.cancel(self.pid, self.day(20), self.path, reason="customer_request")
        store.change_customer(self.cid, {"postal_code": "70115"}, self.day(30), "Umzug", self.path)
        self.assertEqual(self.at(35)["status"], "cancelled")
        store.withdraw_cancellation(self.pid, self.path)
        self.assertEqual(self.at(35)["inputs"]["postal_code"], "70115")
        self.assertEqual(self.at(35)["status"], "active")
