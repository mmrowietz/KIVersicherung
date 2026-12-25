"""Abrechnung und Dokumente bei Vertragsänderung, Kündigung, Rücknahme und Widerruf."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from unittest.mock import patch

from business_time import today
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store
from backend.modules.billing import service as billing
from backend.modules.documents import service as documents
from backend.modules.products.demo_tariff import calculate_demo

SINGLE = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
COUPLE = dict(SINGLE, family="Couple")


class ChangeBillingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "billing.db"
        use_empty_store(self.path)
        self.start = today() + timedelta(days=30)
        self.year_end = billing._one_year_later(self.start)
        self.year = (self.year_end - self.start).days
        self.single = Decimal(calculate_demo(SINGLE)["premium"])
        self.couple = Decimal(calculate_demo(COUPLE)["premium"])
        self.assertNotEqual(self.single, self.couple)

    def day(self, offset):
        return (self.start + timedelta(days=offset)).isoformat()

    def share(self, premium, days):
        return (premium * days / self.year).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def policy(self, inputs=SINGLE):
        self.app = store.submit(inputs, calculate_demo(inputs), self.day(0), self.path, customer=DEMO_CUSTOMER)
        return store.issue(self.app["id"], self.path)["policy_id"]

    def invoices(self, policy_id):
        with closing(store.open_store(self.path)) as db:
            return billing.list_invoices(db, policy_id)

    def documents(self, policy_id):
        with closing(store.open_store(self.path)) as db:
            return documents.list_documents(db, policy_id)

    def total(self, policy_id):
        return sum(Decimal(i["amount"]) for i in self.invoices(policy_id))

    def kinds(self, rows):
        return [row["kind"] for row in rows]

    def to_couple(self, policy_id, offset, reason="Heirat"):
        return store.change_policy(policy_id, {"family": "Couple"}, self.day(offset), reason, self.path)

    def test_higher_premium_is_charged_by_the_day_with_endorsement(self):
        pid = self.policy()
        self.to_couple(pid, 100)
        first, extra = self.invoices(pid)
        expected = self.share(self.single, 100) + self.share(self.couple, self.year - 100)
        self.assertEqual(self.total(pid), expected)
        self.assertEqual((extra["kind"], extra["related_invoice_id"]), ("adjustment", first["id"]))
        self.assertEqual(self.kinds(self.documents(pid)), ["policy", "invoice", "endorsement", "invoice"])
        endorsement, invoice = self.documents(pid)[2:]
        self.assertIn("Familienstand: Paar", endorsement["content"])
        self.assertIn(f"{self.couple} EUR", endorsement["content"])
        self.assertIn("neu berechnet", endorsement["content"])
        self.assertIn(f"Bisher berechnet: {first['amount']} EUR", invoice["content"])
        with closing(store.open_store(self.path)) as db:
            rows = [tuple(r) for r in db.execute(
                "SELECT period_from, period_to, annual_premium FROM invoice_segments WHERE invoice_id = ? ORDER BY id",
                (extra["id"],))]
        self.assertEqual(rows, [(self.day(0), self.day(100), str(self.single)),
                                (self.day(100), str(self.year_end), str(self.couple))])

    def test_lower_premium_is_credited(self):
        pid = self.policy(COUPLE)
        store.change_policy(pid, {"family": "Single"}, self.day(100), "Trennung", self.path)
        self.assertEqual(self.kinds(self.invoices(pid)), ["premium", "credit"])
        self.assertEqual(self.total(pid), self.share(self.couple, 100) + self.share(self.single, self.year - 100))

    def test_backdated_change_updates_later_endorsement_and_total(self):
        pid = self.policy()
        self.to_couple(pid, 200)
        store.change_policy(pid, {"children": 2}, self.day(100), "Kinder", self.path)
        kids = Decimal(calculate_demo(dict(SINGLE, children=2))["premium"])
        both = Decimal(calculate_demo(dict(COUPLE, children=2))["premium"])
        self.assertEqual(self.total(pid), self.share(self.single, 100) + self.share(kids, 100)
                         + self.share(both, self.year - 200))
        titles = [d["title"] for d in self.documents(pid) if d["kind"] == "endorsement"]
        self.assertEqual([t.split(" zum")[0] for t in titles], ["Nachtrag", "Nachtrag", "Aktualisierter Nachtrag"])

    def test_change_without_price_effect_or_after_billed_year_creates_only_a_document(self):
        pid = self.policy()
        store.change_customer(self.app["customer_id"], {"street": "Neue Straße"}, self.day(50), "Umzug", self.path)
        self.to_couple(pid, self.year + 10)
        self.assertEqual(self.kinds(self.invoices(pid)), ["premium"])
        self.assertEqual(self.kinds(self.documents(pid)), ["policy", "invoice", "endorsement", "endorsement"])
        self.assertIn("Straße: Neue Straße", self.documents(pid)[2]["content"])
        self.assertIn("nicht auf den Beitrag", self.documents(pid)[2]["content"])

    def test_cancellation_credits_the_rest_and_reinstatement_restores_it(self):
        pid = self.policy()
        self.to_couple(pid, 200)
        before = self.total(pid)
        store.cancel(pid, self.day(100), self.path, reason="customer_request")
        self.assertEqual(self.total(pid), self.share(self.single, 100))
        self.assertEqual(self.kinds(self.documents(pid))[-2:], ["cancellation", "invoice"])
        self.assertIn(self.day(100), self.documents(pid)[-2]["content"])
        store.cancel(pid, self.day(150), self.path, reason="customer_request")
        self.assertEqual(self.total(pid), self.share(self.single, 150))
        self.assertTrue(self.documents(pid)[-2]["title"].startswith("Aktualisierte Kündigungsbestätigung"))
        store.withdraw_cancellation(pid, self.path)
        self.assertEqual(self.total(pid), before)
        self.assertEqual(self.kinds(self.documents(pid))[-3:], ["reinstatement", "endorsement", "invoice"])

    def test_change_during_cancellation_takes_effect_only_after_reinstatement(self):
        pid = self.policy()
        store.cancel(pid, self.day(100), self.path, reason="customer_request")
        count = len(self.documents(pid))
        store.change_customer(self.app["customer_id"], {"street": "Neue Straße"}, self.day(150), "Umzug", self.path)
        self.assertEqual(len(self.documents(pid)), count)
        store.withdraw_cancellation(pid, self.path)
        self.assertIn("endorsement", self.kinds(self.documents(pid)))

    def test_revocation_after_change_and_cancellation_leaves_zero(self):
        pid = self.policy()
        self.to_couple(pid, 50)
        store.cancel(pid, self.day(100), self.path, reason="customer_request")
        store.revoke_application(self.app["id"], "customer_request", self.path)
        self.assertEqual(self.total(pid), 0)
        self.assertEqual(self.invoices(pid)[-1]["kind"], "credit")

    def test_settling_again_changes_nothing(self):
        pid = self.policy()
        self.to_couple(pid, 100)
        with closing(store.open_store(self.path)) as db:
            self.assertEqual(billing.settle(db, pid, "2030-01-01T00:00:00.000000+00:00"), [])

    def test_failure_and_rejected_cancellation_leave_no_trace(self):
        pid = self.policy()
        state = lambda: (self.invoices(pid), self.documents(pid), store.policy_history(pid, self.path))
        before = state()
        for action in (lambda: self.to_couple(pid, 100),
                       lambda: store.cancel(pid, self.day(100), self.path, reason="customer_request")):
            with patch.object(documents, "create_invoice_document", side_effect=ValueError("Abbruch")):
                with self.assertRaises(ValueError):
                    action()
            self.assertEqual(state(), before)
        with self.assertRaises(ValueError):  # Kündigungsfrist nicht eingehalten
            with patch.object(store.cancel.__globals__["clock"], "utc_now",
                              return_value=self.day(99) + "T10:00:00.000000+00:00"):
                store.cancel(pid, self.day(100), self.path, reason="customer_request")
        self.assertEqual(state(), before)

    def test_policy_without_first_invoice_and_upgrade_from_previous_schema(self):
        pid = self.policy()
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("DELETE FROM documents; DELETE FROM invoices; DROP TABLE invoice_segments; PRAGMA user_version = 4;")
        self.to_couple(pid, 100)
        self.assertEqual(self.invoices(pid), [])
        self.assertEqual(self.kinds(self.documents(pid)), ["endorsement"])


if __name__ == "__main__":
    unittest.main()
