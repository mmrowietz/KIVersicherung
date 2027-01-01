"""Zahlungsverkehr: Auszug einlesen, Umsätze zuordnen und klären, Mahnpause, Guthaben auszahlen und täglicher Vergleich."""
import io
import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stdout
from decimal import Decimal as D
from unittest.mock import patch

import reasons
from api_client import USERS, Handler, request
from demo_customers import DEMO_CUSTOMER
from bank_case import IBAN, LISTED, OTHER_IBAN, TODAY, BankCase
from test_schadenzahlung import PaymentCase as ClaimPaymentCase
from test_todesfall import CONTACT
from test_versichererkuendigung import InsurerCase
from backend.api import routes
from backend.database import applications as store
from backend.database import bank_store, clock, oversight_store, worklist_store
from backend.jobs import bank_sample, daily, rulesets
from backend.modules.bank import statement_file
from backend.modules.oversight import register

BERND = USERS["internal"]


class ImportTests(BankCase):
    def test_the_same_file_twice_books_once(self):
        content = bank_sample.statement([self.entry(self.premium, self.invoice["number"])], TODAY)
        first = store.import_statement(content, "tester")
        self.assertEqual((first["new"], first["assigned"], first["known_file"]), (1, 1, False))
        again = store.import_statement(content, "tester")
        self.assertEqual((again["new"], again["known_file"]), (0, True))
        self.assertEqual((self.account()["balance"], len(self.account()["payments"])), ("0.00", 1))

    def test_parallel_imports_book_once(self):
        content = bank_sample.statement([self.entry(self.premium, self.invoice["number"])], TODAY)
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: store.import_statement(content, "tester"), range(4)))
        self.assertEqual(sum(item["new"] for item in results), 1)
        self.assertEqual(len(self.account()["payments"]), 1)

    def test_overlapping_statements_book_each_entry_once(self):
        known = self.entry("10.00", self.invoice["number"], bank_reference="BANK-1")
        self.load(known)
        result = store.import_statement(bank_sample.statement([known, self.entry("5.00", self.invoice["number"], bank_reference="BANK-2")], TODAY, "1000.00"), "tester")
        self.assertEqual((result["entries"], result["new"]), (2, 1))
        self.assertEqual(self.account()["paid"], "15.00")
        with self.assertRaisesRegex(ValueError, "andere Angaben"):
            store.import_statement(bank_sample.statement([dict(known, amount="11.00")], TODAY), "tester")
        self.assertEqual(self.account()["paid"], "15.00")

    def test_a_faulty_file_changes_nothing(self):
        good = self.entry("10.00", self.invoice["number"])
        made = lambda *items, **more: bank_sample.statement(items or (good,), TODAY, **more)
        broken = {
            "unvollständig": made(closing_balance="99.00"), "Demokonto": made(account="DE89370400440532013000"), "kein gültiges XML": b"<Document>",
            "kein Kontoauszug": b"<Document/>", "Dokumenttyp": made().replace(b"<Document", b'<!DOCTYPE a SYSTEM "x"><Document', 1), "nur EUR": made().replace(b'Ccy="EUR"', b'Ccy="USD"'),
            "doppelt": made(dict(good, bank_reference="A"), dict(good, bank_reference="A")), "Kennung der Bank fehlt": made(dict(good, bank_reference="WEG")).replace(b"<AcctSvcrRef>WEG</AcctSvcrRef>", b""),
            "Sammelbuchungen": made().replace(b"</TxDtls>", b"</TxDtls><TxDtls/>", 1), "Vorgemerkte": made().replace(b"BOOK", b"PDNG"), "Tage": made(dict(good, booked_on=self.later(1))),
            "Betrag": made().replace(b">10.00<", b">1e1<"), "Zukunft": bank_sample.statement([good], self.later(1))}
        for message, content in broken.items():
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                store.import_statement(content, "tester")
        for table in ("bank_statements", "bank_entries", "payments"):
            self.assertEqual(self.rows(f"SELECT * FROM {table}"), [], table)

    def test_stored_traffic_is_final(self):
        self.load(self.entry("10.00", self.invoice["number"]), self.entry("-1.00"))
        with closing(store.open_store()) as db:
            for statement in ("DELETE FROM bank_entries", "UPDATE bank_entries SET amount = '1'", "UPDATE bank_statements SET closing = '1'", "DELETE FROM bank_assignments"):
                with self.subTest(statement), self.assertRaisesRegex(sqlite3.IntegrityError, "final"):
                    db.execute(statement)

    def test_sample_command_writes_a_readable_statement(self):
        content = bank_sample.sample()
        found = statement_file.read(content)
        self.assertEqual([item["direction"] for item in found["entries"]], ["credit", "credit", "debit"])
        self.assertEqual(store.import_statement(content, "tester")["unclear"], 2)
        self.assertEqual(self.account()["balance"], "0.00")


