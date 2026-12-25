"""Mahnverfahren: Stufen, Fristen, Ende, Sperre und Zugriff."""
import os
import tempfile
import threading
import unittest
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.documents import service as documents
from backend.modules.products.demo_tariff import calculate_demo

SINGLE = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
TODAY = today().isoformat()


class DunningTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        self.premium = Decimal(calculate_demo(SINGLE)["premium"])
        self.pid, self.customer = self.policy("Ada")
        self.due = date.fromisoformat(store.policy_account(self.pid)["invoices"][0]["due_date"])

    def policy(self, name):
        app = store.submit(SINGLE, calculate_demo(SINGLE), str(today() + timedelta(days=30)),
                           customer=dict(DEMO_CUSTOMER, first_name=name, last_name=name, street=name,
                                         email=name.lower() + "@example.test"))
        return store.issue(app["id"])["policy_id"], app["customer_id"]

    def day(self, offset):
        return str(self.due + timedelta(days=offset))

    def dun(self, offset):
        result = daily.run_dunning(self.day(offset))
        self.assertEqual(result["failed"], 0)
        return result["created"]

    def cases(self, offset=0, policy=None):
        return store.policy_account(policy or self.pid, self.day(offset))["dunning"]["cases"]

    def letters(self, policy=None):
        with closing(store.open_store()) as db:
            return [d for d in documents.list_documents(db, policy or self.pid) if d["kind"] == "dunning"]

    def pay(self, amount):
        return store.record_payment(self.pid, str(amount), TODAY, "tester")["id"]

    def test_two_stages_with_fourteen_days_each(self):
        self.assertEqual(self.dun(0), 0)
        self.assertEqual(self.dun(1), 1)
        self.assertEqual((self.dun(1), self.dun(15)), (0, 0))
        self.assertEqual(self.dun(16), 1)
        self.assertEqual((self.dun(30), self.cases(30)[0]["status"]), (0, "running"))
        self.assertEqual((self.dun(31), self.dun(100), self.cases(31)[0]["status"]), (0, 0, "completed"))
        [case] = self.cases()
        self.assertEqual([(n["stage"], n["deadline"]) for n in case["notices"]], [(1, self.day(15)), (2, self.day(30))])
        first, second = self.letters()
        self.assertIn(f"Gesamtbetrag: {self.premium} EUR", first["content"])
        self.assertNotIn("letzte Mahnung", first["content"])
        self.assertIn("letzte Mahnung", second["content"])

    def test_missed_runs_never_skip_or_shorten_a_stage(self):
        self.assertEqual(self.dun(200), 1)
        self.assertEqual((self.dun(214), self.dun(215)), (0, 1))
        self.assertEqual([n["deadline"] for n in self.cases()[0]["notices"]], [self.day(214), self.day(229)])

    def test_payment_ends_the_procedure_at_once_and_partial_payment_does_not(self):
        self.dun(1)
        self.pay("10.00")
        self.assertIsNone(self.cases()[0]["ended_at"])
        self.dun(16)
        self.assertIn(f"noch offen {self.premium - 10} EUR", self.letters()[1]["content"])
        self.pay(self.premium - 10)
        [case] = self.cases()
        self.assertEqual((case["status"], case["ended_reason"], case["ended_at"]), ("ended", "settled", TODAY))
        self.assertEqual(self.dun(100), 0)

    def test_chargeback_starts_again_with_the_first_stage(self):
        self.dun(1)
        payment = self.pay(self.premium)
        store.reverse_payment(self.pid, payment, "chargeback", TODAY, "tester", "Konto nicht gedeckt")
        self.assertEqual(self.dun(20), 1)
        self.assertEqual([[n["stage"] for n in c["notices"]] for c in self.cases()], [[1], [1]])

    def test_credit_from_withdrawal_ends_the_procedure(self):
        self.dun(1)
        with closing(store.open_store()) as db:
            application = db.execute("SELECT application_id FROM issued_policies WHERE id = ?", (self.pid,)).fetchone()[0]
        store.revoke_application(application, "customer_request")
        self.assertEqual(self.cases()[0]["status"], "ended")

    def test_later_overdue_invoice_gets_its_own_full_procedure(self):
        start = today() + timedelta(days=30)
        self.dun(1)
        daily.run(str(start + timedelta(days=340)))
        self.dun(16)
        self.assertEqual(self.dun(400), 1)
        first, second = self.cases()
        self.assertEqual(([n["stage"] for n in first["notices"]], [n["stage"] for n in second["notices"]]), ([1, 2], [1]))
        self.assertFalse(set(first["items"]) & set(second["items"]))

    def test_hold_stops_notices_until_released_or_expired(self):
        store.place_dunning_hold(self.pid, "Klärung", "tester")
        self.assertEqual(self.dun(1), 0)
        with self.assertRaisesRegex(ValueError, "bereits"):
            store.place_dunning_hold(self.pid, "nochmal", "tester")
        with self.assertRaisesRegex(ValueError, "Begründung"):
            store.release_dunning_hold(self.pid, "", "tester")
        store.release_dunning_hold(self.pid, "geklärt", "tester")
        self.assertEqual(self.dun(2), 1)
        store.place_dunning_hold(self.pid, "Stundung", "tester", self.day(20))
        self.assertEqual((self.dun(20), self.dun(21)), (0, 1))
        with self.assertRaisesRegex(ValueError, "Vergangenheit"):
            store.place_dunning_hold(self.policy("Grace")[0], "x", "tester", str(today() - timedelta(days=2)))

    def test_payment_ends_the_procedure_during_a_hold(self):
        self.dun(1)
        store.place_dunning_hold(self.pid, "Klärung", "tester")
        self.pay(self.premium)
        self.assertEqual(self.cases()[0]["status"], "ended")

    def test_paid_out_credit_is_claimed_back_after_a_chargeback(self):
        payment = self.pay(self.premium + 20)
        store.record_payout(self.pid, "20.00", TODAY, "tester", "Überzahlung")
        store.reverse_payment(self.pid, payment, "chargeback", TODAY, "tester", "Konto nicht gedeckt")
        self.assertEqual(self.dun(1), 1)
        self.assertIn("Rückforderung der Auszahlung", self.letters()[0]["content"])
        self.assertIn(f"Gesamtbetrag: {self.premium + 20} EUR", self.letters()[0]["content"])

    def test_parallel_runs_create_one_notice(self):
        results, barrier = [], threading.Barrier(3)

        def work():
            barrier.wait()
            results.append(daily.run_dunning(self.day(1)))
        threads = [threading.Thread(target=work) for _ in range(3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual((sum(r["created"] for r in results), sum(r["failed"] for r in results)), (1, 0))
        self.assertEqual(len(self.letters()), 1)

    def test_error_leaves_no_partial_notice_and_does_not_stop_others(self):
        healthy, _ = self.policy("Grace")
        original = documents.create_dunning_document

        def fail(db, policy_id, *args):
            document = original(db, policy_id, *args)
            if policy_id == self.pid:
                raise ValueError("Abbruch")
            return document
        with patch.object(documents, "create_dunning_document", fail):
            result = daily.run_dunning(self.day(1))
        self.assertEqual((result["created"], result["failed"]), (1, 1))
        self.assertEqual((self.cases(), self.letters()), ([], []))
        self.assertEqual(len(self.letters(healthy)), 1)

    def test_daily_run_covers_all_jobs(self):
        self.assertEqual([r["job"] for r in daily.run_if_due()], ["contract-renewals", "premium-adjustments", "follow-up-invoices", "dunning",
                                                                    "termination-proposals",
                                                           "event-decisions", "document-delivery"])
        self.assertIsNone(daily.run_if_due())
        for result in daily.run_all():
            self.assertIn("0 Fehler", daily.summary(result))

    def test_api_hold_is_internal_and_hidden_from_customers(self):
        self.dun(1)
        base = f"policies/{self.pid}/"
        hold = request(f"/api/internal/{base}dunning-hold", {"reason": "Interner Hinweis", "last_day": None}, USERS["internal"])
        self.assertEqual(hold.status, 200, hold.wfile.getvalue())
        internal = request(f"/api/internal/{base}account", None, USERS["internal"]).json()["account"]["dunning"]
        self.assertEqual((internal["hold"]["reason"], internal["hold"]["recorded_by"]), ("Interner Hinweis", "internal"))
        user = dict(USERS["customer"], customer_id=self.customer)
        own = request(f"/api/customer/{base}account", None, user)
        self.assertEqual(len(own.json()["account"]["dunning"]["cases"]), 1)
        self.assertNotIn("Interner Hinweis", own.wfile.getvalue().decode())
        self.assertNotIn("hold", own.json()["account"]["dunning"])
        for path in ("dunning-hold", "dunning-hold/release"):
            self.assertEqual(request(f"/api/customer/{base}{path}", {"reason": "x"}, user).status, 404)
        self.assertEqual(request(f"/api/internal/{base}dunning-hold/release", {"reason": "geklärt"}, USERS["internal"]).status, 200)


if __name__ == "__main__":
    unittest.main()
