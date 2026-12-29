"""Widerruf ohne Einwirkung von Mitarbeitenden: Eingang, Frist, Folgen und Erstattung."""
import io
import sqlite3
import threading
import unittest
from contextlib import closing, redirect_stdout
from datetime import date, timedelta
from decimal import Decimal as D
from unittest.mock import patch

from api_client import USERS, request
from business_time import today
from demo_customers import DEMO_CUSTOMER
from holder_case import BERTA, RISK, HolderCase
from portal_confirmation import confirm
from test_schadenzahlung import PaymentCase
from test_todesfall import CONTACT, IBAN
from backend.database import applications as store
from backend.database import withdrawal_store
from backend.jobs import daily, erasure
from backend.modules.customers.privacy import inventory
from backend.modules.policies.periods import next_working_day
from backend.modules.products.demo_tariff import DEMO_VERSION, calculate_demo

TERMS = DEMO_VERSION.termination_terms
TODAY = today()


def on(text):
    return date.fromisoformat(text)


class DeadlineTests(unittest.TestCase):
    """Fristregel phv-termination-demo-v3."""
    def deadline(self, concluded, documents=None, instructed=None):
        found = TERMS.withdrawal_deadline(on(concluded), documents and on(documents), instructed and on(instructed))
        return found and str(found)

    def test_period_starts_with_the_last_of_contract_documents_and_instruction(self):
        self.assertEqual(self.deadline("2027-02-01", "2027-02-05", "2027-02-05"), "2027-02-19")
        self.assertEqual(self.deadline("2027-02-10", "2027-02-05", "2027-02-05"), "2027-02-24")
        self.assertEqual(self.deadline("2027-02-01", "2027-02-05", "2027-02-09"), "2027-02-23")

    def test_last_day_moves_to_the_next_working_day(self):
        self.assertEqual(self.deadline("2027-02-01", "2027-02-06", "2027-02-06"), "2027-02-22")

    def test_no_period_without_a_proven_instruction(self):
        self.assertIsNone(self.deadline("2020-01-01"))
        self.assertIsNone(self.deadline("2020-01-01", "2020-01-05"))

    def test_longest_period_applies_only_after_an_instruction(self):
        self.assertEqual(self.deadline("2027-02-01", None, "2027-02-05"), "2028-02-15")
        self.assertEqual(self.deadline("2027-02-01", "2028-02-14", "2027-02-05"), "2028-02-15")
        # Wer erst nach Jahren belehrt wird, hat dennoch 14 Tage.
        self.assertEqual(self.deadline("2027-02-01", "2029-03-01", "2029-03-01"), "2029-03-15")


class WithdrawalCase(HolderCase):
    begins_in = -100
    NAME = {"first_name": "Ada", "last_name": "Beispiel"}

    def setUp(self):
        super().setUp()
        self.assertEqual((DEMO_CUSTOMER["first_name"], DEMO_CUSTOMER["last_name"]), ("Ada", "Beispiel"))

    def deliver(self, offset=0):
        with self.at(self.day(offset)):
            self.assertEqual(daily.run_deliveries(self.day(offset))["failed"], 0)
        return next_working_day(self.start + timedelta(days=offset + 4 + 14))

    def declare(self, offset=None, **changed):
        given = {**self.NAME, "contract_number": self.pid, "email": "ada@example.invalid", **changed}
        if offset is None:
            return store.declare_withdrawal(given)
        with self.at(offset if isinstance(offset, str) else self.day(offset)):
            return store.declare_withdrawal(given)

    def results(self):
        return [(r["outcome"], r["reason"]) for r in self.rows("SELECT * FROM withdrawal_results ORDER BY id")]

    def outcomes(self):
        return [outcome for outcome, _ in self.results()]

    def state(self, day=None):
        return store.policy_at(self.pid, day or str(TODAY))["status"]

    def pay(self, amount=None):
        store.record_payment(self.pid, amount or str(self.premium), str(TODAY), "tester")

    def refund(self):
        return self.account(self.ada)["refund"]

    def letters(self, kind="withdrawal"):
        return [r["content"] for r in self.rows("SELECT * FROM documents WHERE kind = ? ORDER BY rowid", kind)]

    def run_refunds(self):
        result = daily.run_refunds()
        self.assertEqual(result["failed"], 0)
        return result["created"]


