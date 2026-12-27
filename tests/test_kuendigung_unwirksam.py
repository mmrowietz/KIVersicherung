"""Zahlung nach einer Kündigung wegen Zahlungsverzugs: Der Vertrag besteht ohne Einwirkung von Mitarbeitenden fort."""
import sqlite3
import unittest
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from test_versichererkuendigung import SINGLE, InsurerCase
import reasons
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.policies.periods import _holidays, month_after_receipt, next_working_day
from backend.modules.products.demo_tariff import calculate_demo


class PeriodTests(unittest.TestCase):
    def test_deadline_moves_to_the_next_working_day(self):
        for day, expected in (("2026-04-03", "2026-04-07"), ("2026-12-25", "2026-12-28"), ("2027-05-06", "2027-05-07"),
                              ("2027-05-15", "2027-05-18"), ("2026-10-31", "2026-11-02"), ("2027-02-03", "2027-02-03")):
            self.assertEqual(str(next_working_day(date.fromisoformat(day))), expected)
        self.assertEqual(len(_holidays(2027)), 9)

    def test_month_starts_after_the_receipt(self):
        self.assertEqual(month_after_receipt(date(2027, 1, 31)), date(2027, 3, 1))  # 28. Februar ist ein Sonntag.
        self.assertEqual(month_after_receipt(date(2027, 2, 9)), date(2027, 3, 9))


