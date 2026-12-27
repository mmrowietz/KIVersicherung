"""Zahlungsjournal, offene Posten und Zugriff auf Zahlungsstände."""
import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store
from backend.modules.billing import payments
from backend.modules.products.demo_tariff import calculate_demo

SINGLE = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
TODAY = today().isoformat()


class PaymentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()
        self.start = today() + timedelta(days=30)
        self.premium = Decimal(calculate_demo(SINGLE)["premium"])
        self.pid, self.customer = self.policy("Ada")

    def policy(self, name):
        app = store.submit(SINGLE, calculate_demo(SINGLE), str(self.start),
                           customer=dict(DEMO_CUSTOMER, first_name=name, last_name=name, street=name,
                                         email=name.lower() + "@example.test"))
        return store.issue(app["id"])["policy_id"], app["customer_id"]

    def pay(self, amount, invoice=None, policy=None):
        return store.record_payment(policy or self.pid, str(amount), TODAY, "tester", invoice)["id"]

    def account(self, today=None, policy=None):
        current = store.policy_account(policy or self.pid, today)
        opened = sum(Decimal(e["open"]) for e in current["invoices"] + current["payments"])
        self.assertEqual(opened, Decimal(current["balance"]), "Offene Posten und Saldo weichen ab.")
        self.assertEqual(Decimal(current["billed"]) - Decimal(current["paid"]), Decimal(current["balance"]))
        return current

    def test_partial_and_full_payment(self):
        self.assertEqual(self.account()["invoices"][0]["status"], "open")
        self.pay("10.00")
        current = self.account()
        self.assertEqual((current["invoices"][0]["status"], Decimal(current["balance"])), ("partial", self.premium - 10))
        self.pay(self.premium - 10)
        current = self.account()
        self.assertEqual((current["invoices"][0]["status"], current["balance"], current["credit"]),
                         ("settled", "0.00", "0.00"))
        self.assertEqual(len(current["allocations"]), 2)

    def test_overdue_starts_after_the_due_date(self):
        due = self.account()["invoices"][0]["due_date"]
        self.assertEqual(self.account(due)["overdue"], "0.00")
        late = self.account(str(date.fromisoformat(due) + timedelta(days=1)))
        self.assertEqual((late["invoices"][0]["status"], Decimal(late["overdue"])), ("overdue", self.premium))

    def test_overpayment_can_be_paid_out_only_once_and_only_up_to_the_credit(self):
        self.pay(self.premium + 20)
        self.assertEqual(self.account()["credit"], "20.00")
        with self.assertRaisesRegex(ValueError, "höchstens 20.00"):
            store.record_payout(self.pid, "20.01", TODAY, "tester", "Überzahlung")

        def pay_out(_):
            try:
                store.record_payout(self.pid, "20.00", TODAY, "tester", "Überzahlung")
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(pay_out, range(4))), 1)
        self.assertEqual(self.account()["balance"], "0.00")

    def test_chargeback_reopens_the_invoice_and_happens_once(self):
        payment = self.pay(self.premium)
        store.reverse_payment(self.pid, payment, "chargeback", TODAY, "tester", "Konto nicht gedeckt")
        current = self.account()
        self.assertEqual((current["invoices"][0]["status"], Decimal(current["balance"])), ("open", self.premium))
        self.assertEqual([(p["kind"], p["reversed"]) for p in current["payments"]],
                         [("receipt", True), ("chargeback", False)])
        with self.assertRaisesRegex(ValueError, "bereits"):
            store.reverse_payment(self.pid, payment, "correction", TODAY, "tester", "nochmal")
        with self.assertRaisesRegex(ValueError, "Gegenbuchung"):
            store.reverse_payment(self.pid, current["payments"][1]["id"], "correction", TODAY, "tester", "zurück")

    def test_chargeback_after_payout_claims_the_payout_back(self):
        payment = self.pay(self.premium + 20)
        store.record_payout(self.pid, "20.00", TODAY, "tester", "Überzahlung")
        store.reverse_payment(self.pid, payment, "chargeback", TODAY, "tester", "Konto nicht gedeckt")
        current = self.account()
        self.assertEqual(Decimal(current["balance"]), self.premium + 20)
        self.assertEqual(current["payments"][1]["open"], "20.00")

    def test_payment_for_the_wrong_contract_is_moved_by_counter_entry(self):
        other, _ = self.policy("Grace")
        payment = self.pay(self.premium)
        with self.assertRaisesRegex(ValueError, "nicht zu diesem Vertrag"):
            store.reverse_payment(other, payment, "correction", TODAY, "tester", "falsch")
        store.reverse_payment(self.pid, payment, "correction", TODAY, "tester", "Falscher Vertrag")
        self.pay(self.premium, policy=other)
        self.assertEqual(Decimal(self.account()["balance"]), self.premium)
        self.assertEqual(self.account(policy=other)["balance"], "0.00")

    def test_cancellation_credit_reduces_the_same_period_or_becomes_payable(self):
        store.cancel(self.pid, str(self.start + timedelta(days=100)), reason="customer_request")
        current = self.account()
        premium, credit = current["invoices"]
        self.assertEqual((credit["kind"], credit["status"], premium["status"]), ("credit", "settled", "partial"))
        self.assertEqual(Decimal(premium["open"]), self.premium + Decimal(credit["amount"]))
        self.pay(self.premium)
        self.assertEqual(Decimal(self.account()["credit"]), -Decimal(credit["amount"]))

    def test_given_invoice_first_then_oldest_due(self):
        invoices = [{"id": str(n), "number": str(n), "kind": "premium", "amount": "50.00", "currency": "EUR",
                     "recorded_at": f"2026-01-0{n}", "due_date": f"202{6 + n}-01-01", "period_from": str(n)}
                    for n in (1, 2, 3)]
        def allocate(target, amount):
            payment = {"id": "p", "amount": amount, "recorded_at": "2026-02-01", "effective_at": "2026-02-01",
                       "invoice_id": target, "related_payment_id": None}
            return [(a["charge_id"], a["amount"]) for a in payments._allocate(payments._entries(invoices, [payment]), {})]
        self.assertEqual(allocate(None, "60.00"), [("1", "50.00"), ("2", "10.00")])
        self.assertEqual(allocate("3", "60.00"), [("3", "50.00"), ("1", "10.00")])

    def allocate(self, charges, amount, day="2026-03-10", burdened=None):
        """``charges``: Kennung, Fälligkeit und Betrag. Liefert den ausgeglichenen Betrag je Forderung."""
        invoices = [{"id": key, "kind": "premium", "amount": value, "due_date": due, "recorded_at": f"2026-01-01T{n:02}", "period_from": due}
                    for n, (key, due, value) in enumerate(charges)]
        payment = {"id": "z", "amount": amount, "effective_at": day, "recorded_at": "2026-05-01", "invoice_id": None, "related_payment_id": None}
        return [(a["charge_id"], a["amount"]) for a in payments._allocate(payments._entries(invoices, [payment]), burdened or {})]

    def test_payment_without_target_follows_the_civil_code(self):
        a, b, c = ("a", "2026-01-01", "50.00"), ("b", "2026-02-01", "50.00"), ("c", "2026-04-01", "50.00")
        self.assertEqual(self.allocate([c, b, a], "120.00"), [("a", "50.00"), ("b", "50.00"), ("c", "20.00")])
        # Belastender, sobald etwa die letzte Mahnung ergangen ist, aber nicht schon vorher.
        self.assertEqual(self.allocate([a, b], "60.00", burdened={"b": "2026-03-01"}), [("b", "50.00"), ("a", "10.00")])
        self.assertEqual(self.allocate([a, b], "60.00", burdened={"b": "2026-03-11"}), [("a", "50.00"), ("b", "10.00")])
        # Eine noch nicht fällige Forderung kommt auch dann zuletzt, wenn sie belastender ist.
        self.assertEqual(self.allocate([c, a], "60.00", burdened={"c": "2026-01-01"}), [("a", "50.00"), ("c", "10.00")])

    def test_equal_claims_share_a_payment_by_amount(self):
        due = "2026-01-01"
        self.assertEqual(self.allocate([("a", due, "100.00"), ("b", due, "50.00")], "30.00"), [("a", "20.00"), ("b", "10.00")])
        self.assertEqual(self.allocate([("a", due, "10.00"), ("b", due, "10.00"), ("c", due, "10.00")], "10.00"),
                         [("a", "3.34"), ("b", "3.33"), ("c", "3.33")])
        self.assertEqual(self.allocate([("a", due, "0.01"), ("b", due, "0.01"), ("c", due, "0.01")], "0.02"), [("a", "0.01"), ("b", "0.01")])

    def test_invalid_input_is_rejected_without_a_booking(self):
        for amount in ("0", "0.00", "-5", "1.234", "1,50", "NaN", "1e3", 5, None, "٥"):
            with self.assertRaises(ValueError, msg=amount):
                store.record_payment(self.pid, amount, TODAY, "tester")
        with self.assertRaisesRegex(ValueError, "Zukunft"):
            store.record_payment(self.pid, "5", str(today() + timedelta(days=2)), "tester")
        with self.assertRaisesRegex(ValueError, "Rechnung"):
            store.record_payment(self.pid, "5", TODAY, "tester", "unbekannt")
        with self.assertRaisesRegex(ValueError, "Police"):
            store.record_payment("unbekannt", "5", TODAY, "tester")
        payment = self.pay(self.premium + 5)
        with self.assertRaisesRegex(ValueError, "Begründung"):
            store.record_payout(self.pid, "5", TODAY, "tester", " ")
        with self.assertRaisesRegex(ValueError, "vor der ursprünglichen"):
            store.reverse_payment(self.pid, payment, "correction", str(today() - timedelta(days=1)), "tester", "x")
        self.assertEqual(len(self.account()["payments"]), 1)

    def test_bookings_cannot_be_changed_in_the_database(self):
        payment = self.pay("5.00")
        with closing(store.open_store()) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE payments SET amount = '6.00' WHERE id = ?", (payment,))
            row = db.execute("SELECT * FROM payments").fetchone()
        self.assertTrue(row["technical_valid_from"])
        self.assertEqual((row["business_valid_from"], row["recorded_by"]), (TODAY, "tester"))

    def test_api_books_internally_and_hides_internal_details_from_customers(self):
        base = f"policies/{self.pid}/"
        def call(area, path, body=None, status=200, customer=None):
            handler = request(f"/api/{area}/{path}", body, dict(USERS[area], customer_id=customer))
            self.assertEqual(handler.status, status, handler.wfile.getvalue())
            return handler.json()
        payment = call("internal", base + "payments",
                       {"amount": str(self.premium + 5), "effective_at": TODAY, "reference": "intern-1"})["payment"]
        self.assertEqual(payment["recorded_by"], "internal")
        call("internal", base + "payouts", {"amount": "5.00", "effective_at": TODAY, "reason": "Überzahlung"})
        call("internal", base + f"payments/{payment['id']}/reverse",
             {"kind": "chargeback", "effective_at": TODAY, "reason": "Bankhinweis"})
        call("internal", base + "payments", {"amount": "5", "effective_at": TODAY, "recorded_by": "x"}, 400)
        call("internal", "policies/unbekannt/account", status=404)
        self.assertEqual(len(call("internal", base + "account")["account"]["payments"]), 3)

        own = request(f"/api/customer/{base}account", None, dict(USERS["customer"], customer_id=self.customer))
        self.assertEqual((own.status, len(own.json()["account"]["payments"])), (200, 3))
        for secret in ("Bankhinweis", "intern-1", "recorded_by", "reason", "reference"):
            self.assertNotIn(secret, own.wfile.getvalue().decode())
        _, other = self.policy("Grace")
        call("customer", base + "account", status=404, customer=other)
        for path in ("payments", "payouts", f"payments/{payment['id']}/reverse"):
            call("customer", base + path, {"amount": "5", "effective_at": TODAY}, 404, self.customer)


if __name__ == "__main__":
    unittest.main()
