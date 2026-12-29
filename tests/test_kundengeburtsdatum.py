"""Geburtsdatum am Kunden: Übernahme, Identitätsprüfung und Berichtigung mit Vertragsfolgen."""
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from portal_confirmation import confirm
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store
from backend.database.migrations import runner
from backend.modules.billing import service as billing
from backend.modules.documents import service as documents
from backend.modules.policies.change_reviews import TERMINATION
from backend.modules.products.demo_tariff import calculate_demo
from backend.processes.policy_issuance import service

YOUNG, OLDER = "2001-06-01", "1980-06-01"  # Altersgruppen 18-29 und 30-59
SINGLE = {"postal_code": "10115", "family": "Single", "children": 0}


class CustomerBirthDateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()
        self.path = Path(temp.name) / "automation.db"
        self.start = today() + timedelta(days=30)

    def day(self, offset):
        return str(self.start + timedelta(days=offset))

    def submit(self, born=YOUNG, offset=0, end=None, existing=True, **customer):
        return service.submit({"inputs": dict(SINGLE, birth_date=born), "effective_at": self.day(offset),
                               "customer": dict(DEMO_CUSTOMER, **customer), "existing_customer": existing, **({"effective_until": end} if end else {})})

    def policy(self, **kwargs):
        app = self.submit(**kwargs)
        return app["customer_id"], app["policy_id"]

    def born(self, customer, **kwargs):
        return store.customer_versions(customer, **kwargs)["current"]["birth_date"]

    def rows(self, sql, *params):
        with closing(store.open_store()) as db:
            return [dict(r) for r in db.execute(sql, params)]

    def billed(self, policy):
        with closing(store.open_store()) as db:
            return sum(Decimal(i["amount"]) for i in billing.list_invoices(db, policy))

    def letters(self, policy):
        with closing(store.open_store()) as db:
            return [d["content"] for d in documents.list_documents(db, policy) if d["kind"] == "endorsement"]

    def forget(self, customer):
        """Stellt einen Altkunden ohne Geburtsdatum nach."""
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE customer_versions SET birth_date = NULL WHERE customer_id = ?", (customer,))

    def test_new_customer_takes_the_date_from_the_application(self):
        app = self.submit()
        self.assertEqual(self.born(app["customer_id"]), YOUNG)
        self.assertEqual(store.identity_details(app["id"])["submitted"]["birth_date"], YOUNG)
        self.assertEqual(self.submit()["customer_id"], app["customer_id"])

    def test_different_date_prevents_automatic_assignment(self):
        first = self.submit()["customer_id"]
        review = self.submit(OLDER)
        self.assertEqual((review["status"], review["customer_id"]), ("identity_review", None))
        self.assertEqual(store.identity_details(review["id"])["candidates"][0]["match_kind"], "conflict")
        with self.assertRaisesRegex(ValueError, "weicht vom Kunden ab"):
            store.resolve_identity(review["id"], first, False)
        second = store.resolve_identity(review["id"], None, True)["customer_id"]
        self.assertNotEqual(first, second)
        # Beide Personen sind danach über ihr Geburtsdatum eindeutig.
        self.assertEqual((self.submit()["customer_id"], self.submit(OLDER)["customer_id"]), (first, second))
        with self.assertRaisesRegex(ValueError, "Geburtsdaten weichen ab"):
            store.merge_customers(second, first, "Vermutete Dublette")

    def test_missing_date_stays_visible_and_is_filled_by_the_next_application(self):
        customer = self.submit()["customer_id"]
        self.forget(customer)
        self.assertIsNone(store.own_customer(customer)["birth_date"])
        self.assertEqual(self.submit()["customer_id"], customer)
        self.assertEqual(self.born(customer), YOUNG)

    def test_missing_date_with_contradicting_applications_needs_a_correction(self):
        customer = self.submit()["customer_id"]
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE application_calculations SET birth_date = ?", (OLDER,))
        self.forget(customer)
        review = self.submit()
        self.assertEqual(review["status"], "identity_review")
        store.resolve_identity(review["id"], customer, False)
        self.assertIsNone(self.born(customer))
        store.correct_birth_date(customer, OLDER, "Nachweis geprüft")
        self.assertEqual(self.born(customer), OLDER)

    def test_correction_reprices_from_the_start_with_letter_and_settlement(self):
        customer, policy = self.policy()
        before, known = self.billed(policy), store.clock.utc_now()
        young, older = (Decimal(calculate_demo(dict(SINGLE, age=age))["premium"]) for age in (25, 45))
        self.assertNotEqual(young, older)
        self.assertEqual(before, young)
        result = store.correct_birth_date(customer, OLDER, "Zahlendreher im Antrag")
        self.assertEqual(result["policies"], [policy])
        self.assertEqual(self.billed(policy), older)
        letter, = self.letters(policy)
        self.assertIn("Geburtsdatum: " + OLDER, letter)
        self.assertEqual(store.policy_at(policy, self.day(0))["inputs"]["age"], self.start.year - 1980 - ((self.start.month, self.start.day) < (6, 1)))
        # Der frühere Kenntnisstand bleibt abrufbar.
        self.assertEqual((self.born(customer, known_at=known), self.born(customer)), (YOUNG, OLDER))
        self.assertEqual(self.rows("SELECT reason FROM policy_changes WHERE kind = 'birth_date'"),
                         [{"reason": "Zahlendreher im Antrag"}])
        store.correct_birth_date(customer, YOUNG, "Doch richtig")
        self.assertEqual(self.billed(policy), young)

    def test_correction_keeps_later_changes_and_cancellation(self):
        customer, policy = self.policy()
        store.change_policy(policy, {"children": 1}, self.day(50), "Geburt")
        store.change_customer(customer, {"street": "Neuer Weg"}, self.day(60), "Umzug")
        store.cancel(policy, self.day(100), reason="customer_request")
        store.correct_birth_date(customer, OLDER, "Nachweis geprüft")
        later = store.policy_at(policy, self.day(70))
        self.assertEqual((later["inputs"]["children"], later["quote"]["premium"]),
                         (1, calculate_demo(dict(SINGLE, children=1, age=45))["premium"]))
        self.assertEqual(store.policy_at(policy, self.day(100))["status"], "cancelled")
        self.assertEqual(store.customer_versions(customer, self.day(60))["current"]["street"], "Neuer Weg")
        self.assertEqual({v["birth_date"] for v in store.customer_versions(customer)["intervals"]
                          if v["technical_valid_to"] is None}, {OLDER})

    def test_all_contracts_are_corrected_or_none(self):
        customer, first = self.policy(end=self.day(10))
        _, second = self.policy(offset=20)
        with self.assertRaisesRegex(ValueError, "zwischen 18 und 100"):
            store.correct_birth_date(customer, str(today() - timedelta(days=3000)), "Kind statt Elternteil")
        self.assertEqual((self.born(customer), self.rows("SELECT * FROM policy_changes")), (YOUNG, []))
        self.assertEqual(set(store.correct_birth_date(customer, OLDER, "Nachweis geprüft")["policies"]), {first, second})

    def test_revoked_contracts_and_contracts_with_the_right_date_are_skipped(self):
        customer, policy = self.policy()
        self.forget(customer)
        self.assertEqual(store.correct_birth_date(customer, YOUNG, "Ergänzt")["policies"], [])
        self.assertEqual(self.letters(policy), [])
        app = self.rows("SELECT application_id FROM issued_policies")[0]["application_id"]
        store.revoke_application(app, "customer_request")
        self.assertEqual(self.rows(f"SELECT outcome FROM {TERMINATION.rows}"), [{"outcome": "accepted"}])
        self.assertEqual(store.correct_birth_date(customer, OLDER, "Nachweis geprüft")["policies"], [])

    def test_open_application_with_the_old_date_is_not_issued(self):
        with patch.object(store, "conclude", store.application_status):
            app = self.submit()
        store.correct_birth_date(app["customer_id"], OLDER, "Nachweis geprüft")
        with self.assertRaisesRegex(ValueError, "neuen Antrag"):
            store.issue(app["id"])
        self.assertEqual(store.conclude(app["id"])["status"], "rejected")

    def test_correction_needs_reason_and_valid_changed_date(self):
        customer = self.submit()["customer_id"]
        for born, reason in ((OLDER, ""), (OLDER, None), (YOUNG, "x"), ("1980-6-1", "x"), (None, "x"), ("3000-01-01", "x")):
            with self.assertRaises(ValueError, msg=(born, reason)):
                store.correct_birth_date(customer, born, reason)
        with self.assertRaises(ValueError):
            store.correct_birth_date("unknown", OLDER, "x")

    def test_duplicate_can_be_corrected_and_then_merged(self):
        first = self.submit()["customer_id"]
        second = store.resolve_identity(self.submit(OLDER)["id"], None, True)["customer_id"]
        store.correct_birth_date(second, YOUNG, "Nachweis geprüft")
        self.assertEqual(self.submit()["status"], "identity_review")
        store.merge_customers(second, first, "Dublette")
        self.assertEqual(self.submit()["customer_id"], first)

    def test_api_allows_only_internal_corrections(self):
        customer, policy = self.policy()
        body = {"birth_date": OLDER, "reason": "Nachweis geprüft"}
        portal = dict(USERS["customer"], customer_id=customer)
        path = f"customers/{customer}/birth-date"
        self.assertIn(request("/api/customer/" + path, body, portal).status, (403, 404))
        self.assertEqual(request("/api/internal/" + path, body, portal).status, 403)
        confirm(user=portal)
        changed = request(f"/api/customer/customers/{customer}/changes",
                          {"changes": {"birth_date": OLDER}, "effective_at": self.day(0), "reason": "x"}, portal)
        self.assertEqual((changed.status, self.born(customer)), (400, YOUNG))
        self.assertEqual(request("/api/internal/" + path, dict(body, extra=1), USERS["internal"]).status, 400)
        done = request("/api/internal/" + path, body, USERS["internal"])
        self.assertEqual(done.json()["policies"], [policy])

    def test_migration_takes_only_unambiguous_dates(self):
        clear = self.submit()["customer_id"]
        mixed = self.submit(first_name="Berta", last_name="Muster", street="Anderer Weg", email="berta@example.invalid")
        self.submit(first_name="Berta", last_name="Muster", street="Anderer Weg", email="berta@example.invalid")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE application_calculations SET birth_date = ? WHERE application_id = ?", (OLDER, mixed["id"]))
            db.execute("DROP INDEX customer_versions_birth_date")
            for table in ("customer_versions", "identity_requests", "policy_changes"):
                db.execute(f"ALTER TABLE {table} DROP COLUMN birth_date")
            db.execute("PRAGMA user_version = 9")
        self.assertEqual((self.born(clear), self.born(mixed["customer_id"])), (YOUNG, None))
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(runner.version(db), runner.LATEST)
        reasons = [v["change_reason"] for v in store.customer_versions(clear)["intervals"]]
        self.assertIn("Aus den vorhandenen Anträgen übernommen.", reasons)
        self.assertEqual(store.identity_details(mixed["id"])["submitted"]["birth_date"], OLDER)


if __name__ == "__main__":
    unittest.main()
