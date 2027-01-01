"""Unterlagen vor dem Antrag, Zustimmung zum frühen Beginn und ihre Folge beim Widerruf (§§ 7, 9 Abs. 2 VVG)."""
import sqlite3
import unittest
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal as D

from api_client import USERS, agree, request
from demo_customers import DEMO_CUSTOMER
from test_angebote import INPUTS, OfferCase, PERSON, START, TODAY
from test_todesfall import IBAN
from backend.database import applications as store
from backend.database import information_store
from backend.jobs import daily, erasure
from backend.modules.customers.privacy import inventory
from backend.processes.policy_issuance import service as issuance


class InformationCase(OfferCase):
    def documents(self, start=str(TODAY), **more):
        return issuance.information({"inputs": INPUTS, "effective_at": start, **more}, "public")

    def submit(self, consents, start=str(TODAY), channel="public", **more):
        return issuance.submit({"inputs": INPUTS, "effective_at": start, "customer": DEMO_CUSTOMER,
                                **({"consents": consents} if consents is not None else {}), **more}, channel)

    def refused(self, consents, start=str(TODAY), **more):
        with self.assertRaises(ValueError) as caught:
            self.submit(consents, start, **more)
        self.assertEqual(self.rows("SELECT 1 FROM applications"), [])
        return str(caught.exception)


class DocumentTests(InformationCase):
    def test_documents_name_price_terms_and_consequences_but_no_person(self):
        given = self.documents(payment_frequency="monthly")
        for text in ("Produktinformationsblatt", "Versicherungsbedingungen", "Vertragsinformationen", "Widerrufsbelehrung", "10000000 EUR",
                     f"{given['premium']} EUR", "in 12 Raten", str(TODAY), "innerhalb von 14 Tagen", "ausdrückliche Zustimmung", "nur den Beitrag für die"):
            self.assertIn(text, given["content"])
        self.assertNotIn(INPUTS["birth_date"], given["content"])
        row, = self.rows("SELECT * FROM application_information")
        self.assertEqual((row["content"], row["premium"], row["early_start"]), (given["content"], given["premium"], 1))

    def test_late_start_needs_no_consent(self):
        until = date.fromisoformat(self.documents()["withdrawal_until"])
        self.assertGreaterEqual((until - TODAY).days, 14 + 4 + 1)
        self.assertTrue(self.documents(str(until))["early_start"])
        start = str(until + timedelta(days=1))
        given = self.documents(start)
        self.assertFalse(given["early_start"])
        self.assertNotIn("ausdrückliche Zustimmung", given["content"])
        self.submit(dict(agree(given), early_start=True), start)  # Ohne Hinweis zählt auch eine Zustimmung nicht.
        self.assertEqual(self.rows("SELECT early_start FROM application_consents"), [{"early_start": 0}])

    def test_public_application_needs_documents_and_consent(self):
        given = agree(self.documents())
        self.assertIn("Unterlagen", self.refused(None))
        self.assertIn("erhalten", self.refused(dict(given, received=False)))
        self.assertIn("ab dem", self.refused(dict(given, early_start=False)))
        for broken in ([], {}, dict(given, more=1), dict(given, early_start=1), dict(given, information=None)):
            with self.subTest(broken):
                self.refused(broken)
        self.assertEqual(self.submit(given)["status"], "issued")
        with self.assertRaisesRegex(ValueError, "erneut anzeigen"):  # Unterlagen gehören zu einem Antrag.
            self.submit(given)

    def test_documents_must_match_the_application(self):
        given = agree(self.documents())
        for more in ({"start": str(TODAY + timedelta(days=1))}, {"payment_frequency": "monthly"}, {"version": "demo-3"},
                     {"inputs": dict(INPUTS, children=2)}):
            with self.subTest(more):
                self.assertIn("erneut anzeigen", self.refused(given, **more))
        self.assertIn("erneut anzeigen", self.refused(dict(given, information="unbekannt")))

    def test_start_that_became_early_needs_new_documents(self):
        until = date.fromisoformat(self.documents()["withdrawal_until"])
        start = str(until + timedelta(days=1))
        given = agree(self.documents(start))
        with self.at(7):
            self.assertIn("erneut anzeigen", self.refused(given, start))
            self.assertEqual(self.submit(agree(self.documents(start)), start)["status"], "issued")

    def test_staff_may_apply_without_and_policy_carries_the_documents(self):
        app = self.submit(None, channel="internal")
        self.assertEqual(self.rows("SELECT * FROM application_consents"), [])
        letter, = [row["content"] for row in self.rows("SELECT content FROM documents WHERE kind = 'policy' AND policy_id = ?", app["policy_id"])]
        for text in ("Produktinformationsblatt", "Versicherungsbedingungen", "Vertragsinformationen", "höchstens den Wert der Leistungen"):
            self.assertIn(text, letter)
        self.assertNotIn("Sie haben zugestimmt", letter)

    def test_records_are_final_and_unused_documents_are_deleted_later(self):
        app = self.submit(agree(self.documents()))
        self.documents()
        for sql in ("UPDATE application_information SET content = 'x'", "UPDATE application_consents SET early_start = 0"):
            with self.assertRaises(sqlite3.IntegrityError):
                self.execute(sql)
        with closing(store.open_store()) as db:
            who, tables = inventory.disclose(db, app["customer_id"])
        self.assertLessEqual({"application_information", "application_consents"}, {table["name"] for table in tables})
        with self.at(erasure.RULES.calculation_days + 2):
            erasure.approve(erasure.preview("chefin")["run_id"], "chefin")
        kept, = self.rows("SELECT id FROM application_information")
        self.assertEqual([kept["id"]], [row["information_id"] for row in self.rows("SELECT information_id FROM application_consents")])

    def test_route_gives_documents_and_hides_offer_errors(self):
        answer = request("/api/public/applications/information", {"inputs": INPUTS, "effective_at": START})
        self.assertEqual((answer.status, set(answer.json())), (200, {"reference", "content", "early_start", "withdrawal_until", "premium",
                                                                     "currency", "period", "effective_at"}))
        for body in ([], {"inputs": INPUTS}, {"inputs": INPUTS, "effective_at": START, "customer": PERSON}):
            self.assertEqual(request("/api/public/applications/information", body).status, 400)
        self.assertEqual(request("/api/public/offers/unbekannt/information", {}).status, 404)


