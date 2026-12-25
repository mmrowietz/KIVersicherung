import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from business_time import today
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store, withdrawal_store
from backend.jobs import daily
from backend.modules.products.demo_tariff import calculate_demo, DEMO_VERSION
from backend.modules.products.termination_terms import TerminationTerms


class TerminationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "terms.db"
        use_empty_store(self.path)
        self.today = today()
        self.day = lambda n: (self.today + timedelta(days=n)).isoformat()
        self.stamp = lambda n: self.day(n) + "T12:00:00.000000+00:00"
        self.inputs = dict(postal_code="10115", age=35, family="Single", children=0)

    def submit(self):
        return store.submit(self.inputs, calculate_demo(self.inputs), self.day(0), self.path, customer=DEMO_CUSTOMER)

    def issued(self):
        """Vertrag mit zugestelltem Versicherungsschein samt Belehrung."""
        app = self.submit()
        store.issue(app["id"], self.path)
        self.assertEqual(daily.run_deliveries(self.day(0), self.path)["failed"], 0)
        return app

    def test_withdrawal_boundary_and_prevents_issue(self):
        with patch.object(store.clock, "utc_now", return_value=self.stamp(0)):
            app = self.submit()
        with patch.object(store.clock, "utc_now", return_value=self.stamp(40)):  # Ohne Vertrag läuft keine Frist.
            result = store.revoke_application(app["id"], "customer_request", self.path)
        self.assertEqual(result["outcome"], "accepted")
        with self.assertRaises(ValueError):
            store.issue(app["id"], self.path)
        self.assertEqual(store.list_applications(self.path)[0]["status"], "revoked")
        self.assertEqual(len(store.termination_history(app["id"], self.path)), 1)

    def test_late_withdrawal_is_recorded_without_changing_status(self):
        with patch.object(store.clock, "utc_now", return_value=self.stamp(0)):
            app = self.issued()
        with patch.object(store.clock, "utc_now", return_value=self.stamp(30)):
            result = store.revoke_application(app["id"], "customer_request", self.path)
        self.assertEqual(result["outcome"], "rejected")
        self.assertEqual(store.list_applications(self.path)[0]["status"], "issued")
        self.assertEqual(store.termination_history(app["id"], self.path)[0]["ruleset"], result["ruleset"])

    def test_issued_revocation_supersedes_changes_and_releases_contract_limit(self):
        app = self.submit()
        pid = store.issue(app["id"], self.path)["policy_id"]
        store.change_policy(pid, {"family": "Couple"}, self.day(20), "Heirat", self.path)
        before = store.utc_now()
        result = store.revoke_application(app["id"], "customer_request", self.path)
        self.assertEqual(result["outcome"], "accepted")
        self.assertEqual(store.policy_at(pid, self.day(25), path=self.path)["status"], "revoked")
        self.assertEqual(store.policy_at(pid, self.day(25), before, self.path)["inputs"]["family"], "Couple")
        with self.assertRaises(ValueError):
            store.cancel(pid, self.day(30), self.path, reason="customer_request")
        second = self.submit()
        self.assertEqual(second["customer_id"], app["customer_id"])
        self.assertEqual(store.issue(second["id"], self.path)["status"], "active")

    def test_cancellation_notice_and_backdating_boundaries(self):
        app = self.submit()
        pid = store.issue(app["id"], self.path)["policy_id"]
        with patch.object(store.clock, "utc_now", return_value=self.stamp(0)):
            with self.assertRaises(ValueError):
                store.cancel(pid, self.day(13), self.path, reason="customer_request")
            store.cancel(pid, self.day(14), self.path, reason="customer_request")
        history = store.termination_history(app["id"], self.path)
        self.assertEqual([r["outcome"] for r in history], ["rejected", "accepted"])
        terms = DEMO_VERSION.termination_terms
        self.assertTrue(terms.cancellation_allowed(self.stamp(30), self.day(0)))
        self.assertFalse(terms.cancellation_allowed(self.stamp(31), self.day(0)))

    def test_product_version_controls_deadlines(self):
        terms = TerminationTerms("other", 20, 3, 0)
        with patch.object(store.clock, "utc_now", return_value=self.stamp(0)):
            app = self.issued()
        with patch.object(withdrawal_store, "product_version", return_value=replace(DEMO_VERSION, termination_terms=terms)):
            with patch.object(store.clock, "utc_now", return_value=self.stamp(24)):  # Zugang nach vier Tagen, danach 20 statt 14 Tage Frist.
                self.assertEqual(store.revoke_application(app["id"], "customer_request", self.path)["outcome"], "accepted")

    def test_contract_limit_remains_active_after_endorsement(self):
        app = self.submit()
        pid = store.issue(app["id"], self.path)["policy_id"]
        store.change_policy(pid, {"family": "Couple"}, self.day(2), "Heirat", self.path)
        other = self.submit()
        self.assertEqual(other["customer_id"], app["customer_id"])
        self.assertEqual(other["status"], "rejected")
