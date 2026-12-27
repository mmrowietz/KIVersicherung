"""Kündigung durch den Versicherer: Vorschlag, Entscheidung, Fristen und Abgrenzung zur Kundenkündigung."""
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from dunning_case import as_later_premium, dun
from holder_case import use_empty_store
import reasons
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.policies.change_reviews import TERMINATION
from backend.modules.policies.periods import months_later, one_year_later
from backend.modules.products import catalog
from backend.modules.products.demo_tariff import DEMO_VERSION, calculate_demo

SINGLE = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}


class InsurerCase(unittest.TestCase):
    later_premium = True

    def setUp(self):
        if self.later_premium:
            as_later_premium(self)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()
        self.start = today() + timedelta(days=30)
        app = store.submit(SINGLE, calculate_demo(SINGLE), str(self.start), customer=DEMO_CUSTOMER)
        self.app, self.customer = app["id"], app["customer_id"]
        self.pid = store.issue(self.app)["policy_id"]

    def day(self, offset):
        return str(self.start + timedelta(days=offset))

    def on(self, offset):
        """Verlegt den heutigen Tag auf einen Abstand zum Vertragsbeginn."""
        return patch.object(store.clock, "utc_now", return_value=self.day(offset) + "T12:00:00.000000+00:00")

    def default(self):
        """Beide Mahnstufen ab Fälligkeit am Vertragsbeginn. Die letzte Frist endet je nach Wochentag an Tag 34 bis 38."""
        self.assertEqual(dun(self.day(1), self.day(16)), [1, 1])

    def propose(self, offset=40):
        result = daily.run_proposals(self.day(offset))
        self.assertEqual(result["failed"], 0)
        return result["created"]

    def rows(self, sql, *params):
        with closing(store.open_store()) as db:
            return [dict(r) for r in db.execute(sql, params)]