class CureTests(InsurerCase):
    def cancelled(self, deliver=True):
        """Kündigung an Tag 40 zu Tag 44, das Schreiben ist am selben Tag zugestellt."""
        self.default()
        self.propose()
        with self.on(40):
            reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "tester")
            if deliver:
                daily.run_deliveries(self.day(40))
        self.last = (month_after_receipt(self.start + timedelta(days=40)) - self.start).days

    def cure(self, offset):
        with self.on(offset):
            return store.policy_account(self.pid)["cure"]

    def pay(self, amount, offset, effective=None):
        with self.on(offset):
            return store.record_payment(self.pid, str(amount), self.day(offset if effective is None else effective), "tester")

    def status(self, offset=200):
        return store.policy_at(self.pid, self.day(offset))["status"]

    def seen(self, offset):
        with self.on(offset):
            return self.status()

    def test_letter_names_amount_and_consequence(self):
        self.cancelled()
        letter, = self.rows("SELECT content FROM documents WHERE kind = 'cancellation'")
        premium = calculate_demo(SINGLE)["premium"]
        self.assertIn(f"innerhalb eines Monats nach Zugang dieses Schreibens {premium} EUR zahlen", letter["content"])
        cure = self.cure(41)
        self.assertEqual((cure["amount"], cure["status"], cure["deadline"]), (premium, "open", self.day(self.last)))
        self.assertEqual(self.cure(self.last + 1)["status"], "expired")

    def test_timely_payment_restores_the_contract_and_the_account(self):
        self.cancelled()
        booking = self.pay(self.cure(41)["amount"], self.last)
        self.assertEqual(booking["cure"]["outcome"], "reinstated")
        with self.on(self.last + 1):
            self.assertEqual(self.status(), "active")
            account = store.policy_account(self.pid)
        self.assertEqual((account["balance"], account["credit"], account["cure"]["status"]), ("0.00", "0.00", "reinstated"))
        self.assertEqual([i["kind"] for i in account["invoices"]], ["premium", "credit", "adjustment"])
        self.assertEqual(account["dunning"]["cases"][0]["status"], "ended")
        letter, = self.rows("SELECT * FROM documents WHERE kind = 'reinstatement'")
        self.assertIn("ist damit unwirksam", letter["content"])
        version, = self.rows("SELECT * FROM policy_versions WHERE change_code = 'payment_default_cure'")
        self.assertEqual(version["operation"], "withdraw")
        with self.on(self.last + 1):
            daily.run_events(self.day(self.last + 1))
        self.assertEqual(self.rows("SELECT * FROM action_decisions WHERE outcome = 'manual_review'"), [])

    def test_only_the_full_amount_counts(self):
        self.cancelled()
        amount = Decimal(self.cure(41)["amount"])
        self.assertNotIn("cure", self.pay(amount - 10, 42))
        self.assertEqual((self.seen(43), self.cure(43)["paid"]), ("cancelled", str(amount - 10)))
        self.assertEqual(self.pay(10, 44)["cure"]["outcome"], "reinstated")
        self.assertEqual(self.seen(45), "active")

    def test_payment_after_the_deadline_changes_nothing(self):
        self.cancelled()
        late = self.last + 1
        self.assertNotIn("cure", self.pay(self.cure(41)["amount"], late))
        self.assertEqual((self.seen(late + 1), self.cure(late + 1)["status"]), ("cancelled", "expired"))

    def test_day_of_payment_counts_not_the_day_of_booking(self):
        self.cancelled()
        self.assertEqual(self.pay(self.cure(41)["amount"], self.last + 5, self.last)["cure"]["outcome"], "reinstated")

    def test_deadline_waits_for_the_delivery(self):
        self.cancelled(deliver=False)
        self.assertEqual((self.cure(150)["deadline"], self.cure(150)["status"]), (None, "open"))
        self.assertEqual(self.pay(self.cure(41)["amount"], 150)["cure"]["outcome"], "reinstated")

    def test_reversed_and_paid_out_amounts_do_not_count(self):
        self.cancelled()
        amount = Decimal(self.cure(41)["amount"])
        first = self.pay(amount - 1, 42)
        with self.on(43):
            store.reverse_payment(self.pid, first["id"], "chargeback", self.day(43), "tester", "Rückgabe")
        self.assertNotIn("cure", self.pay(amount - 1, 44))
        with self.on(45):
            store.record_payout(self.pid, store.policy_account(self.pid)["credit"], self.day(45), "tester", "Guthaben")
        self.assertNotIn("cure", self.pay(1, 46))
        self.assertEqual(self.seen(47), "cancelled")

    def test_chargeback_keeps_the_contract_and_starts_dunning_again(self):
        self.cancelled()
        payment = self.pay(self.cure(41)["amount"], 42)
        with self.on(50):
            store.reverse_payment(self.pid, payment["id"], "chargeback", self.day(50), "tester", "Rücklastschrift")
        self.assertEqual(self.seen(51), "active")
        self.assertEqual(daily.run_dunning(self.day(51))["created"], 1)
        with self.on(52):
            self.assertEqual([c["status"] for c in store.policy_account(self.pid)["dunning"]["cases"]], ["ended", "running"])

    def test_customers_own_cancellation_applies_again(self):
        self.default()
        with self.on(39):
            store.cancel(self.pid, self.day(100), reason="customer_request")
        with self.on(40):
            reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "tester")
            daily.run_deliveries(self.day(40))
        self.assertEqual(self.pay(self.cure(41)["amount"], 42)["cure"]["outcome"], "reinstated")
        with self.on(43):
            self.assertEqual((self.status(99), self.status(100)), ("active", "cancelled"))
            daily.run_events(self.day(43))
        letter, = self.rows("SELECT content FROM documents WHERE kind = 'reinstatement'")
        self.assertIn(f"Ihre eigene Kündigung zum {self.day(100)} gilt weiter", letter["content"])
        self.assertEqual(self.rows("SELECT * FROM action_decisions WHERE outcome = 'manual_review'"), [])

    def test_other_contract_blocks_and_the_payment_stays(self):
        self.cancelled()
        with self.on(42):
            app = store.submit(SINGLE, calculate_demo(SINGLE), self.day(60), customer=DEMO_CUSTOMER)
            store.issue(app["id"])
        amount = self.cure(43)["amount"]
        result = self.pay(amount, 43)
        self.assertEqual(result["cure"]["outcome"], "blocked")
        self.assertEqual(self.seen(44), "cancelled")
        internal = self.cure(44)
        self.assertEqual((internal["status"], bool(internal["reason"])), ("blocked", True))
        self.assertEqual(len(self.rows("SELECT * FROM payments")), 1)
        with self.on(44):
            own = request(f"/api/customer/policies/{self.pid}/account", None, dict(USERS["customer"], customer_id=self.customer))
        self.assertNotIn("reason", own.json()["account"]["cure"])

    def test_failure_leaves_neither_payment_nor_change(self):
        self.cancelled()
        amount = self.cure(41)["amount"]
        with patch("backend.modules.documents.service.create_cure_document", side_effect=RuntimeError("Abbruch")), \
                self.assertRaises(RuntimeError):
            self.pay(amount, 42)
        self.assertEqual((self.rows("SELECT * FROM payments"), self.rows("SELECT * FROM cancellation_cure_results")), ([], []))
        self.assertEqual(self.seen(43), "cancelled")

    def test_other_cancellations_and_withdrawn_ones_offer_nothing(self):
        self.cancelled()
        with self.on(41):
            store.withdraw_cancellation(self.pid)
        self.assertIsNone(self.cure(42))
        self.assertNotIn("cure", self.pay("70.00", 42))
        self.assertEqual(len(self.rows("SELECT * FROM policy_versions WHERE change_code = 'payment_default_cure'")), 0)

    def test_records_are_final(self):
        self.cancelled()
        self.pay(self.cure(41)["amount"], 42)
        for table in ("cancellation_cures", "cancellation_cure_results"):
            with closing(store.open_store()) as db, self.assertRaisesRegex(sqlite3.IntegrityError, "final"):
                db.execute(f"UPDATE {table} SET recorded_at = 'x'")


if __name__ == "__main__":
    unittest.main()
