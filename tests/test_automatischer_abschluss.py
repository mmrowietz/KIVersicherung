"""Automatischer Abschluss: vom Antrag zum Vertrag oder zu einem begründeten Ende, siehe docs/vertrag/automatischer-abschluss.md."""
import io
import re
import sqlite3
import threading
import unittest
from contextlib import redirect_stdout
from datetime import timedelta
from unittest.mock import patch

from api_client import USERS, agree, consents, request
from demo_customers import DEMO_CUSTOMER
from test_angebote import INPUTS, OfferCase, PERSON, START, TODAY
from backend.database import applications as store
from backend.database import conclusion_store
from backend.database.paths import data_dir
from backend.jobs import daily
from backend.modules.customers.proofs import RULES
from backend.modules.products.pricing import price
from backend.processes.policy_issuance import service as issuance


class ConclusionCase(OfferCase):
    def setUp(self):
        super().setUp()
        self.ada = self.submit()["customer_id"]

    def submit(self, existing=False, start=START, inputs=INPUTS, **person):
        return issuance.submit({"inputs": inputs, "effective_at": start, "customer": dict(DEMO_CUSTOMER, **person),
                                "existing_customer": existing, "consents": consents(inputs, start)}, "public")

    def status(self, app):
        return store.application_status(app["id"])["status"]

    def codes(self):
        """Codes zu Anträgen aus der simulierten Postablage, ohne Einladungen ins Kundenportal."""
        folder = data_dir() / "postausgang"
        known = {row["id"] for row in self.rows("SELECT id FROM application_letters")}
        # Hinter dem festen Text suchen: Auch Ziffernblöcke der Antragsnummer können wie ein Code aussehen.
        return [re.search(r"diesen Code ein: ([A-Z0-9]{4}(?:-[A-Z0-9]{4}){2})$", file.read_text(), re.M)[1] for file in folder.glob("*.txt")
                if file.stem in known] if folder.exists() else []

    def letters(self, app):
        return [letter["kind"] for letter in store.application_letters(app["id"])]

    def run_day(self):
        with redirect_stdout(io.StringIO()):
            return daily.run_conclusions()