class MatchingTests(BankCase):
    def booked(self, *items):
        self.load(*items)
        return [(item["outcome"], item["policy_id"]) for item in self.recent()]

    def test_what_the_payer_names_comes_first(self):
        other, _ = self.contract("Emil", "Muster")
        number = self.account(other)["invoices"][0]["number"]
        self.assertEqual(self.booked(self.entry(self.premium, f"Beitrag {number} danke")), [("booked", other)])
        self.assertEqual((self.account()["paid"], self.account(other)["balance"]), ("0.00", "0.00"))

    def test_numbers_survive_line_breaks_and_other_spellings(self):
        for purpose in (self.invoice["number"].lower(), self.invoice["number"].replace("-", " "), self.invoice["number"][:9] + " " + self.invoice["number"][9:], "Vertrag " + self.pid, self.pid.replace("-", "")):
            with self.subTest(purpose):
                self.assertEqual(self.load(self.entry("1.00", purpose))["assigned"], 1)

    def test_known_account_needs_exactly_one_open_charge(self):
        store.grant_mandate(self.pid, "Ada", IBAN, "tester")
        self.assertEqual(self.load(self.entry("7.77", "Ohne Angabe"))["unclear"], 1)
        self.assertEqual(self.load(self.entry(self.premium, "Ohne Angabe"))["assigned"], 1)
        self.assertEqual(self.load(self.entry(self.premium, "Ohne Angabe"))["unclear"], 1, "Der Beitrag ist schon bezahlt.")

    def test_name_or_amount_alone_never_books(self):
        self.load(self.entry(self.premium, "Beitrag"))
        waiting = self.waiting()
        self.assertEqual((len(waiting), self.account()["payments"]), (1, []))
        self.assertEqual({item["customer_id"] for item in waiting[0]["candidates"]}, {self.ada})

    def test_two_numbers_go_to_a_person(self):
        other, _ = self.contract("Emil", "Muster")
        self.load(self.entry("20.00", f"{self.invoice['number']} {self.account(other)['invoices'][0]['number']}"))
        self.assertEqual(self.waiting()[0]["reason"], "conflict")

    def test_an_entry_recorded_by_hand_is_only_linked(self):
        payment = store.record_payment(self.pid, str(self.premium), TODAY, "tester")["id"]
        self.load(self.entry(self.premium, self.invoice["number"]))
        self.assertEqual([item["id"] for item in self.account()["payments"]], [payment])
        self.assertEqual(self.recent()[0]["outcome"], "linked")

    def test_chargeback_reopens_the_invoice_and_informs_the_customer(self):
        self.load(self.entry(self.premium, self.invoice["number"], end_to_end="EINZUG-1"))
        self.load(self.entry(-self.premium, "Rückgabe", end_to_end="EINZUG-1", return_code="AC04"))
        self.assertEqual(self.recent()[0]["outcome"], "charged_back")
        self.assertEqual(D(self.account()["balance"]), self.premium)
        letter, = self.documents("chargeback")
        self.assertNotIn("AC04", letter["content"])
        self.load(self.entry(-self.premium, "Rückgabe", end_to_end="EINZUG-1", return_code="AC04"))
        self.assertEqual((self.waiting()[0]["reason"], len(self.documents("chargeback"))), ("return_unmatched", 1))