class DecisionTests(WithdrawalCase):
    def test_policy_carries_the_instruction(self):
        letter, = self.letters("policy")
        for text in ("Widerrufsbelehrung", "innerhalb von 14 Tagen ohne Begründung", "Vertrag widerrufen", "innerhalb von 30 Tagen"):
            self.assertIn(text, letter)
        self.assertEqual(len(self.rows("SELECT * FROM withdrawal_instructions WHERE policy_id = ?", self.pid)), 1)

    def test_last_day_counts_and_the_next_does_not(self):
        last = self.deliver()
        self.declare(str(last + timedelta(days=1)))
        outcome, reason = self.results()[0]
        self.assertEqual((outcome, self.state()), ("rejected", "active"))
        self.assertIn(str(last), reason)
        letter, = self.letters()
        for text in ("nicht wirksam", str(last), "frühestens zum", "ein Mensch sie prüft"):
            self.assertIn(text, letter)
        self.declare(str(last))
        self.assertEqual((self.outcomes(), self.state()), (["rejected", "accepted"], "revoked"))
        kept, = self.rows("SELECT * FROM withdrawal_decisions WHERE outcome = 'accepted'")
        self.assertEqual((kept["concluded_on"], kept["instructed_on"], kept["deadline"], kept["ruleset"]),
                         (self.day(0), self.day(4), str(last), "phv-termination-demo-v3"))

    def test_without_proven_receipt_there_is_no_deadline(self):
        view = store.policy_withdrawal(self.pid, self.ada)
        self.assertEqual((view["possible"], view["deadline"]), (True, None))
        self.declare()
        self.assertEqual((self.outcomes(), self.state()), (["accepted"], "revoked"))
        self.assertIsNone(self.rows("SELECT deadline FROM change_reviews WHERE change_code = 'application_withdrawal'")[0]["deadline"])

    def test_older_policy_without_instruction_has_no_deadline(self):
        with closing(store.open_store()) as db, db:
            db.execute("DELETE FROM withdrawal_instructions")
        self.deliver()
        self.assertIsNone(store.policy_withdrawal(self.pid)["deadline"])
        self.declare()
        self.assertEqual(self.outcomes(), ["accepted"])

    def test_application_without_contract_ends_at_any_time(self):
        app = store.submit(dict(RISK, postal_code=BERTA["postal_code"]), calculate_demo(RISK), str(TODAY + timedelta(days=60)), customer=BERTA)
        self.declare(str(TODAY + timedelta(days=50)), first_name="Berta", last_name="Muster", contract_number=app["id"])
        self.assertEqual(self.outcomes(), ["accepted"])
        with self.assertRaises(ValueError):
            store.issue(app["id"])
        self.assertEqual((self.letters(), self.rows("SELECT * FROM refund_orders")), ([], []))

    def test_second_declaration_changes_nothing(self):
        self.pay()
        self.declare()
        before = {name: self.rows(f"SELECT * FROM {name}") for name in ("policy_versions", "invoices", "payments", "documents", "refund_orders")}
        self.declare()
        self.assertEqual(self.outcomes(), ["accepted", "repeated"])
        self.assertEqual({name: self.rows(f"SELECT * FROM {name}") for name in before}, before)

    def test_simultaneous_declarations_take_effect_once(self):
        self.pay()
        threads = [threading.Thread(target=self.declare) for _ in range(4)]
        [t.start() for t in threads], [t.join() for t in threads]
        self.assertEqual(sorted(self.outcomes()), ["accepted", "repeated", "repeated", "repeated"])
        self.assertEqual(len(self.rows("SELECT * FROM refund_orders")), 1)

    def test_revoked_contract_cannot_be_changed(self):
        self.declare()
        for action in (lambda: store.change_policy(self.pid, {"children": 1}, str(TODAY), "Geburt"),
                       lambda: store.cancel(self.pid, str(TODAY + timedelta(days=30)), reason="customer_request")):
            with self.assertRaises(ValueError):
                action()
        versions = len(self.rows("SELECT * FROM policy_versions"))
        store.change_customer(self.ada, {"street": "Neuer Weg"}, str(TODAY), "Umzug")
        self.assertEqual((len(self.rows("SELECT * FROM policy_versions")), self.state()), (versions, "revoked"))

    def test_transferred_contract(self):
        berta = self.change(str(TODAY + timedelta(days=5)))
        self.declare()
        self.assertEqual((self.outcomes(), self.state(str(TODAY + timedelta(days=20)))), (["accepted"], "revoked"))
        letters = self.rows("SELECT customer_id, kind FROM documents WHERE customer_id = ? ORDER BY rowid", berta)
        self.assertGreater(len(letters), 1)  # Versicherungsschein und Mitteilung, dass die Übertragung entfällt.

    def test_former_holder_cannot_withdraw(self):
        berta = self.change(str(TODAY))
        self.declare()
        outcome, reason = self.results()[0]
        self.assertEqual((outcome, self.state(), self.holder(str(TODAY))), ("rejected", "active", berta))
        self.assertIn("andere Person", reason)
        self.assertNotIn("Berta", self.letters()[0])
        self.assertFalse(store.policy_withdrawal(self.pid, berta)["possible"])

    def test_staff_uses_the_same_rules(self):
        last = self.deliver()
        with self.at(str(last + timedelta(days=1))):
            self.assertEqual(store.revoke_application(self.app, "customer_request", actor="anna")["outcome"], "rejected")
        with self.at(str(last)):
            self.assertEqual(store.revoke_application(self.app, "customer_request", actor="anna")["outcome"], "accepted")

    def test_records_are_final(self):
        self.declare()
        with closing(store.open_store()) as db:
            for sql in ("UPDATE withdrawal_decisions SET received_at = '2020-01-01'", "UPDATE withdrawal_results SET outcome = 'rejected'",
                        "UPDATE withdrawal_declarations SET recorded_at = '2020-01-01'"):
                with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)

    def test_cancellations_still_need_a_deadline(self):
        store.cancel(self.pid, str(TODAY + timedelta(days=30)), reason="customer_request")
        columns = "request_id, change_code, application_id, policy_id, outcome, decision_reason, ruleset, reason, recorded_at, effective_at"
        with closing(store.open_store()) as db, self.assertRaisesRegex(sqlite3.IntegrityError, "termination"):
            db.execute(f"INSERT INTO change_reviews ({columns}) SELECT 'neu', {columns.split(', ', 1)[1]} FROM change_reviews "
                       "WHERE change_code = 'customer_cancellation'")