class IdentityTests(ConclusionCase):
    def test_new_person_gets_a_contract_at_once(self):
        app = self.submit(first_name="Berta", email="berta@example.invalid")
        self.assertEqual(app["status"], "issued")
        self.assertLessEqual({"policy", "invoice"}, {doc["kind"] for doc in self.rows("SELECT kind FROM documents WHERE policy_id = ?", app["policy_id"])})
        self.assertEqual(self.letters(app), [])

    def test_similar_person_who_is_no_customer_becomes_a_new_one(self):
        app = self.submit(first_name="Anna")
        self.assertEqual(app["status"], "issued")
        self.assertNotEqual(app["customer_id"], self.ada)
        self.assertEqual([a["possible_duplicate"] for a in store.list_applications() if a["id"] == app["id"]], [True])
        self.assertEqual(self.codes(), [])

    def test_code_goes_only_to_the_stored_address(self):
        app = self.submit(True, street="Neue Straße", city="Neustadt")
        self.assertEqual(app["status"], "identity_review")
        letter, = store.application_letters(app["id"])
        self.assertIn("Testweg 1", letter["content"])
        code, = self.codes()
        for text in ("Neue Straße", app["id"], code):
            self.assertNotIn(text, letter["content"])
        stored = str([dict(row) for table in ("application_inquiries", "application_letters") for row in self.rows(f"SELECT * FROM {table}")])
        self.assertNotIn(code.replace("-", ""), stored.replace("-", ""))
        self.assertEqual(store.confirm_by_code(app["id"], code.lower().replace("-", " "))["customer_id"], self.ada)
        self.assertEqual((self.status(app), self.codes()), ("rejected", []))  # Vertragsgrenze: Ada hat schon einen Vertrag
        self.assertEqual(self.letters(app), ["identity_code", "refusal"])

    def test_no_letter_to_household_members_or_namesakes(self):
        other = dict(INPUTS, birth_date="1980-02-02")
        for person in ({"first_name": "Anna"}, {"inputs": other}, {"street": "Fern", "email": "andere@example.invalid", "inputs": other}):
            with self.subTest(person):
                self.assertEqual(self.submit(True, **person)["status"], "identity_review")
                self.assertEqual(self.codes(), [])

    def test_strangers_cannot_flood_a_customer_with_codes(self):
        for number in range(RULES.open_codes + 1):
            self.assertEqual(self.submit(True, street=f"Weg {number}")["status"], "identity_review")
        self.assertEqual(len(self.codes()), RULES.open_codes)

    def test_missing_proof_leads_to_a_separate_customer_after_the_last_day(self):
        app = self.submit(True, street="Neue Straße")
        with self.at(RULES.proof_days):
            self.run_day()
            self.assertEqual(self.status(app), "identity_review")
        with self.at(RULES.proof_days + 1):
            with self.assertRaises(store.NotProven):
                store.confirm_by_code(app["id"], self.codes()[0])
            self.run_day()
            self.assertEqual(self.status(app), "issued")
        self.assertNotEqual(store.application_status(app["id"])["customer_id"], self.ada)
        self.assertEqual(self.codes(), [])

    def test_outdated_data_end_the_application(self):
        store.change_customer(self.ada, {"street": "Neuer Weg"}, str(TODAY), "Umzug")
        app = self.submit()  # die frühere Anschrift
        self.assertEqual(app["status"], "identity_review")
        self.assertIn("Neuer Weg", store.application_letters(app["id"])[0]["content"])
        with self.at(RULES.proof_days + 1):
            self.run_day()
            self.run_day()
        self.assertEqual((self.status(app), self.letters(app)), ("expired", ["identity_code", "refusal"]))
        self.assertEqual(len(self.rows("SELECT 1 FROM customers")), 1)

    def test_five_failures_lock_the_code(self):
        app = self.submit(True, street="Neue Straße")
        code, = self.codes()
        errors = set()
        for wrong in ["falsch"] * RULES.attempts + [code]:
            with self.assertRaises(store.NotProven) as caught:
                store.confirm_by_code(app["id"], wrong)
            errors.add(str(caught.exception))
        for reference in ("unbekannt", None):
            with self.assertRaises(store.NotProven) as caught:
                store.confirm_by_code(reference, code)
            errors.add(str(caught.exception))
        self.assertEqual((len(errors), len(self.rows("SELECT 1 FROM application_inquiry_attempts"))), (1, RULES.attempts))
        self.assertEqual(store.confirm_by_account(app["id"], self.ada)["customer_id"], self.ada)  # Das Portal bleibt offen.

    def test_portal_assigns_only_to_the_matching_customer(self):
        other = self.submit(first_name="Berta", last_name="Fremd", street="Fern", email="b@example.invalid",
                            inputs=dict(INPUTS, birth_date="1970-01-01"))["customer_id"]
        app = self.submit(True, street="Neue Straße")
        with self.assertRaises(store.NotProven):
            store.confirm_by_account(app["id"], other)
        self.assertEqual(self.rows("SELECT 1 FROM application_inquiry_attempts"), [])
        self.assertEqual(store.confirm_by_account(app["id"], self.ada)["customer_id"], self.ada)

    def test_staff_decision_closes_the_inquiry(self):
        app = self.submit(True, street="Neue Straße")
        result = issuance.resolve_identity(app["id"], None, True)
        self.assertEqual((result["status"], self.codes()), ("issued", []))
        self.assertEqual(self.rows("SELECT outcome FROM application_inquiry_results"), [{"outcome": "obsolete"}])

    def test_withdrawal_ends_the_inquiry(self):
        app = self.submit(True, street="Neue Straße")
        store.revoke_application(app["id"], "customer_request")
        self.run_day()
        self.assertEqual((self.status(app), self.codes(), self.letters(app)), ("revoked", [], ["identity_code"]))