class ClarificationTests(BankCase):
    begins_in = -60

    def turn(self, state):
        oversight_store.switch(register.BANK, state, "Prüfung", "chefin", True, rulesets.current())

    def unclear(self, **more):
        self.load(self.entry("20.00", "Danke", **more))
        return self.waiting()[0]

    def test_an_unclear_payment_stops_dunning_only_for_possible_payers(self):
        other, _ = self.contract("Emil", "Muster", -60)
        self.unclear()
        self.assertEqual(daily.run_dunning()["created"], 1)
        self.assertEqual([bool(self.account(policy)["dunning"]["cases"]) for policy in (self.pid, other)], [False, True])
        hold = self.account()["dunning"]["hold"]
        self.assertEqual((hold["kind"], hold["reason"]), ("bank", "Ein Zahlungseingang wird geklärt"))
        store.explain_entry(self.waiting()[0]["id"], "Spende an einen anderen", "tester")
        self.assertEqual(daily.run_dunning()["created"], 1)

    def test_entries_not_yet_read_stop_all_dunning(self):
        self.turn("paused")
        self.load(self.entry(self.premium, self.invoice["number"]))
        self.assertEqual((daily.run_dunning()["created"], len(self.waiting()), store.bank_overview()["pending"]), (0, 1, 1))
        self.turn("running")
        self.assertEqual(daily.run_bank()["failed"], 0)
        self.assertEqual((self.waiting(), self.account()["balance"]), ([], "0.00"))

    def test_one_possible_payer_is_asked_without_amount_and_sender(self):
        self.portal("ada", self.ada)
        entry = self.unclear()
        conversation = store.conversation_details(entry["conversation_id"], customer_id=self.ada)
        text = json.dumps(conversation, ensure_ascii=False)
        self.assertEqual(conversation["state"], "replied")
        for secret in ("20.00", "20,00", "Danke", IBAN, "Demobank"):
            self.assertNotIn(secret, text)

    def test_several_payers_or_only_the_amount_ask_nobody(self):
        other, emil = self.contract("Emil", "Muster", -60)
        self.portal("ada", self.ada)
        self.portal("emil", emil)
        store.grant_mandate(other, "Emil", OTHER_IBAN, "tester")
        self.assertIsNone(self.unclear(iban=OTHER_IBAN)["conversation_id"])
        self.load(self.entry(self.premium, "Danke", name="Niemand Bekanntes"))
        entry = self.waiting()[-1]
        self.assertEqual(({item["basis"] for item in entry["candidates"]}, entry["conversation_id"]), ({"amount"}, None))

    def test_a_person_assigns_an_entry_once(self):
        entry = self.unclear()["id"]
        for number in ("RE-2000-000001", "", None, 3):
            with self.subTest(number), self.assertRaises(ValueError):
                store.assign_entry(entry, number, "Laut Rückfrage", "tester")
        with self.assertRaises(ValueError):
            store.assign_entry(entry, self.pid, "", "tester")
        store.assign_entry(entry, self.pid, "Laut Rückfrage", "tester")
        self.assertEqual((self.account()["paid"], self.waiting()), ("20.00", []))
        with self.assertRaisesRegex(ValueError, "bereits zugeordnet"):
            store.assign_entry(entry, self.pid, "Noch einmal", "tester")
        with self.assertRaises(bank_store.UnknownEntry):
            store.assign_entry(999, self.pid, "Gibt es nicht", "tester")

    def test_a_person_books_an_unmatched_chargeback(self):
        store.record_payment(self.pid, "20.00", TODAY, "tester")
        self.load(self.entry("-20.00", "Rückgabe", return_code="MD06"))
        entry = self.waiting()[0]["id"]
        store.assign_entry(entry, self.invoice["number"], "Betrag und Tag passen", "tester")
        self.assertEqual((self.account()["paid"], len(self.documents("chargeback"))), ("0.00", 1))

    def test_money_goes_back_only_to_its_sender_after_the_check(self):
        entry = self.unclear(name="Fremde Person", iban=OTHER_IBAN)["id"]
        with self.no_list(), self.assertRaisesRegex(ValueError, "Sanktionsliste"):
            store.send_back(entry, "Gehört niemandem", "tester")
        store.send_back(entry, "Gehört niemandem", "tester")
        order, = self.rows("SELECT * FROM payment_orders")
        self.assertEqual((order["kind"], order["recipient"], order["iban"], order["amount"]), ("bank_return", "Fremde Person", OTHER_IBAN, "20.00"))
        self.load(self.entry("-20.00", order["number"], name="Fremde Person", iban=OTHER_IBAN))
        self.assertEqual((self.recent()[0]["outcome"], self.waiting()), ("confirmed", []))

    def test_listed_sender_gets_nothing_back(self):
        entry = self.unclear(name=LISTED, iban=OTHER_IBAN)["id"]
        with self.assertRaisesRegex(ValueError, "angehalten"):
            store.send_back(entry, "Gehört niemandem", "tester")
        self.assertEqual((self.rows("SELECT * FROM payment_orders"), len(self.waiting()), len(store.bank_overview()["sanctions"]["hits"])), ([], 1, 1))

    def test_worklist_shows_open_entries_until_they_are_settled(self):
        entry = self.unclear()["id"]
        shown = [item for item in worklist_store.overview()["cases"] if item["kind"] == "bank-entry"]
        self.assertEqual([item["key"] for item in shown], [str(entry)])
        store.explain_entry(entry, "Spende", "tester")
        self.assertFalse([item for item in worklist_store.overview()["cases"] if item["kind"] == "bank-entry"])


