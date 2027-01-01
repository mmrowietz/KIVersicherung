"""Sanktionsprüfung: Liste, Namensvergleich, Sperre vor jeder Zahlung, Klärung und Meldung."""
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from api_client import USERS, request
from bank_case import IBAN, LISTED, TODAY, BankCase
from test_schadenzahlung import PaymentCase as ClaimPaymentCase
from backend.database import applications as store
from backend.database import oversight_store, sanctions_store, worklist_store
from backend.jobs import daily, rulesets
from backend.modules.customers.privacy import retention
from backend.modules.oversight import register
from backend.modules.sanctions import list_file, matching

LAWYER = dict(USERS["internal"], username="legal", roles=["internal", "legal"])


def entity(reference, *names, birth=(), kind="person"):
    return (f'<sanctionEntity euReferenceNumber="{reference}"><subjectType code="{kind}"/>' + "".join(f'<nameAlias wholeName="{name}"/>' for name in names)
            + "".join(f'<birthdate birthdate="{day}"/>' for day in birth) + "</sanctionEntity>")


def listing(*entities, day="2026-12-30"):
    return f'<export generationDate="{day}T00:00:00">{"".join(entities)}</export>'.encode()


class ListTests(unittest.TestCase):
    def test_a_faulty_list_is_refused_as_a_whole(self):
        good = entity("A.1", "Zarkon Testowitsch")
        for message, content in (("kein gültiges XML", b"<export"), ("leer", b""), ("leer", listing()), ("unvollständig", listing(good, entity("A.2"))), ("doppelt", listing(good, good)),
                                 ("Dokumenttyp", b"<!DOCTYPE x>" + listing(good)), ("Datum", listing(good).replace(b"generationDate", b"datum"))):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                list_file.read(content)

    def test_shipped_list_is_marked_as_invented(self):
        content = list_file.DEMO.read_bytes()
        self.assertIn("erfunden", content.decode())
        self.assertTrue(all(item["reference"].startswith("DEMO") for item in list_file.read(content)["entries"]))


class NameTests(unittest.TestCase):
    def found(self, name, *listed):
        entries = [dict(item, id=number) for number, item in enumerate(list_file.read(listing(entity("A.1", *listed)))["entries"])]
        return [rule for _, _, rule in matching.Index(entries).search(name)]

    def test_spellings_are_found(self):
        for name in ("Zarkon Testowitsch", "TESTOWITSCH, Zarkon", "Zárkon  Testowitsch", "Zarkon Testowitch", "Zarkon Karl Testowitsch", "Zarkon-Testowitsch"):
            with self.subTest(name):
                self.assertTrue(self.found(name, "Zarkon Testowitsch"))
        self.assertTrue(self.found("Mirabella Fantasova Muesterlin", "Mirabella Fantasova-Müsterlin"))

    def test_other_people_are_not_found(self):
        for name in ("Ada Muster", "Zarkon Muster", "Zarkon", "Testowitsch", ""):
            with self.subTest(name):
                self.assertEqual(self.found(name, "Zarkon Testowitsch"), [])


