"""Kündigung durch den Kunden nach einem Schaden und Rücknahme der eigenen Kündigung."""
import sqlite3
import threading
import unittest
from contextlib import closing, nullcontext
from dataclasses import replace
from datetime import date, timedelta
from unittest.mock import patch

from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from test_schadenzahlung import PaymentCase
from test_todesfall import CONTACT
import reasons
from backend.database import applications as store
from backend.database import settlement
from backend.modules.policies.change_reviews import TERMINATION
from backend.modules.policies.periods import month_after_receipt, one_year_later
from backend.modules.products import catalog
from backend.modules.products.demo_tariff import DEMO_VERSION, calculate_demo

KEY = ("phv-demo", "demo-2")


class CustomerCase(PaymentCase):
    """Der Vertrag läuft seit 200 Tagen, heute ist Tag 200."""
    def setUp(self):
        super().setUp()
        self.today = self.day(200)
        self.until = month_after_receipt(date.fromisoformat(self.today) + timedelta(days=4))
        self.year_end = one_year_later(self.start)

    def at(self, day):
        """Heute gilt die echte Uhr, sonst lägen spätere Schreibvorgänge vor früheren."""
        return nullcontext() if day == getattr(self, "today", None) else super().at(day)

    def policy(self, day=None):
        with self.at(day or self.today):
            return next(p for p in store.list_policies(self.ada) if p["id"] == self.pid)

    def right(self, day=None):
        return self.policy(day)["claim_termination"]

    def cancel(self, effective=None, day=None, **options):
        with self.at(day or self.today):
            return store.cancel_after_claim(self.pid, str(effective or self.day(201)), customer_id=self.ada, actor="kunde", **options)

    def withdraw(self, day=None, by_customer=True):
        with self.at(day or self.today):
            return store.withdraw_cancellation(self.pid, by_customer=by_customer, actor="kunde")

    def checks(self, code):
        return self.rows("SELECT * FROM change_reviews WHERE change_code = ? ORDER BY rowid", code)

    def balance(self):
        return sum(float(i["amount"]) for i in self.rows("SELECT amount FROM invoices"))