class CreditCase(BankCase):
    def credit(self, amount="20.00", **more):
        store.record_payment(self.pid, str(self.premium + D(amount)), TODAY, "tester", **more)

    def refunds(self, day=None):
        with self.at(day or TODAY):
            return daily.run_refunds(day or TODAY)


class CreditTests(CreditCase):
    def test_running_contract_keeps_a_credit_for_thirty_days(self):
        store.grant_mandate(self.pid, "Ada", IBAN, "tester")
        self.credit()
        self.refunds(self.later(29))
        self.assertEqual(self.account(day=self.later(29))["credit"], "20.00")
        self.refunds(self.later(30))
        account = self.account(day=self.later(30))
        self.assertEqual((account["credit"], account["refund"]["cause"], account["refund"]["state"]), ("0.00", "idle", "paid"))
        order, = self.rows("SELECT * FROM payment_orders")
        self.assertEqual((order["iban"], order["amount"], order["recipient"]), (IBAN, "20.00", "Ada"))

    def test_changed_account_waits_seven_days(self):
        self.credit()
        store.grant_mandate(self.pid, "Ada", IBAN, "tester")
        self.refunds(self.later(0))
        with self.at(self.later(29)):
            store.grant_mandate(self.pid, "Fremd", OTHER_IBAN, "tester")
        self.refunds(self.later(30))
        refund = self.account(day=self.later(30))["refund"]
        self.assertEqual((refund["state"], refund["waits_until"]), ("ordered", self.later(36)))
        self.refunds(self.later(35))
        self.assertEqual(self.rows("SELECT * FROM payment_orders"), [])
        self.refunds(self.later(36))
        self.assertEqual(self.rows("SELECT iban FROM payment_orders"), [{"iban": OTHER_IBAN}])

    def test_returned_payout_restores_the_credit_and_blocks_the_account(self):
        store.grant_mandate(self.pid, "Ada", IBAN, "tester")
        self.credit()
        self.refunds(self.later(30))
        order, = self.rows("SELECT * FROM payment_orders")
        with self.at(self.later(31)):
            self.load(self.entry("-20.00", order["number"]), day=self.later(31))
            self.load(self.entry("20.00", "Konto erloschen", end_to_end=order["number"]), day=self.later(31))
        self.assertEqual([item["outcome"] for item in self.recent()], ["returned_payout", "confirmed"])
        self.assertEqual(self.account(day=self.later(31))["credit"], "20.00")
        self.refunds(self.later(61))
        account = self.account(day=self.later(61))
        self.assertEqual((account["credit"], account["refund"]["state"]), ("20.00", "account_missing"))
        with self.at(self.later(61)), self.assertRaisesRegex(ValueError, "kam eine Auszahlung zurück"):
            store.name_refund_account(self.pid, self.ada, "Ada", IBAN, "ada")

    def test_no_payout_after_a_death_report(self):
        store.grant_mandate(self.pid, "Ada", IBAN, "tester")
        self.credit()
        with self.at(self.later(1)):
            store.report_death(self.ada, TODAY, "Sterbeurkunde", CONTACT, "tester")
        self.refunds(self.later(40))
        self.assertEqual(self.rows("SELECT * FROM payment_orders"), [])
        with self.at(self.later(40)):
            self.assertIn("credit", {item["kind"] for item in worklist_store.overview()["cases"]})

    def test_missing_account_reaches_the_worklist_after_two_weeks(self):
        self.credit()
        self.refunds(self.later(30))
        for day, expected in ((43, False), (44, True)):
            with self.at(self.later(day)):
                self.assertEqual("credit" in {item["kind"] for item in worklist_store.overview()["cases"]}, expected, day)


