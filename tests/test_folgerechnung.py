"""Tageslauf: Folgerechnungen je Versicherungsjahr."""
import os
import tempfile
import threading
import unittest
from contextlib import closing
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from business_time import today
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.billing import service as billing
from backend.modules.documents import service as documents
from backend.modules.products.demo_tariff import calculate_demo

SINGLE = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
COUPLE = dict(SINGLE, family="Couple")


class FollowUpTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # Der Tageslauf schreibt auch in Konten und Postablage, sie dürfen nicht im echten Datenverzeichnis liegen.
        environ = patch.dict(os.environ, KIV_DATA_DIR=temp.name)
        environ.start()
        self.addCleanup(environ.stop)
        self.path = Path(temp.name) / "jobs.db"
        use_empty_store(self.path)
        self.start = today() + timedelta(days=30)
        self.second = billing._one_year_later(self.start)
        self.third = billing._one_year_later(self.second)
        self.single = Decimal(calculate_demo(SINGLE)["premium"])
        self.couple = Decimal(calculate_demo(COUPLE)["premium"])

    def policy(self, name="Ada", end=None):
        app = store.submit(SINGLE, calculate_demo(SINGLE), str(self.start), self.path,
                           customer=dict(DEMO_CUSTOMER, first_name=name, last_name=name, street=name,
                                         email=name.lower() + "@example.test"), end=end)
        self.app = app["id"]
        self.assertTrue(app["customer_id"], app)
        return store.issue(app["id"], self.path)["policy_id"]

    def rows(self, sql, *params):
        with closing(store.open_store(self.path)) as db:
            return [dict(r) for r in db.execute(sql, params)]

    def premiums(self, pid):
        return self.rows("SELECT * FROM invoices WHERE policy_id = ? AND kind = 'premium' ORDER BY period_from", pid)

    def run_on(self, day):
        return daily.run(str(day), self.path)

    def test_lead_time_and_repetition(self):
        pid = self.policy()
        self.assertEqual(self.run_on(self.second - timedelta(days=31))["created"], 0)
        self.assertEqual(self.run_on(self.second - timedelta(days=30))["created"], 1)
        self.assertEqual(self.run_on(self.second)["created"], 0)
        first, follow = self.premiums(pid)
        self.assertEqual((follow["period_from"], follow["period_to"], follow["amount"], follow["due_date"]),
                         (first["period_to"], str(self.third), str(self.single), str(self.second)))
        with closing(store.open_store(self.path)) as db:
            last = documents.list_documents(db, pid)[-1]
        self.assertEqual(last["invoice_id"], follow["id"])
        self.assertIn(f"{self.single} EUR Jahresbeitrag", last["content"])
        self.assertNotIn("Bisher berechnet", last["content"])

    def test_missed_years_are_caught_up_without_gaps(self):
        pid = self.policy()
        self.assertEqual(self.run_on(self.third + timedelta(days=5))["created"], 2)
        rows = self.premiums(pid)
        self.assertEqual([r["period_from"] for r in rows[1:]], [r["period_to"] for r in rows[:-1]])

    def test_price_follows_contract_state_and_later_changes_settle_each_year(self):
        pid = self.policy()
        store.change_policy(pid, {"family": "Couple"}, str(self.second), "Heirat", self.path)
        self.run_on(self.second)
        self.assertEqual([r["amount"] for r in self.premiums(pid)], [str(self.single), str(self.couple)])
        store.change_policy(pid, {"family": "Couple"}, str(self.start), "Berichtigung", self.path)
        totals = self.rows("SELECT period_from, amount FROM invoices WHERE policy_id = ?", pid)
        for year in (self.start, self.second):
            self.assertEqual(sum(Decimal(r["amount"]) for r in totals if r["period_from"] == str(year)), self.couple)

    def test_no_invoice_beyond_the_end_of_a_contract(self):
        fixed_end = str(self.second + timedelta(days=100))
        fixed = self.policy("Fest", end=fixed_end)
        cancelled = self.policy("Ende")
        store.cancel(cancelled, str(self.second), self.path, reason="customer_request")
        partial = self.policy("Teil")
        store.cancel(partial, str(self.second + timedelta(days=100)), self.path, reason="customer_request")
        revoked = self.policy("Widerruf")
        store.revoke_application(self.app, "customer_request", self.path)
        self.run_on(self.third + timedelta(days=400))
        self.assertEqual([len(self.premiums(p)) for p in (fixed, cancelled, partial, revoked)], [2, 1, 2, 1])
        self.assertEqual(self.premiums(fixed)[1]["period_to"], fixed_end)
        self.assertEqual(self.premiums(fixed)[1]["amount"], self.premiums(partial)[1]["amount"])
        self.assertLess(Decimal(self.premiums(fixed)[1]["amount"]), self.single)

    def test_reinstated_contract_is_billed_by_the_next_run(self):
        pid = self.policy()
        store.cancel(pid, str(self.second), self.path, reason="customer_request")
        self.assertEqual(self.run_on(self.second)["created"], 0)
        store.withdraw_cancellation(pid, self.path)
        self.assertEqual(self.run_on(self.second)["created"], 1)

    def test_one_failure_does_not_stop_the_others_and_is_recorded(self):
        broken, healthy = self.policy("Kaputt"), self.policy("Gesund")
        original = documents.create_invoice_document

        def fail(db, invoice, customer):
            if invoice["policy_id"] == broken:
                raise ValueError("Abbruch")
            return original(db, invoice, customer)

        with patch.object(documents, "create_invoice_document", fail):
            result = self.run_on(self.second)
        self.assertEqual((result["checked"], result["created"], result["failed"]), (2, 1, 1))
        self.assertEqual([len(self.premiums(p)) for p in (broken, healthy)], [1, 2])
        [run] = self.rows("SELECT * FROM job_runs")
        self.assertEqual((run["checked"], run["created"], run["failed"], run["ruleset"]),
                         (2, 1, 1, billing.FOLLOW_UP_RULESET))
        self.assertTrue(run["finished_at"])
        items = {i["policy_id"]: i for i in self.rows("SELECT * FROM job_run_items")}
        self.assertEqual((items[broken]["outcome"], items[broken]["detail"]), ("failed", "ValueError: Abbruch"))
        self.assertEqual(items[healthy]["invoice_id"], self.premiums(healthy)[1]["id"])
        self.assertEqual(self.run_on(self.second)["created"], 1)

    def test_parallel_runs_create_one_invoice_per_policy(self):
        policies = [self.policy(name) for name in ("Eins", "Zwei", "Drei")]
        results, barrier = [], threading.Barrier(3)

        def work():
            barrier.wait()
            results.append(self.run_on(self.second))

        threads = [threading.Thread(target=work) for _ in range(3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sum(r["created"] for r in results), 3)
        self.assertEqual([r["failed"] for r in results], [0, 0, 0])
        self.assertEqual([len(self.premiums(p)) for p in policies], [2, 2, 2])

    def test_server_runs_once_a_day_and_repeats_an_unfinished_run(self):
        self.policy()
        self.assertIsNotNone(daily.run_if_due(self.path))
        self.assertIsNone(daily.run_if_due(self.path))
        with closing(store.open_store(self.path)) as db, db:
            db.execute("UPDATE job_runs SET finished_at = NULL")
        self.assertIsNotNone(daily.run_if_due(self.path))


if __name__ == "__main__":
    unittest.main()