class GateTests(BankCase):
    def setUp(self):
        super().setUp()
        self.listed, self.zarkon = self.contract("Zarkon", "Testowitsch")

    def credit(self, policy=None):
        store.record_payment(policy or self.listed, str(self.premium + 20), TODAY, "tester")

    def pay_out(self, policy=None):
        return store.record_payout(policy or self.listed, "20.00", TODAY, "tester", "Überzahlung")

    def hits(self):
        return store.bank_overview()["sanctions"]["hits"]

    def test_no_payment_without_a_current_list(self):
        self.credit(self.pid)
        with self.no_list(), self.assertRaisesRegex(ValueError, "nicht abrufen"):
            self.pay_out(self.pid)
        daily.run_sanctions()
        with self.no_list():
            self.pay_out(self.pid)  # Der Abruf von heute genügt.
        self.credit(self.pid)
        with self.at(self.later(1)), self.no_list(), self.assertRaisesRegex(ValueError, "nicht abrufen"):
            self.pay_out(self.pid)

    def test_no_payment_while_the_check_is_paused(self):
        self.credit(self.pid)
        daily.run_sanctions()
        oversight_store.switch(register.SANCTIONS, "paused", "Prüfung", "chefin", True, rulesets.current())
        with self.assertRaisesRegex(ValueError, "angehalten oder nicht freigegeben"):
            self.pay_out(self.pid)
        self.assertEqual(self.rows("SELECT * FROM payment_orders"), [])

    def test_the_database_itself_refuses_unchecked_payments(self):
        self.credit(self.pid)
        self.pay_out(self.pid)
        with self.assertRaisesRegex(ValueError, "angehalten"):
            self.credit() or self.pay_out()
        held = self.rows("SELECT id FROM sanctions_checks WHERE outcome = 'held'")[0]["id"]
        clear = self.rows("SELECT id FROM sanctions_checks WHERE outcome = 'clear'")[0]["id"]
        order = """INSERT INTO payment_orders (id, number, kind, recipient, iban, amount, currency, check_id, entry_id, recorded_by, recorded_at, effective_at)
                   VALUES ('x', 'x', 'bank_return', 'x', 'x', '1', 'EUR', ?, NULL, 'x', 'x', ?)"""
        payout = """INSERT INTO payments (id, policy_id, customer_id, kind, amount, currency, recorded_by, recorded_at, effective_at)
                    VALUES ('x', ?, ?, 'payout', '-1', 'EUR', 'x', 'x', 'x')"""
        with closing(store.open_store()) as db:
            for message, sql, values in (("current sanctions check", order, (held, TODAY)), ("current sanctions check", order, (clear, self.later(1))), ("needs a payment order", payout, (self.pid, self.ada))):
                with self.subTest(message), self.assertRaisesRegex(sqlite3.IntegrityError, message):
                    db.execute(sql, values)

    def test_a_hit_stops_the_payment_and_reaches_legal_the_same_day(self):
        self.credit()
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "angehalten"):
                self.pay_out()
        self.assertEqual((self.account(self.listed)["credit"], self.rows("SELECT * FROM payment_orders")), ("20.00", []))
        hit, = self.hits()
        self.assertEqual((hit["name"], hit["reference"], hit["outcome"]), (LISTED, "DEMO.1.01", None))
        case, = [item for item in worklist_store.overview()["cases"] if item["kind"] == "sanctions-hit"]
        self.assertEqual((case["due_on"], case["role"]), (TODAY, "legal"))

    def test_an_exclusion_is_remembered_until_name_or_entry_changes(self):
        daily.run_sanctions()
        hit, = self.hits()
        store.decide_hit(hit["id"], "excluded", "Anderes Geburtsdatum", "legal")
        self.credit()
        self.pay_out()
        self.assertEqual(daily.run_sanctions(self.later(1))["created"], 0)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "liste.xml"
            target.write_bytes(listing(entity("DEMO.1.01", LISTED, birth=("1970-01-01",))))
            with patch.dict(os.environ, {sanctions_store.SOURCE: str(target)}):
                self.assertEqual(daily.run_sanctions(self.later(2))["created"], 1)

    def test_a_confirmed_hit_stays_frozen_and_can_be_reported(self):
        daily.run_sanctions()
        hit = self.hits()[0]["id"]
        with self.assertRaisesRegex(ValueError, "nur ein bestätigter"):
            store.report_hit(hit, TODAY, "legal")
        for values in (("vielleicht", "x"), ("confirmed", "")):
            with self.assertRaises(ValueError):
                store.decide_hit(hit, *values, "legal")
        store.decide_hit(hit, "confirmed", "Gleiches Geburtsdatum", "legal")
        self.credit()
        with self.assertRaisesRegex(ValueError, "angehalten"):
            self.pay_out()
        with self.assertRaises(ValueError):
            store.report_hit(hit, self.later(1), "legal")
        reported = store.report_hit(hit, TODAY, "legal")
        self.assertEqual(reported["report"]["submitted_on"], TODAY)
        with self.assertRaisesRegex(ValueError, "schon gemeldet"):
            store.decide_hit(hit, "excluded", "Doch nicht", "legal")

    def test_new_list_checks_every_customer_again(self):
        self.assertEqual(daily.run_sanctions()["created"], 1)
        checks = len(self.rows("SELECT id FROM sanctions_checks"))
        daily.run_sanctions(self.later(1))
        self.assertEqual(len(self.rows("SELECT id FROM sanctions_checks")), checks, "Dieselbe Liste und dieselben Namen brauchen keine neue Prüfung.")
        name = self.rows("SELECT first_name || ' ' || last_name AS name FROM customers WHERE id = ?", self.ada)[0]["name"]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "liste.xml"
            target.write_bytes(listing(entity("NEU.1", name)))
            with patch.dict(os.environ, {sanctions_store.SOURCE: str(target)}):
                self.assertEqual(daily.run_sanctions(self.later(2))["created"], 1)
        self.assertEqual(len(self.rows("SELECT id FROM sanctions_checks")), checks + 2)

    def test_a_different_account_holder_is_checked_too(self):
        store.grant_mandate(self.pid, LISTED, IBAN, "tester")
        self.credit(self.pid)
        with self.at(self.later(30)):
            self.assertEqual(daily.run_refunds(self.later(30))["failed"], 0)
            self.assertEqual((self.account(day=self.later(30))["credit"], len(self.hits())), ("20.00", 1))
            store.decide_hit(self.hits()[0]["id"], "excluded", "Andere Person", "legal")
            daily.run_refunds(self.later(30))
            self.assertEqual(self.account(day=self.later(30))["credit"], "0.00")

    def test_an_open_or_confirmed_hit_prevents_the_erasure_of_the_customer(self):
        def blocked():
            with closing(store.open_store()) as db, patch.object(retention.holders, "ever_held", return_value=[]):
                return retention.customer_units(db, self.zarkon, self.later(3000))[-1].blocked
        self.assertIsNone(blocked())
        daily.run_sanctions()
        hit = self.hits()[0]["id"]
        self.assertEqual(blocked(), retention.OPEN_HIT)
        store.decide_hit(hit, "confirmed", "Gleiches Geburtsdatum", "legal")
        self.assertEqual(blocked(), retention.OPEN_HIT)
        store.decide_hit(hit, "excluded", "Irrtum", "legal")
        self.assertIsNone(blocked())

    def test_only_legal_decides(self):
        daily.run_sanctions()
        hit = self.hits()[0]["id"]
        body = {"outcome": "excluded", "reason": "Anderes Geburtsdatum"}
        self.assertEqual(request(f"/api/internal/sanctions/hits/{hit}/decision", body, USERS["internal"]).status, 403)
        self.assertEqual(request(f"/api/internal/sanctions/hits/{hit}/report", {"submitted_on": TODAY}, USERS["internal"]).status, 403)
        self.assertEqual(request("/api/internal/sanctions/hits/99/decision", body, LAWYER).status, 404)
        answer = request(f"/api/internal/sanctions/hits/{hit}/decision", body, LAWYER)
        self.assertEqual((answer.status, answer.json()["sanctions"]["hits"][0]["outcome"], answer.json()["can_decide"]), (200, "excluded", True))

    def test_disclosure_does_not_mention_the_check(self):
        daily.run_sanctions()
        self.assertNotIn("sanctions", json.dumps(store.disclose(self.zarkon, "Anfrage", "tester", ())))


class ClaimGateTests(ClaimPaymentCase):
    def test_listed_recipient_keeps_the_approval_open(self):
        claim = self.propose(self.decided(), recipient="claimant", name=LISTED)
        with self.assertRaisesRegex(ValueError, "angehalten"):
            self.approve(claim)
        claim = store.claim_details(claim["id"])
        self.assertEqual((claim["items"][0]["payments"][0]["state"], self.money(claim)[0]), ("pending", "0.00"))
        hit, = store.bank_overview()["sanctions"]["hits"]
        store.decide_hit(hit["id"], "excluded", "Andere Person", "legal")
        self.assertEqual(self.money(self.approve(claim))[0], "80.50")
        with closing(store.open_store()) as db:
            order = db.execute("SELECT kind, recipient, customer_id FROM payment_orders").fetchone()
        self.assertEqual(tuple(order), ("claim", LISTED, None))


if __name__ == "__main__":
    unittest.main()