class EndedCreditTests(CreditCase):
    term_days = 45  # Der Vertrag endet in fünf Tagen.

    def test_ended_contract_pays_at_once_to_a_named_account(self):
        store.record_payment(self.pid, str(D(self.account()["balance"]) + 20), TODAY, "tester")
        self.refunds(self.later(4))
        self.assertIsNone(self.account(day=self.later(4))["refund"])
        end = self.account(day=self.later(5))
        self.refunds(self.later(6))
        account = self.account(day=self.later(6))
        self.assertEqual((end["credit"], account["refund"]["cause"], account["refund"]["state"]), ("20.00", "ended", "account_missing"))
        with self.at(self.later(6)):
            store.name_refund_account(self.pid, self.ada, "Ada", IBAN, "ada")
        self.refunds(self.later(6))
        self.assertEqual(self.account(day=self.later(6))["credit"], "0.00")
        self.assertNotIn(IBAN, json.dumps(self.rows("SELECT content FROM documents")))


class ReconciliationTests(BankCase):
    def kinds(self):
        return [item["kind"] for item in store.bank_overview()["deviations"]]

    def test_booked_but_never_received(self):
        self.load(self.entry("-1.00", "Entgelt"))
        payment = store.record_payment(self.pid, "10.00", TODAY, "tester")["id"]
        for day, expected in ((6, []), (7, ["unbanked"])):
            with self.at(self.later(day)):
                self.load(self.entry("-1.00", "Entgelt"), day=self.later(day))
                self.assertEqual(self.kinds(), expected)
        with self.at(self.later(7)):
            daily.run_bank(self.later(7))
            self.assertEqual(store.bank_overview()["reconciled"]["count"], 1)
            self.assertIn("bank-deviation", {item["kind"] for item in worklist_store.overview()["cases"]})
            store.clear_deviation("unbanked", payment, "Bar gezahlt", "tester")
            self.assertEqual(self.kinds(), [])
            with self.assertRaisesRegex(ValueError, "besteht nicht mehr"):
                store.clear_deviation("unbanked", payment, "Noch einmal", "tester")

    def test_ordered_but_never_confirmed(self):
        self.load(self.entry("-1.00", "Entgelt"))
        entry = self.waiting()[0]["id"]
        store.explain_entry(entry, "Entgelt", "tester")
        self.load(self.entry("20.00", "Danke", name="Fremde Person", iban=OTHER_IBAN))
        store.send_back(self.waiting()[0]["id"], "Gehört niemandem", "tester")
        with self.at(self.later(14)):
            self.load(self.entry("-1.00", "Entgelt"), day=self.later(14))
            self.assertEqual(self.kinds(), ["unconfirmed"])

    def test_missing_statement_and_reversed_booking(self):
        self.load(self.entry("10.00", self.invoice["number"]))
        store.import_statement(bank_sample.statement([self.entry("-1.00")], TODAY, "500.00", opened_on=TODAY), "tester")
        self.assertEqual(self.kinds(), [])  # Beide gelten für denselben Tag
        with self.at(self.later(1)):
            store.import_statement(bank_sample.statement([self.entry("-1.00")], self.later(1), "7.00"), "tester")
            self.assertEqual(self.kinds(), ["gap"])
            store.reverse_payment(self.pid, self.account()["payments"][0]["id"], "correction", self.later(1), "tester", "Falscher Vertrag")
            self.assertEqual(self.kinds(), ["gap", "reversed"])


class ClaimMoneyTests(ClaimPaymentCase):
    def load(self, *items):
        return store.import_statement(bank_sample.statement(items, clock.today()), "tester")

    def overpaid(self):
        return self.redecide(self.paid())  # 80,50 € gezahlt, danach nur 50 € zugesagt

    def test_repayment_is_booked_by_claim_number(self):
        claim = self.overpaid()
        self.assertEqual(self.load({"amount": "30.50", "purpose": claim["number"], "name": "Ada"})["assigned"], 1)
        self.assertEqual(self.money(store.claim_details(claim["id"])), ("50.00", "0.00", "0.00"))

    def test_too_much_goes_to_a_person(self):
        claim = self.overpaid()
        self.load({"amount": "30.51", "purpose": claim["number"], "name": "Ada"})
        entry = store.bank_overview()["waiting"][0]
        self.assertEqual(entry["reason"], "no_claim")
        with self.assertRaisesRegex(ValueError, "keine Rückforderung"):
            store.assign_entry(entry["id"], claim["number"], "Laut Zahler", "tester")
        self.load({"amount": "5.00", "purpose": "Rückzahlung", "name": "Ada"})
        store.assign_entry(store.bank_overview()["waiting"][1]["id"], claim["number"], "Laut Zahler", "tester")
        self.assertEqual(self.money(store.claim_details(claim["id"]))[2], "25.50")