class StartTests(ConclusionCase):
    def waiting(self, **person):
        """Antrag mit Nachweis, dessen Beginn vor dem Nachweis liegt."""
        return self.submit(True, start=str(TODAY + timedelta(days=2)), street="Neue Straße", **person)

    def test_past_start_is_refused(self):
        with self.assertRaisesRegex(ValueError, "Vergangenheit"):
            self.submit(start=str(TODAY - timedelta(days=1)))

    def test_moved_start_needs_consent_to_the_new_premium(self):
        born = TODAY + timedelta(days=6)  # Der Geburtstag liegt zwischen altem und neuem Beginn.
        inputs = dict(INPUTS, birth_date=f"{born.year - 40}-{born:%m-%d}")
        app = self.waiting(first_name="Berta", inputs=inputs)
        self.assertEqual(app["status"], "identity_review")
        self.assertEqual(self.codes(), [])
        with self.at(RULES.proof_days + 1):
            self.run_day()  # Neuer Kunde, aber der Beginn ist verstrichen.
            self.assertEqual(self.status(app), "start_confirmation")
            code, = self.codes()
            question = store.confirm_by_code(app["id"], code)
            tomorrow = str(TODAY + timedelta(days=RULES.proof_days + 2))
            self.assertEqual((question["status"], question["effective_at"], self.status(app)), ("confirm_start", tomorrow, "start_confirmation"))
            self.assertEqual(question["premium"], price("phv-demo", "demo-2", inputs, tomorrow)[1]["premium"])
            self.assertEqual(store.confirm_by_code(app["id"], code, str(TODAY))["status"], "confirm_start")
            result = store.confirm_by_code(app["id"], code, tomorrow)
            self.assertEqual((result["status"], result["effective_at"]), ("issued", tomorrow))
            self.assertEqual(len(store.calculation_history(app["id"])), 2)
            self.assertEqual([i["effective_at"] >= tomorrow for i in store.list_policies(result["customer_id"])], [True])

    def test_missing_consent_ends_the_application(self):
        app = self.waiting(first_name="Berta")
        with self.at(RULES.proof_days + 1):
            self.run_day()
        with self.at(2 * RULES.proof_days + 2):
            self.run_day()
        self.assertEqual((self.status(app), self.codes(), self.letters(app)), ("expired", [], ["start_code", "refusal"]))

    def test_older_applications_wait_for_the_customer(self):
        inputs, quote = price("phv-demo", "demo-2", INPUTS, START)
        app = store.submit(inputs, quote, START, customer=dict(DEMO_CUSTOMER, first_name="Clara", street="Fern", email="c@example.invalid"))
        self.assertEqual(app["status"], "accepted")
        self.run_day()
        self.assertEqual(self.status(app), "start_confirmation")
        with self.assertRaisesRegex(ValueError, "Beginn bestätigen"):
            store.issue_by_staff(app["id"])
        code, = self.codes()
        self.assertEqual(store.confirm_by_code(app["id"], code)["status"], "confirm_start")
        self.assertEqual(store.confirm_by_code(app["id"], code, START)["status"], "issued")