class InsurerCancellationTests(InsurerCase):
    def test_proposal_only_after_the_last_deadline_and_never_cancels_by_itself(self):
        self.default()
        self.assertEqual((self.propose(33), self.propose(40), self.propose(41)), (0, 1, 0))
        self.assertEqual([p["policy_id"] for p in store.list_proposals(self.day(40))], [self.pid])
        self.assertEqual(store.list_proposals(self.day(40))[0]["earliest"], self.day(44))
        with self.on(42):
            self.assertEqual(store.policy_at(self.pid, self.day(50))["status"], "active")

    def test_approved_default_ends_contract_with_letter_and_credit(self):
        self.default()
        self.propose()
        with self.on(40):
            result = reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "tester")
            self.assertEqual((result["status"], result["cancelled_by"]), ("cancelled", "insurer"))
            self.assertEqual(store.list_proposals(), [])
            account = store.policy_account(self.pid)
        self.assertEqual([i["kind"] for i in account["invoices"]], ["premium", "credit"])
        self.assertGreater(Decimal(account["balance"]), 0)
        [letter] = self.rows("SELECT * FROM documents WHERE kind = 'cancellation'")
        self.assertIn("Wir kündigen den Vertrag", letter["content"])
        [entry] = self.rows(f"SELECT * FROM {TERMINATION.rows}")
        self.assertEqual((entry["kind"], entry["reason_code"], entry["outcome"], entry["recorded_by"]),
                         ("insurer_cancellation", "payment_default", "accepted", "tester"))
        [decision] = self.rows("SELECT * FROM termination_proposal_decisions")
        self.assertEqual((decision["outcome"], decision["request_id"]), ("approved", entry["id"]))

    def test_default_needs_completed_dunning_and_keeps_rejected_reviews(self):
        with self.on(10), self.assertRaisesRegex(ValueError, "abgeschlossene Mahnung"):
            reasons.insurer_cancel(self.pid, "payment_default", self.day(10), "tester")
        self.assertEqual([r["outcome"] for r in self.rows(f"SELECT * FROM {TERMINATION.rows}")], ["rejected"])
        self.assertEqual(self.rows("SELECT * FROM policy_versions WHERE change_key = 'cancellation'"), [])
        self.default()
        with self.on(40), self.assertRaisesRegex(ValueError, "frühestens"):
            reasons.insurer_cancel(self.pid, "payment_default", self.day(43), "tester")

    def test_payment_or_hold_blocks_proposal_and_decision(self):
        self.default()
        self.propose()
        with self.on(40):
            store.place_dunning_hold(self.pid, "Stundung", "tester")
            self.assertEqual(store.list_proposals(), [])
            with self.assertRaisesRegex(ValueError, "Mahnsperre"):
                reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "tester")
            store.release_dunning_hold(self.pid, "beendet", "tester")
            self.assertEqual(len(store.list_proposals()), 1)
            premium = store.policy_account(self.pid)["balance"]
            store.record_payment(self.pid, premium, self.day(40), "tester")
            self.assertEqual(store.list_proposals(), [])
            with self.assertRaisesRegex(ValueError, "abgeschlossene Mahnung"):
                reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "tester")

    def test_rejected_proposal_is_not_repeated(self):
        self.default()
        self.propose()
        with self.assertRaisesRegex(ValueError, "Begründung"):
            reasons.reject_proposal(self.pid, " ", "tester")
        reasons.reject_proposal(self.pid, "Ratenzahlung vereinbart", "tester")
        self.assertEqual((store.list_proposals(self.day(50)), self.propose(50)), ([], 0))
        with self.assertRaisesRegex(ValueError, "kein offener"):
            reasons.reject_proposal(self.pid, "nochmal", "tester")

    def test_no_proposal_for_an_already_cancelled_contract(self):
        self.default()
        with self.on(20):
            store.cancel(self.pid, self.day(60), reason="customer_request")
        self.assertEqual(self.propose(), 0)

    def test_parallel_decisions_cancel_once(self):
        self.default()
        self.propose()

        def decide(_):
            try:
                reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "tester")
                return True
            except ValueError:
                return False
        with self.on(40), ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(decide, range(4))), 1)
        self.assertEqual(len(self.rows("SELECT * FROM documents WHERE kind = 'cancellation'")), 1)

    def test_ordinary_cancellation_only_at_year_end_with_three_months_after_receipt(self):
        first, second = one_year_later(self.start), one_year_later(one_year_later(self.start))
        late = (first - self.start).days - 80
        while max(months_later(self.start + timedelta(days=late + 3), 3), self.start + timedelta(days=late + 93)) > first:
            late -= 1  # Das Schreiben gilt nach vier Tagen als zugegangen, danach drei Monate, mindestens 90 Tage.
        early = late - 1
        with self.on(early):
            for day in (first - timedelta(days=1), first + timedelta(days=1)):
                with self.assertRaises(ValueError):
                    reasons.insurer_cancel(self.pid, "insurer_ordinary", str(day), "tester")
        with self.on(late):
            with self.assertRaisesRegex(ValueError, f"frühestens zum {second}"):
                reasons.insurer_cancel(self.pid, "insurer_ordinary", str(first), "tester")
        with self.on(early):
            self.assertEqual({o["code"]: o["earliest"] for o in store.insurer_options(self.pid)}["insurer_ordinary"], str(first))
            reasons.insurer_cancel(self.pid, "insurer_ordinary", str(first), "tester")
        with self.on(early + 1):
            self.assertEqual(store.policy_at(self.pid, str(first))["status"], "cancelled")
            self.assertEqual(store.policy_at(self.pid, str(first - timedelta(days=1)))["status"], "active")
        self.assertEqual([i["kind"] for i in store.policy_account(self.pid)["invoices"]], ["premium"])

    def test_customer_can_neither_replace_nor_withdraw_an_insurer_cancellation(self):
        self.default()
        store.change_policy(self.pid, {"family": "Couple"}, self.day(200), "Heirat")
        with self.on(40):
            reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "tester")
            with self.assertRaisesRegex(ValueError, "bereits gekündigt"):
                store.cancel(self.pid, self.day(100), reason="customer_request")
            user = dict(USERS["customer"], customer_id=self.customer)
            handler = request(f"/api/customer/policies/{self.pid}/withdraw-cancellation", {"x": 1}, user)
            self.assertEqual(handler.status, 400, handler.wfile.getvalue())
        with self.on(41):
            self.assertEqual(store.policy_at(self.pid, self.day(50))["status"], "cancelled")
            handler = request(f"/api/internal/policies/{self.pid}/withdraw-cancellation", {"x": 1}, USERS["internal"])
            self.assertEqual(handler.status, 200, handler.wfile.getvalue())
        with self.on(42):
            self.assertEqual(store.policy_at(self.pid, self.day(50))["status"], "active")

    def test_customer_still_withdraws_own_cancellation_but_not_foreign_ones(self):
        store.cancel(self.pid, self.day(60), reason="customer_request")
        path = f"/api/customer/policies/{self.pid}/withdraw-cancellation"
        self.assertEqual(request(path, {"x": 1}, dict(USERS["customer"], customer_id="fremd")).status, 404)
        self.assertEqual(request(path, {"x": 1}, dict(USERS["customer"], customer_id=self.customer)).status, 200)

    def test_product_without_the_event_neither_proposes_nor_cancels(self):
        self.default()
        events = replace(DEMO_VERSION.business_events, codes=("application_withdrawal", "customer_cancellation"))
        key = ("phv-demo", "demo-2")
        with patch.dict(catalog.VERSIONS, {key: replace(DEMO_VERSION, business_events=events, renewal_rules=None, tariff_change_rules=None,
                                                          adjustment_rules=None, claim_rules=None)}):
            self.assertEqual(self.propose(), 0)
            self.assertEqual(store.insurer_options(self.pid), [])
            with self.on(40), self.assertRaisesRegex(ValueError, "nicht vorgesehen"):
                reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "tester")

    def test_api_is_internal_only(self):
        self.default()
        self.propose()
        base = f"policies/{self.pid}/"
        user = dict(USERS["customer"], customer_id=self.customer)
        for path, body in (("termination-proposals", None), (base + "insurer-cancellation", None),
                           (base + "insurer-cancellation", {"reason": "payment_default", "effective_at": self.day(44)}),
                           (base + "termination-proposal/reject", {"reason": "x"})):
            self.assertEqual(request("/api/customer/" + path, body, user).status, 404, path)
        with self.on(40):
            listed = request("/api/internal/termination-proposals", None, USERS["internal"]).json()["proposals"]
            self.assertEqual([p["policy_id"] for p in listed], [self.pid])
            options = request(f"/api/internal/{base}insurer-cancellation", None, USERS["internal"]).json()["options"]
            self.assertEqual({o["code"]: o["allowed"] for o in options}, {"payment_default": True, "first_premium_rescission": False, "insurer_ordinary": True,
                                                                              "insurer_after_claim": False})
            done = request(f"/api/internal/{base}insurer-cancellation",
                           {"reason": "payment_default", "effective_at": self.day(44), "justification": reasons.free(),
                            "preparation": reasons.of_contract(self.pid)["fingerprint"]}, USERS["internal"])
            self.assertEqual(done.status, 200, done.wfile.getvalue())
        self.assertEqual(self.rows("SELECT recorded_by FROM termination_proposal_decisions"), [{"recorded_by": "internal"}])


if __name__ == "__main__":
    unittest.main()