class DeclarationTests(WithdrawalCase):
    def test_answer_is_the_same_for_known_and_unknown_data(self):
        known, unknown = self.declare(), self.declare(contract_number="gibt-es-nicht")
        self.assertEqual(self.outcomes(), ["accepted", "unmatched"])
        self.assertEqual((set(known), known["message"]), (set(unknown), unknown["message"]))
        for text in ("Eingang:", "Uhr", known["reference"], "Ada Beispiel", self.pid, "ada@example.invalid", "Hiermit widerrufe ich"):
            self.assertIn(text, known["confirmation"])

    def test_name_and_number_must_belong_together(self):
        for wrong in ({"first_name": "Eva"}, {"last_name": "Fremd"}, {"contract_number": self.pid[:-1]}):
            self.declare(**wrong)
        self.assertEqual((self.outcomes(), self.state()), (["unmatched"] * 3, "active"))
        self.assertEqual(self.letters(), [])
        self.declare(first_name="  aDA ", last_name="BEISPIEL", contract_number=self.app.upper())
        self.assertEqual(self.outcomes()[-1], "accepted")

    def test_former_name_is_enough(self):
        store.change_customer(self.ada, {"last_name": "Neuname"}, str(TODAY), "Heirat")
        self.declare()
        self.assertEqual(self.outcomes(), ["accepted"])

    def test_supplement_keeps_the_first_receipt(self):
        last = self.deliver()
        reference = self.declare(str(last), contract_number="Tippfehler")["reference"]
        late = str(last + timedelta(days=5))
        with self.at(late):
            answer = store.supplement_withdrawal(reference, {**self.NAME, "contract_number": self.pid})
        self.assertEqual(self.outcomes(), ["unmatched", "accepted"])
        self.assertTrue(answer["received_at"] < store.clock.day_start(late))
        kept, = self.rows("SELECT received_at, recorded_at FROM withdrawal_decisions")
        self.assertEqual(kept["received_at"], answer["received_at"])
        self.assertLess(kept["received_at"], kept["recorded_at"])

    def test_supplement_limits(self):
        reference = self.declare(contract_number="Tippfehler")["reference"]
        right = {**self.NAME, "contract_number": self.pid}
        with self.assertRaisesRegex(ValueError, "nur den Namen oder nur die Nummer"):
            store.supplement_withdrawal(reference, dict(right, last_name="Anders"))
        with self.assertRaises(store.UnknownDeclaration):
            store.supplement_withdrawal("unbekannt", right)
        with self.at(str(TODAY + timedelta(days=15))), self.assertRaisesRegex(ValueError, "nicht mehr berichtigen"):
            store.supplement_withdrawal(reference, right)
        with self.at(str(TODAY + timedelta(days=14))):
            store.supplement_withdrawal(reference, right)
        self.assertEqual(self.outcomes(), ["unmatched", "accepted"])

    def test_invalid_input_stores_nothing(self):
        for wrong in ({"email": "keine"}, {"first_name": " "}, {"last_name": 7}, {"contract_number": "x" * 161}, {"extra": "x"}):
            with self.subTest(wrong), self.assertRaises(ValueError):
                self.declare(**wrong)
        self.assertEqual(self.rows("SELECT * FROM withdrawal_declarations"), [])

    def test_failed_check_keeps_the_receipt_and_is_repeated(self):
        last = self.deliver()
        output = io.StringIO()
        with patch.object(withdrawal_store, "_decide", side_effect=RuntimeError("Ada Beispiel")), redirect_stdout(output):
            answer = self.declare(str(last))
        self.assertNotIn("Beispiel", output.getvalue())
        self.assertEqual((self.outcomes(), self.state()), ([], "active"))
        self.assertEqual(store.list_withdrawals()["withdrawals"][0]["outcome"], "pending")
        with self.at(str(last + timedelta(days=3))):
            self.assertEqual(daily.run_refunds()["failed"], 0)
        self.assertEqual((self.outcomes(), self.state()), (["accepted"], "revoked"))
        self.assertEqual(self.rows("SELECT received_at FROM withdrawal_decisions")[0]["received_at"], answer["received_at"])

    def test_repeated_failure_is_reported(self):
        with patch.object(withdrawal_store, "_decide", side_effect=RuntimeError), redirect_stdout(io.StringIO()):
            self.declare()
            self.assertEqual(daily.run_refunds()["failed"], 1)


