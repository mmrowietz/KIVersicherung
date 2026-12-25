import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from pathlib import Path

from business_time import today
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store
from backend.database.temporal import utc_now
from backend.modules.products.demo_tariff import calculate_demo


class CustomerIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "contracts.db"
        use_empty_store(self.path)
        self.today = today().isoformat()
        self.future = (today() + timedelta(days=30)).isoformat()
        self.inputs = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
        self.quote = calculate_demo(self.inputs)

    def submit(self, customer=None, reference=None):
        customer = customer or DEMO_CUSTOMER
        return store.submit(dict(self.inputs, postal_code=customer["postal_code"]), self.quote, self.today,
                            self.path, customer=customer, policy_reference=reference)

    def test_change_is_bitemporal_and_requires_identity_confirmation(self):
        app = self.submit()
        cid = app["customer_id"]
        known = utc_now()
        store.change_customer(cid, {"street": "Neuer Testweg", "email": "new@example.invalid"},
                              self.future, "Fiktiver Umzug.", self.path)
        self.assertEqual(store.customer_versions(cid, self.future, known, self.path)["current"]["street"], "Testweg")
        changed = store.customer_versions(cid, self.future, path=self.path)["current"]
        self.assertEqual(changed["street"], "Neuer Testweg")
        self.assertEqual(store.customer_versions(cid, self.today, path=self.path)["current"]["street"], "Testweg")
        review = self.submit(dict(DEMO_CUSTOMER, street="Neuer Testweg", email="new@example.invalid"))
        self.assertEqual(review["status"], "identity_review")
        with self.assertRaises(ValueError):
            store.issue(review["id"], self.path)
        resolved = store.resolve_identity(review["id"], cid, False, self.path)
        self.assertEqual(resolved["customer_id"], cid)
        self.assertEqual(resolved["status"], "accepted")
        self.assertEqual(len(store.identity_details(review["id"], self.path)["decisions"]), 1)

    def test_reference_is_rejected_and_merge_keeps_contract_limit(self):
        first = self.submit()
        policy = store.issue(first["id"], self.path)
        changed = dict(DEMO_CUSTOMER, first_name="Anderer", last_name="Name", street="Anderer Weg",
                       email="different@example.invalid")
        with self.assertRaises(ValueError):
            self.submit(changed, policy["policy_id"])
        changed["email"] = DEMO_CUSTOMER["email"]
        review = self.submit(changed)
        self.assertEqual(review["status"], "identity_review")
        resolved = store.resolve_identity(review["id"], first["customer_id"], False, self.path)
        self.assertEqual(resolved["status"], "rejected")

        other = self.submit(changed)
        other_id = store.resolve_identity(other["id"], None, True, self.path)["customer_id"]
        merge = store.merge_customers(other_id, first["customer_id"], "Fiktive Dublette.", self.path)
        again = self.submit(changed)
        self.assertEqual(again["status"], "identity_review")
        resolved = store.resolve_identity(again["id"], other_id, False, self.path)
        self.assertEqual(resolved["status"], "rejected")
        store.reverse_merge(merge, "Fiktive Korrektur.", self.path)
        self.assertTrue(store.merge_history(self.path)[0]["reversed_at"])

    def test_merge_rejects_overlapping_policies(self):
        first = self.submit()
        store.issue(first["id"], self.path)
        different = dict(DEMO_CUSTOMER, first_name="Berta", last_name="Muster", street="Zweiter Weg",
                         email="berta@example.invalid")
        second = self.submit(different)
        store.issue(second["id"], self.path)
        with self.assertRaises(ValueError):
            store.merge_customers(second["customer_id"], first["customer_id"], "Fiktive Prüfung.", self.path)

    def test_exact_is_assigned_and_historical_matches_require_confirmation(self):
        first = self.submit()
        exact = self.submit()
        self.assertEqual(exact["status"], "accepted")
        self.assertEqual(exact["customer_id"], first["customer_id"])
        self.assertEqual(store.identity_details(exact["id"], self.path)["candidates"][0]["match_kind"], "exact")
        store.change_customer(first["customer_id"], {"last_name": "Neuername"}, self.today,
                              "Fiktive Namensänderung.", self.path)
        historical = self.submit()
        self.assertEqual(historical["status"], "identity_review")
        self.assertEqual(store.identity_details(historical["id"], self.path)["candidates"][0]["match_kind"], "historical")

    def test_backdated_change_propagates_to_scheduled_changes(self):
        cid = self.submit()["customer_id"]
        middle = (today() + timedelta(days=10)).isoformat()
        store.change_customer(cid, {"street": "Zukunftsweg"}, self.future, "Geplanter Umzug.", self.path)
        known = utc_now()
        store.change_customer(cid, {"last_name": "Neuername"}, middle, "Namensänderung.", self.path)
        old = store.customer_versions(cid, self.future, known, self.path)["current"]
        new = store.customer_versions(cid, self.future, path=self.path)["current"]
        self.assertEqual(old["last_name"], "Beispiel")
        self.assertEqual(new["last_name"], "Neuername")
        self.assertEqual(new["street"], "Zukunftsweg")