class AfterClaimTests(CustomerCase):
    def test_right_starts_with_a_decision(self):
        self.assertIsNone(self.right())
        claim = self.reviewed()
        self.assertIsNone(self.right())
        with self.assertRaisesRegex(ValueError, "über keinen Schaden entschieden"):
            self.cancel()
        self.decide(claim)
        self.assertEqual(self.right(), {"decided_on": self.today, "terminable_until": str(self.until), "earliest": self.day(201),
                                        "latest": str(self.year_end)})

    def test_rejected_claims_count_and_closed_ones_do_not(self):
        closed = self.reviewed()
        self.decide(closed, self.entry(closed, outcome="closed", amount=None))
        self.assertIsNone(self.right())
        rejected = self.reviewed(text="Anderer Schaden")
        self.decide(rejected, self.entry(rejected, outcome="rejected", amount=None))
        self.assertIsNotNone(self.right())

    def test_right_survives_a_replaced_decision(self):
        self.assign(self.decided())  # Die Entscheidung entfällt, die Mitteilung darüber ist aber zugegangen.
        self.assertIsNotNone(self.right())

    def test_last_day_counts_and_the_next_does_not(self):
        self.decided()
        after = self.until + timedelta(days=1)
        self.assertIsNone(self.right(str(after)))
        with self.assertRaisesRegex(ValueError, f"am {self.until} abgelaufen"):
            self.cancel(after + timedelta(days=1), str(after))
        self.cancel(self.until + timedelta(days=1), str(self.until))
        self.assertEqual([(r["outcome"], r["deadline"], r["ruleset"], r["recorded_by"]) for r in self.checks("customer_after_claim")],
                         [(outcome, str(self.until), "phv-termination-demo-v3", "kunde") for outcome in ("rejected", "accepted")])

    def test_earliest_and_latest_day(self):
        self.decided()
        for day in (self.today, self.year_end + timedelta(days=1)):
            with self.assertRaisesRegex(ValueError, f"vom {self.day(201)} bis zum {self.year_end}"):
                self.cancel(day)
        self.cancel(self.year_end)
        self.cancel()  # Ein früheres Ende ersetzt das spätere.
        self.assertEqual((store.policy_at(self.pid, self.day(200))["status"], store.policy_at(self.pid, self.day(201))["status"]),
                         ("active", "cancelled"))
        self.assertIsNone(self.right())
        with self.assertRaisesRegex(ValueError, "steht bereits fest"):
            self.cancel(self.day(210))

    def test_premium_is_settled_and_letter_confirms(self):
        self.decided()
        self.cancel()
        self.assertAlmostEqual(self.balance(), float(self.premium) * 201 / (self.year_end - self.start).days, delta=0.01)
        letter = self.rows("SELECT content FROM documents WHERE kind = 'cancellation'")[0]["content"]
        self.assertIn("nach einem Schaden", letter)
        self.assertIn(self.day(201), letter)

    def test_only_the_current_holder_with_an_own_claim(self):
        self.decided()
        berta = self.change(self.day(201))
        with self.at(self.day(202)):
            policy = next(p for p in store.list_policies(berta) if p["id"] == self.pid)
            self.assertIsNone(policy["claim_termination"])
            with self.assertRaisesRegex(ValueError, "über keinen Schaden"):
                store.cancel_after_claim(self.pid, self.day(203), customer_id=berta)
        self.assertIsNone(self.right(self.day(202)))

    def test_insurer_cancellation_and_death_stay(self):
        self.decided()
        reasons.insurer_cancel(self.pid, "insurer_ordinary", str(self.year_end), "tester")
        self.assertIsNone(self.right())
        with self.assertRaisesRegex(ValueError, "Versicherer hat den Vertrag bereits gekündigt"):
            self.cancel()
        self.withdraw(by_customer=False)
        self.assertIsNotNone(self.right())
        store.report_death(self.ada, self.today, "Anruf", CONTACT, "tester")
        with self.assertRaises(ValueError):
            self.cancel()

    def test_product_may_grant_more_time(self):
        self.decided()
        own = replace(DEMO_VERSION, termination_terms=replace(DEMO_VERSION.termination_terms, version="lang-v1", claim_cancellation_months=3))
        with patch.dict(catalog.VERSIONS, {KEY: own}):
            until = month_after_receipt(date.fromisoformat(self.today) + timedelta(days=4), 3)
            self.assertEqual(self.right()["terminable_until"], str(until))
            self.cancel(until + timedelta(days=1), str(until))
        self.assertEqual(self.checks("customer_after_claim")[0]["ruleset"], "lang-v1")

    def test_failure_and_repetition_leave_one_cancellation(self):
        self.decided()
        with patch.object(settlement, "settle", side_effect=RuntimeError("Abbruch")), self.assertRaises(RuntimeError):
            self.cancel()
        self.assertEqual((self.checks("customer_after_claim"), self.policy()["cancelled_to"]), ([], None))
        results = []

        def attempt():
            try:
                results.append(store.cancel_after_claim(self.pid, self.day(201), customer_id=self.ada)["effective_at"])
            except ValueError as error:
                results.append(str(error))
        threads = [threading.Thread(target=attempt) for _ in range(3)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(results), sorted([self.day(201)] + ["Das Vertragsende steht bereits fest."] * 2))
        self.assertEqual(len(self.rows("SELECT 1 FROM documents WHERE kind = 'cancellation'")), 1)