class TerminationTests(InsurerCase):
    def load(self, offset, *items):
        return store.import_statement(bank_sample.statement(items, self.day(offset)), "tester")

    def test_an_unclear_payment_stops_the_proposal(self):
        self.default()
        with self.on(40):
            self.load(40, {"amount": "3.00", "purpose": "Danke", "name": f"{DEMO_CUSTOMER['first_name']} {DEMO_CUSTOMER['last_name']}"})
            self.assertEqual(self.propose(40), 0)
            store.explain_entry(store.bank_overview()["waiting"][0]["id"], "Gehört niemandem", "tester")
            self.assertEqual(self.propose(40), 1)

    def test_a_timely_payment_in_the_statement_restores_the_contract(self):
        self.default()
        self.propose()
        with self.on(40):
            reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "tester")
            daily.run_deliveries(self.day(40))
        with self.on(50):
            account = store.policy_account(self.pid)
            self.load(50, {"amount": account["cure"]["amount"], "purpose": account["invoices"][0]["number"], "name": "Ada"})
            self.assertEqual(store.policy_account(self.pid)["cure"]["status"], "reinstated")
            self.assertEqual(store.policy_at(self.pid, self.day(200))["status"], "active")


class InterfaceTests(BankCase):
    def send(self, path, body, user=BERND, method=None):
        answer = request("/api/internal/" + path, body, user)
        return answer.status, answer.json()

    def upload(self, content, user=BERND):
        handler = Handler("/api/internal/bank/statements", None, {"Content-Type": "application/octet-stream", "Content-Length": str(len(content)), "X-File-Name": "auszug.xml",
                                                                  "Cookie": f"{routes.COOKIE}=sitzung"})
        handler.rfile = io.BytesIO(content)
        with patch.object(routes, "_user", return_value=user):
            routes.handle_api_post(handler)
        return handler.status, handler.json()

    def test_upload_answers_with_the_result(self):
        content = bank_sample.statement([self.entry(self.premium, self.invoice["number"])], TODAY)
        self.assertEqual(self.upload(content, USERS["customer"])[0], 403)
        for known in (False, True):
            status, answer = self.upload(content)
            self.assertEqual((status, answer["result"]["known_file"], len(answer["recent"])), (200, known, 1))
        status, answer = self.upload(b"kein Auszug")
        self.assertEqual((status, "gültiges XML" in answer["error"]), (400, True))

    def test_only_internal_staff_reaches_the_bank(self):
        for user, expected in ((USERS["customer"], 403), (USERS["technical"], 403), (None, 401)):
            self.assertEqual(request("/api/internal/bank", user=user).status, expected)
        for area in ("public", "customer"):
            self.assertEqual(request(f"/api/{area}/bank", user=USERS["customer"]).status, 404)

    def test_answers_never_contain_a_full_iban(self):
        store.grant_mandate(self.pid, "Ada", IBAN, "tester")
        self.load(self.entry(self.premium, self.invoice["number"]), self.entry("3.00", "Danke", name="Fremd", iban=OTHER_IBAN))
        store.send_back(self.waiting()[0]["id"], "Niemand", "tester")
        text = json.dumps(self.send("bank", None)[1])
        for iban in (IBAN, OTHER_IBAN, statement_file.ACCOUNT):
            self.assertNotIn(iban, text)

    def test_actions_answer_with_the_whole_state(self):
        self.load(self.entry("3.00", "Danke"), self.entry("-1.00", "Entgelt"))
        first, second = (item["id"] for item in self.waiting())
        status, answer = self.send(f"bank/entries/{first}/assignment", {"number": self.pid, "reason": "Laut Zahler"})
        self.assertEqual((status, len(answer["waiting"])), (200, 1))
        self.assertEqual(self.send(f"bank/entries/{second}/explanation", {"reason": "Entgelt"})[0], 200)
        self.assertEqual(self.send("bank/entries/999/explanation", {"reason": "Entgelt"})[0], 404)
        self.assertEqual(self.send("bank/entries/abc/explanation", {"reason": "Entgelt"})[0], 404)
        self.assertEqual(self.send(f"bank/entries/{second}/return", {"reason": "x", "iban": IBAN})[0], 400)


if __name__ == "__main__":
    unittest.main()