class RefundTests(WithdrawalCase):
    def test_paid_premium_goes_back_to_the_mandate_account(self):
        store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester")
        self.pay()
        self.declare()
        refund = self.refund()
        self.assertEqual((refund["amount"], refund["state"], refund["due_date"], refund["account"]["source"]),
                         (str(self.premium), "ordered", str(TODAY + timedelta(days=30)), "mandate"))
        self.assertNotIn(IBAN, str(refund) + self.letters()[0])
        self.assertEqual((self.run_refunds(), self.run_refunds()), (1, 0))
        account = self.account(self.ada)
        self.assertEqual((account["refund"]["state"], D(account["balance"]), D(account["credit"])), ("paid", 0, 0))
        payout, = self.rows("SELECT * FROM payments WHERE kind = 'payout'")
        self.assertEqual((D(payout["amount"]), payout["recorded_by"]), (-self.premium, "Tageslauf"))
        self.assertIn("simuliert", self.letters("refund")[0])

    def test_nothing_paid_means_nothing_to_refund(self):
        self.declare()
        self.assertIsNone(self.refund())
        self.assertEqual((D(self.account(self.ada)["balance"]), self.run_refunds()), (0, 0))
        self.assertIn("nichts", self.letters()[0])

    def test_customer_names_the_account_after_signing_in(self):
        self.pay()
        self.declare()
        self.assertEqual((self.refund()["state"], self.run_refunds()), ("account_missing", 0))
        self.assertIn("nennen Sie uns", self.letters()[0])
        berta = store.submit(dict(RISK, postal_code=BERTA["postal_code"]), calculate_demo(RISK), str(TODAY), customer=BERTA)["customer_id"]
        for customer, iban in ((berta, IBAN), (self.ada, IBAN[:-1] + "1")):
            with self.assertRaises(ValueError):
                store.name_refund_account(self.pid, customer, "Ada Beispiel", iban, "x")
        refund = store.name_refund_account(self.pid, self.ada, "Ada Beispiel", IBAN, "ada")
        self.assertEqual((refund["state"], refund["account"]["source"]), ("ordered", "portal"))
        self.assertNotIn(IBAN, str(refund))
        self.assertEqual(self.run_refunds(), 1)
        with self.assertRaisesRegex(ValueError, "keine Erstattung offen"):
            store.name_refund_account(self.pid, self.ada, "Ada Beispiel", IBAN, "ada")

    def test_later_payment_is_refunded_too(self):
        store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester")
        self.declare()
        self.pay("12.00")
        self.assertEqual((self.refund()["amount"], self.refund()["state"]), ("12.00", "ordered"))
        self.assertEqual(self.run_refunds(), 1)
        self.pay("3.00")
        self.assertEqual(self.run_refunds(), 1)
        self.assertEqual([r["amount"] for r in self.rows("SELECT amount FROM refund_orders ORDER BY id")], ["12.00", "3.00"])

    def test_payout_by_staff_leaves_nothing_to_pay_twice(self):
        store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester")
        self.pay()
        self.declare()
        store.record_payout(self.pid, str(self.premium), str(TODAY), "tester", "Bar", customer_id=self.ada)
        self.run_refunds()
        self.assertEqual(self.refund()["state"], "settled")
        self.assertEqual(len(self.rows("SELECT * FROM payments WHERE kind = 'payout'")), 1)

    def test_no_payout_after_a_death_report(self):
        store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester")
        self.pay()
        self.declare()
        store.report_death(self.ada, str(TODAY), "Anruf", CONTACT, "tester")
        self.assertEqual((self.run_refunds(), self.refund()["state"]), (0, "account_missing"))