class WithdrawalTests(InformationCase):
    """Bezahlter Vertrag mit Zustimmung zum Beginn heute, Widerruf zehn Tage später."""
    def contract(self, agreed=True):
        app = self.submit(agree(self.documents()) if agreed else None, channel="public" if agreed else "internal")
        pid = app["policy_id"]
        store.grant_mandate(pid, "Ada Beispiel", IBAN, "tester")
        store.record_payment(pid, app["quote"]["premium"], str(TODAY), "tester")
        daily.run_deliveries()
        return app, pid

    def withdraw(self, app, days=10):
        with self.at(days):
            self.assertEqual(store.revoke_application(app["id"], "customer_request")["outcome"], "accepted")

    def owed(self, pid):
        return sum(D(row["amount"]) for row in self.rows("SELECT amount FROM invoices WHERE policy_id = ?", pid))

    def test_consent_keeps_the_premium_until_the_day_of_receipt(self):
        app, pid = self.contract()
        self.assertIn("Sie haben zugestimmt", self.rows("SELECT content FROM documents WHERE kind = 'policy'")[0]["content"])
        self.withdraw(app)
        premium = D(app["quote"]["premium"])
        year = (TODAY.replace(year=TODAY.year + 1, day=min(TODAY.day, 28)) - TODAY.replace(day=min(TODAY.day, 28))).days
        self.assertAlmostEqual(self.owed(pid), premium * 11 / year, delta=D("0.01"))
        last, after = str(TODAY + timedelta(days=10)), str(TODAY + timedelta(days=11))
        with self.at(10):
            self.assertEqual([store.policy_at(pid, day)["status"] for day in (str(TODAY), last, after)], ["active", "active", "revoked"])
        letter = self.rows("SELECT content FROM documents WHERE kind = 'withdrawal'")[0]["content"]
        self.assertIn(after, letter)
        self.assertIn("Sie haben zugestimmt", letter)
        self.assertEqual(D(self.rows("SELECT amount FROM refund_orders")[0]["amount"]), premium - self.owed(pid))
        view = store.policy_withdrawal(pid)
        self.assertEqual((view["early_start_agreed"], view["covered_until"]), (True, after))

    def test_without_consent_everything_is_refunded(self):
        app, pid = self.contract(False)
        self.withdraw(app)
        with self.at(10):
            self.assertEqual((self.owed(pid), store.policy_at(pid, str(TODAY))["status"]), (0, "revoked"))

    def test_withdrawal_before_the_start_leaves_nothing_to_pay(self):
        start = str(TODAY + timedelta(days=5))
        app = self.submit(agree(self.documents(start)), start)
        self.withdraw(app, 3)
        self.assertEqual(self.owed(app["policy_id"]), 0)


if __name__ == "__main__":
    unittest.main()