class ReliabilityTests(ConclusionCase):
    def test_technical_failure_keeps_the_application_and_is_repeated(self):
        with patch.object(conclusion_store, "_issue", side_effect=sqlite3.OperationalError("gesperrt")), redirect_stdout(io.StringIO()):
            app = self.submit(first_name="Berta", street="Fern", email="b@example.invalid")
            self.assertEqual((app["status"], app["policy_id"]), ("accepted", None))
            self.assertEqual(self.run_day()["failed"], 1)
        self.run_day()
        self.assertEqual(self.status(app), "issued")
        self.assertEqual(self.run_day()["checked"], 0)

    def test_parallel_runs_create_one_contract(self):
        with patch.object(conclusion_store, "_issue", side_effect=RuntimeError), redirect_stdout(io.StringIO()):
            app = self.submit(first_name="Berta", street="Fern", email="b@example.invalid")
        start = threading.Barrier(4)

        def run():
            start.wait()
            store.advance(app["id"])
        threads = [threading.Thread(target=run) for _ in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(len(self.rows("SELECT 1 FROM issued_policies WHERE application_id = ?", app["id"])), 1)

    def test_blocked_customer_gets_no_contract_and_no_letter(self):
        with patch.object(conclusion_store, "_issue", side_effect=RuntimeError), redirect_stdout(io.StringIO()):
            app = self.submit(first_name="Berta", street="Fern", email="b@example.invalid")
        store.place_measure(app["customer_id"], "restriction", "Streit", "tester")
        self.run_day()
        self.assertEqual((self.status(app), self.letters(app)), ("rejected", []))
        store.lift_measure(app["customer_id"], "restriction", "Geklärt", "tester")
        self.run_day()
        self.assertEqual((self.status(app), self.letters(app)), ("rejected", ["refusal"]))

    def test_decisions_name_the_rules(self):
        app = self.submit(first_name="Anna")
        self.assertIn(RULES.version, [row["ruleset"] for row in self.rows("SELECT ruleset FROM identity_decisions WHERE application_id = ?", app["id"])])
        self.assertEqual(self.rows("SELECT ruleset, channel FROM application_intakes WHERE application_id = ?", app["id"]),
                         [{"ruleset": RULES.version, "channel": "public"}])

    def test_records_are_final_and_only_one_inquiry_is_open(self):
        app = self.submit(True, street="Neue Straße")
        for sql in ("UPDATE application_inquiries SET deadline = '2099-01-01'", "UPDATE application_letters SET kind = 'refusal'",
                    "INSERT INTO application_inquiries (application_id, kind, deadline, ruleset, recorded_at, effective_at) "
                    f"VALUES ('{app['id']}', 'start', 'x', 'x', 'x', 'x')"):
            with self.subTest(sql[:40]), self.assertRaises(sqlite3.IntegrityError):
                self.execute(sql)


class RouteTests(ConclusionCase):
    def send(self, existing, **person):
        answer = request("/api/public/applications", {"inputs": INPUTS, "effective_at": START, "existing_customer": existing,
                                                      "consents": consents(INPUTS, START),
                                                      "customer": dict(DEMO_CUSTOMER, **person)})
        self.assertEqual(answer.status, 200, answer.wfile.getvalue())
        return answer.json()

    def test_public_answers_do_not_reveal_customers(self):
        answers = [self.send(existing, **person) for existing in (False, True)
                   for person in ({}, {"first_name": "Anna"}, {"last_name": "Neu", "street": "Fern", "email": f"n{existing}@example.invalid"})]
        self.assertEqual(len({str(dict(answer, reference="")) for answer in answers}), 1)

    def test_confirmation_by_code_and_account(self):
        app = self.send(True, street="Neue Straße")
        path = f"applications/{app['reference']}/confirmation"
        self.assertEqual(request("/api/public/" + path, {"code": "falsch"}).status, 400)
        self.assertEqual(request("/api/public/" + path, {"code": self.codes()[0], "customer_id": self.ada}).status, 400)
        ada = dict(USERS["customer"], customer_id=self.ada)
        self.assertEqual(request("/api/customer/" + path, {}, dict(ada, customer_id="fremd")).status, 400)
        answer = request("/api/public/" + path, {"code": self.codes()[0]})
        self.assertEqual((answer.status, set(answer.json())), (200, {"status", "message"}))
        again = self.send(True, street="Neue Straße")
        result = request(f"/api/customer/applications/{again['reference']}/confirmation", {}, ada)
        self.assertEqual((result.status, result.json()["status"]), (200, "rejected"))
        self.assertNotIn("customer_id", result.json())

    def test_answer_about_being_a_customer_must_be_a_choice(self):
        body = {"inputs": INPUTS, "effective_at": START, "customer": DEMO_CUSTOMER, "existing_customer": "ja",
                "consents": consents(INPUTS, START)}
        self.assertEqual(request("/api/public/applications", body).status, 400)

    def test_offer_follows_the_same_rules(self):
        offer = self.offer()
        agreed = agree(issuance.offer_information(offer["id"]))
        app = issuance.accept_offer(offer["id"], dict(PERSON, street="Neue Straße"), True, "public", agreed)
        self.assertEqual(app["status"], "identity_review")


if __name__ == "__main__":
    unittest.main()