class ClaimTests(PaymentCase):
    """Vertrag seit 200 Tagen, Schaden an Tag 100, Beitrag bezahlt."""
    def setUp(self):
        super().setUp()
        store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester")
        store.record_payment(self.pid, str(self.premium), str(TODAY), "tester")

    def withdraw(self):
        self.assertEqual(store.revoke_application(self.app, "customer_request")["outcome"], "accepted")

    def owed(self):
        return sum(D(r["amount"]) for r in self.rows("SELECT amount FROM invoices"))

    def test_cover_lasts_until_the_day_of_receipt(self):
        self.decided("5000")
        store.change_policy(self.pid, {"children": 1}, self.day(50), "Geburt")
        self.withdraw()
        tomorrow = str(TODAY + timedelta(days=1))
        self.assertEqual([store.policy_at(self.pid, day)["status"] for day in (self.day(0), self.day(100), str(TODAY), tomorrow)],
                         ["active", "active", "active", "revoked"])
        self.assertEqual(store.policy_at(self.pid, self.day(100))["inputs"]["children"], 1)
        self.assertGreater(self.owed(), 0)
        self.assertLess(self.owed(), self.premium)
        letter = self.rows("SELECT content FROM documents WHERE kind = 'withdrawal'")[0]["content"]
        self.assertIn(tomorrow, letter)

    def test_premium_is_limited_to_the_benefits(self):
        self.decided("5.00")
        self.withdraw()
        self.assertEqual(self.owed(), D("5.00"))
        self.assertEqual(D(self.account(self.ada)["refund"]["amount"]), self.premium - 5)

    def test_open_claim_is_decided_later_and_settled_by_the_daily_run(self):
        claim = self.reviewed()
        self.withdraw()
        kept = self.owed()
        self.assertGreater(kept, D("5.00"))
        self.assertEqual(daily.run_refunds()["created"], 1)
        self.decide(claim, self.entry(claim, amount="5.00"))
        self.assertEqual(daily.run_refunds()["failed"], 0)
        self.assertEqual(self.owed(), D("5.00"))
        paid = -sum(D(r["amount"]) for r in self.rows("SELECT amount FROM payments WHERE kind = 'payout'"))
        self.assertEqual(paid, self.premium - 5)

    def test_rejected_claim_leaves_no_premium(self):
        claim = self.reviewed()
        self.withdraw()
        self.decide(claim, self.entry(claim, outcome="rejected"))
        daily.run_refunds()
        self.assertEqual(self.owed(), 0)