class WithdrawalTests(CustomerCase):
    def test_contract_continues_unchanged(self):
        before = self.balance()
        store.cancel(self.pid, self.day(260), reason="customer_request")
        self.assertEqual(self.policy()["cancellation_withdrawable_until"], self.day(259))
        self.withdraw()
        policy = self.policy()
        self.assertEqual((policy["cancelled_to"], policy["cancellation_withdrawable_until"], self.balance()), (None, None, before))
        self.assertEqual(store.policy_at(self.pid, self.day(300))["status"], "active")
        self.assertEqual(len(self.rows("SELECT 1 FROM documents WHERE kind = 'reinstatement'")), 1)
        check, = self.checks("cancellation_withdrawal")
        self.assertEqual((check["outcome"], check["deadline"], check["recorded_by"], check["ruleset"]),
                         ("accepted", self.day(259), "kunde", "phv-demo-vorfaelle-v25"))
        with self.assertRaisesRegex(ValueError, "Keine zurücknehmbare"):
            self.withdraw()

    def test_until_the_day_before_the_end(self):
        store.cancel(self.pid, self.day(260), reason="customer_request")
        self.assertIsNone(self.policy(self.day(260))["cancellation_withdrawable_until"])
        with self.assertRaisesRegex(ValueError, f"war bis zum {self.day(259)} möglich"):
            self.withdraw(self.day(260))
        self.assertEqual(self.checks("cancellation_withdrawal")[0]["outcome"], "rejected")
        self.withdraw(self.day(259))
        self.assertIsNone(self.policy(self.day(260))["cancelled_to"])

    def test_staff_may_correct_after_the_end(self):
        store.cancel(self.pid, self.day(260), reason="customer_request")
        self.withdraw(self.day(270), by_customer=False)
        self.assertIsNone(self.checks("cancellation_withdrawal")[0]["deadline"])

    def test_insurer_cancellation_is_refused_and_recorded(self):
        reasons.insurer_cancel(self.pid, "insurer_ordinary", str(self.year_end), "tester")
        self.assertIsNone(self.policy()["cancellation_withdrawable_until"])
        with self.assertRaisesRegex(ValueError, "kann nur dieser zurücknehmen"):
            self.withdraw()
        self.assertEqual([r["outcome"] for r in self.checks("cancellation_withdrawal")], ["rejected"])

    def test_another_contract_for_the_time_after_excludes_it(self):
        store.cancel(self.pid, self.day(260), reason="customer_request")
        store.issue(store.submit(self.risk, calculate_demo(self.risk), self.day(300), customer=DEMO_CUSTOMER)["id"])
        self.assertIsNone(self.policy()["cancellation_withdrawable_until"])
        with self.assertRaisesRegex(ValueError, "zulässige Anzahl"):
            self.withdraw()
        self.assertEqual(self.policy()["cancelled_to"], self.day(260))

    def test_cancellation_after_a_claim_can_be_withdrawn(self):
        self.decided()
        self.cancel(self.day(202))
        self.assertEqual(self.policy()["cancellation_withdrawable_until"], self.day(201))
        self.withdraw()
        self.assertIsNotNone(self.right())


class RouteTests(CustomerCase):
    def setUp(self):
        super().setUp()
        self.customer = dict(USERS["customer"], customer_id=self.ada)
        self.path = f"/api/customer/policies/{self.pid}"

    def test_customer_cancels_and_withdraws(self):
        self.decided()
        for payload in ({}, {"effective_at": "bald"}, {"effective_at": self.day(201), "iban": "x"}):
            self.assertEqual(request(self.path + "/claim-cancellation", payload, self.customer).status, 400)
        foreign = dict(USERS["customer"], customer_id="fremd")
        for part in ("/claim-cancellation", "/withdraw-cancellation"):
            self.assertEqual(request(self.path + part, {"effective_at": self.day(201)}, foreign).status, 404)
        self.assertEqual(request(self.path + "/claim-cancellation", {"effective_at": self.day(201)}, self.customer).status, 200)
        policy, = request("/api/customer/policies", user=self.customer).json()["policies"]
        self.assertEqual((policy["cancelled_to"], policy["cancellation_withdrawable_until"]), (self.day(201), self.day(200)))
        self.assertEqual(request(self.path + "/withdraw-cancellation", {}, self.customer).status, 200)

    def test_staff_records_a_letter_under_the_same_rules(self):
        path = f"/api/internal/policies/{self.pid}/claim-cancellation"
        self.assertEqual(request(path, {"effective_at": self.day(201)}, USERS["internal"]).status, 400)
        self.decided()
        self.assertEqual(request(path, {"effective_at": self.day(201)}, USERS["internal"]).status, 200)


class DatabaseTests(CustomerCase):
    def test_reviews_need_their_values(self):
        self.decided()
        self.cancel()
        self.withdraw()
        with closing(store.open_store()) as db:
            for code, missing in (("customer_after_claim", "deadline"), ("cancellation_withdrawal", "policy_id"), ("cancellation_withdrawal", "reason")):
                row = dict(db.execute("SELECT * FROM change_reviews WHERE change_code = ?", (code,)).fetchone(), request_id="neu", id=None)
                row[missing] = None
                with self.subTest(code=code, missing=missing), self.assertRaisesRegex(sqlite3.IntegrityError, "does not match its type"):
                    db.execute(f"INSERT INTO change_reviews ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})", tuple(row.values()))
        self.assertEqual([r["kind"] for r in self.rows(f"SELECT * FROM {TERMINATION.rows} ORDER BY recorded_at")], ["cancellation", "cancellation_withdrawal"])


if __name__ == "__main__":
    unittest.main()
