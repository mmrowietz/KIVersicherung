"""Nicht gezahlter Erstbeitrag: Rücktritt nach § 37 VVG statt Kündigung nach § 38 VVG."""
import unittest
from contextlib import closing
from datetime import timedelta
from decimal import Decimal

from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from dunning_case import dun
from test_versichererkuendigung import SINGLE, InsurerCase
import reasons
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.products.demo_tariff import calculate_demo

EVENT = "first_premium_rescission"


class RescissionCase(InsurerCase):
    later_premium = False

    def rescind(self, offset=40, deliver=True):
        self.default()
        self.propose()
        with self.on(offset):
            result = reasons.insurer_cancel(self.pid, EVENT, self.day(0), "tester")
            if deliver:
                daily.run_deliveries(self.day(offset))
        return result

    def account(self, offset):
        with self.on(offset):
            return store.policy_account(self.pid)

    def pay(self, amount, offset, effective):
        with self.on(offset):
            return store.record_payment(self.pid, str(amount), self.day(effective), "tester")

    def options(self, offset=40):
        with self.on(offset):
            return {option["code"]: option for option in store.insurer_options(self.pid)}


class RescissionTests(RescissionCase):
    def test_first_premium_leads_to_a_rescission_and_never_to_a_cancellation(self):
        self.default()
        self.assertEqual(self.propose(), 1)
        [proposal] = store.list_proposals(self.day(40))
        self.assertEqual((proposal["code"], proposal["retroactive"], proposal["earliest"]), (EVENT, True, self.day(0)))
        options = self.options()
        self.assertEqual((options[EVENT]["allowed"], options["payment_default"]["allowed"]), (True, False))
        with self.on(40), self.assertRaisesRegex(ValueError, "Folgebeitrag"):
            reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "tester")

    def test_contract_never_existed_and_no_premium_is_owed(self):
        result = self.rescind()
        self.assertEqual((result["status"], result["cancelled_by"]), ("cancelled", "insurer"))
        with self.on(41):
            for offset in (0, 20, 100):
                self.assertEqual(store.policy_at(self.pid, self.day(offset))["status"], "cancelled", offset)
        account = self.account(41)
        self.assertEqual((Decimal(account["balance"]), Decimal(account["credit"])), (0, 0))
        self.assertEqual(sum(Decimal(entry["amount"]) for entry in account["invoices"]), 0)
        letter, = self.rows("SELECT title, content FROM documents WHERE kind = 'cancellation'")
        for text in ("Rücktritt vom Vertrag", "entfällt der Vertrag ab Beginn", "Einen Beitrag schulden Sie nicht", "nicht zu vertreten"):
            self.assertIn(text, letter["title"] + letter["content"])
        self.assertNotIn("§ 38", letter["content"])

    def test_part_payment_becomes_credit(self):
        self.pay("5.00", 0, 0)
        self.rescind()
        self.assertEqual(self.account(41)["credit"], "5.00")

    def test_rescission_only_from_the_start_of_the_contract(self):
        self.default()
        with self.on(40), self.assertRaisesRegex(ValueError, "ab Vertragsbeginn"):
            reasons.insurer_cancel(self.pid, EVENT, self.day(44), "tester")
        with self.on(40):
            self.assertEqual(store.policy_at(self.pid, self.day(50))["status"], "active")

    def test_needs_dunning_and_stops_with_the_payment(self):
        with self.on(10), self.assertRaisesRegex(ValueError, "abgeschlossener Mahnung"):
            reasons.insurer_cancel(self.pid, EVENT, self.day(0), "tester")
        self.default()
        self.propose()
        self.pay(self.account(40)["balance"], 40, 40)
        self.assertEqual(store.list_proposals(self.day(40)), [])
        with self.on(41), self.assertRaisesRegex(ValueError, "abgeschlossener Mahnung"):
            reasons.insurer_cancel(self.pid, EVENT, self.day(0), "tester")

    def test_payment_before_receipt_makes_it_void(self):
        self.rescind()
        premium = calculate_demo(SINGLE)["premium"]
        self.assertIsNone(self.account(41)["cure"], "Nach dem Rücktritt wird keine Zahlung mehr verlangt.")
        booking = self.pay(premium, 42, 40)
        self.assertEqual(booking["cure"]["outcome"], "reinstated")
        with self.on(43):
            self.assertEqual(store.policy_at(self.pid, self.day(100))["status"], "active")
        self.assertEqual(Decimal(self.account(43)["balance"]), 0)

    def test_later_payment_does_not_restore_the_contract(self):
        self.rescind()
        self.pay(calculate_demo(SINGLE)["premium"], 42, 41)
        with self.on(43):
            self.assertNotEqual(store.policy_at(self.pid, self.day(100))["status"], "active")
        self.assertEqual(self.account(43)["credit"], calculate_demo(SINGLE)["premium"])

    def test_insured_claim_blocks_until_it_is_rejected(self):
        self.default()
        with self.on(39):
            claim = store.report_claim(self.pid, {"occurred_on": self.day(10), "description": "Vase", "location": None,
                                                  "items": [{"damage_kind": "property_damage", "description": "Vase"}]}, "tester")
        with self.on(40):
            self.assertEqual(store.list_proposals(), [])
            with self.assertRaisesRegex(ValueError, "versicherten Schaden"):
                reasons.insurer_cancel(self.pid, EVENT, self.day(0), "tester")
            claim = store.start_claim_review(claim["id"], "anna")
            item = claim["items"][0]
            if item["finding"]["outcome"] == "review":
                claim = store.confirm_claim_coverage(claim["id"], 1, item["assessment_id"], [item["coverage_id"]], "Geprüft", "anna")
            reasons.decide_claim(claim["id"], [{"position": 1, "assessment_id": claim["items"][0]["assessment_id"], "outcome": "rejected",
                                              "reason": "Erster Beitrag nicht gezahlt"}], "anna")
        with self.on(41):
            self.assertEqual(reasons.insurer_cancel(self.pid, EVENT, self.day(0), "tester")["status"], "cancelled")

    def test_final_notice_names_the_rescission(self):
        self.default()
        letter = self.rows("SELECT content FROM documents WHERE kind = 'dunning' ORDER BY rowid")[-1]["content"]
        self.assertIn("zurücktreten", letter)
        self.assertNotIn("wird diese unwirksam", letter)

    def test_proposal_of_the_former_rule_is_shown_as_a_rescission(self):
        self.default()
        [case] = self.rows("SELECT id FROM dunning_cases")
        with closing(store.open_store()) as db, db:
            db.execute("INSERT INTO termination_proposals (policy_id, case_id, event_code, ruleset, recorded_at, effective_at) VALUES (?, ?, 'payment_default', "
                       "'termination-proposal-demo-v1', ?, ?)", (self.pid, case["id"], self.day(40) + "T06:00:00.000000+00:00", self.day(40)))
        self.assertEqual(self.propose(41), 0)
        self.assertEqual([entry["code"] for entry in store.list_proposals(self.day(41))], [EVENT])

    def test_route_accepts_the_rescission(self):
        self.default()
        with self.on(40):
            done = request(f"/api/internal/policies/{self.pid}/insurer-cancellation", {
                "reason": EVENT, "effective_at": self.day(0), "justification": reasons.free(), "preparation": reasons.of_contract(self.pid)["fingerprint"]}, USERS["internal"])
        self.assertEqual(done.status, 200, done.wfile.getvalue())


class LaterInstallmentTests(RescissionCase):
    def setUp(self):
        super().setUp()
        app = store.submit(SINGLE, calculate_demo(SINGLE), str(self.start), payment_frequency="monthly", customer=dict(
            DEMO_CUSTOMER, first_name="Berta", last_name="Berta", street="Berta", email="berta@example.test"))
        self.pid = store.issue(app["id"])["policy_id"]

    def test_only_a_later_installment_allows_the_cancellation(self):
        first = self.rows("SELECT i.amount FROM invoice_installments i JOIN invoices v ON v.id = i.invoice_id WHERE v.policy_id = ? ORDER BY i.due_date", self.pid)[0]
        self.pay(first["amount"], 0, 0)
        due = (self.start.replace(day=1) + timedelta(days=62)).replace(day=1)  # Spätestens dann ist die zweite Rate fällig
        offset = (due - self.start).days
        dun(self.day(offset + 1), self.day(offset + 16))
        options = self.options(offset + 45)
        self.assertEqual((options["payment_default"]["allowed"], options[EVENT]["allowed"]), (True, False), options)


if __name__ == "__main__":
    unittest.main()