class ChannelTests(WithdrawalCase):
    PUBLIC = "/api/public/withdrawals"

    def customer(self, customer_id=None):
        return dict(USERS["customer"], username="ada", customer_id=customer_id or self.ada)

    def test_public_route_needs_no_account(self):
        body = {**self.NAME, "contract_number": "Tippfehler", "email": "ada@example.invalid"}
        answer = request(self.PUBLIC, body)
        self.assertEqual(answer.status, 200)
        self.assertEqual(set(answer.json()), {"reference", "received_at", "confirmation", "message"})
        reference = answer.json()["reference"]
        right = {**self.NAME, "contract_number": self.pid}
        self.assertEqual(request(f"{self.PUBLIC}/{reference}/supplement", right).status, 200)
        self.assertEqual(request(f"{self.PUBLIC}/fehlt/supplement", right).status, 404)
        self.assertEqual(self.outcomes(), ["unmatched", "accepted"])

    def test_portal_shows_the_result_and_takes_the_account(self):
        self.pay()
        base = f"/api/customer/policies/{self.pid}/"
        view = request(base + "withdrawal", user=self.customer()).json()["withdrawal"]
        self.assertTrue(view["possible"])
        answer = request(base + "withdrawal", {}, user=self.customer()).json()["withdrawal"]
        self.assertEqual((answer["outcome"], answer["refund"]["state"]), ("accepted", "account_missing"))
        confirm(user=self.customer())
        named = request(base + "refund-account", {"account_holder": "Ada Beispiel", "iban": IBAN}, user=self.customer())
        self.assertEqual((named.status, named.json()["refund"]["state"]), (200, "ordered"))
        account = request(base + "account", user=self.customer()).json()["account"]
        self.assertEqual(account["refund"]["state"], "ordered")
        self.assertNotIn(IBAN, str(account))

    def test_foreign_contracts_and_areas_stay_closed(self):
        berta = store.submit(dict(RISK, postal_code=BERTA["postal_code"]), calculate_demo(RISK), str(TODAY), customer=BERTA)["customer_id"]
        base = f"/api/customer/policies/{self.pid}/"
        confirm(user=self.customer(berta))
        for path, body in (("withdrawal", None), ("withdrawal", {}), ("refund-account", {"account_holder": "B", "iban": IBAN})):
            self.assertEqual(request(base + path, body, user=self.customer(berta)).status, 404)
        self.assertEqual(request(self.PUBLIC.replace("public", "internal"), user=self.customer()).status, 403)
        self.assertEqual(request(f"/api/public/policies/{self.pid}/refund-account", {}).status, 404)
        self.assertEqual(self.state(), "active")

    def test_staff_sees_all_declarations(self):
        self.declare(contract_number="falsch")
        listed = request("/api/internal/withdrawals", user=USERS["internal"]).json()
        self.assertEqual((listed["total"], listed["withdrawals"][0]["outcome_label"]), (1, "Keinem Vertrag zugeordnet"))


class PrivacyTests(WithdrawalCase):
    def test_disclosure_hides_the_address_of_the_declaring_person(self):
        self.pay()
        self.declare(email="fremd@example.invalid")
        store.name_refund_account(self.pid, self.ada, "Ada Beispiel", IBAN, "ada")
        text = str(store.disclose(self.ada, "Brief", "tester", ()))
        self.assertNotIn("fremd@example.invalid", text)
        self.assertNotIn(IBAN, text)
        for table in ("withdrawal_declarations", "withdrawal_decisions", "refund_orders", "refund_accounts"):
            self.assertIn(table, text)

    def test_erasure_covers_declarations_and_accounts(self):
        self.pay()
        reference = self.declare(contract_number="falsch")["reference"]
        store.supplement_withdrawal(reference, {**self.NAME, "contract_number": self.pid})
        store.name_refund_account(self.pid, self.ada, "Ada Beispiel", IBAN, "ada")
        with closing(store.open_store()) as db, db:
            inventory.erase(db, inventory.subject(db, [self.ada], self.pid), ("contract", "application"))
        rows = str([self.rows(f"SELECT * FROM {t}") for t in ("withdrawal_declarations", "withdrawal_supplements", "refund_accounts")])
        for word in ("Ada", "Beispiel", "example.invalid", self.pid, IBAN):
            self.assertNotIn(word, rows)

    def test_unmatched_declarations_are_erased_after_three_years(self):
        early, late = str(TODAY.replace(month=1, day=2, year=TODAY.year - 5)), str(TODAY.replace(month=1, day=2, year=TODAY.year - 1))
        for day in (early, late):
            self.declare(day, contract_number="falsch")
        run = erasure.preview("chefin")["run_id"]
        erasure.approve(run, "chefin")
        self.assertEqual([r["last_name"] for r in self.rows("SELECT last_name FROM withdrawal_declarations ORDER BY recorded_at")],
                         ["gelöscht", "Beispiel"])


if __name__ == "__main__":
    unittest.main()
