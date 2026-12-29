"""Einsprüche bewerten und entscheiden: Voraussetzungen, Abhilfen, Schreiben und Datenschutz."""
import sqlite3
import unittest
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch

from api_client import USERS, request
from business_time import today
from demo_customers import DEMO_CUSTOMER
from dunning_case import dun
from holder_case import HolderCase
from test_beitragsanpassung import AdjustmentCase
from test_einspruch import Disputes
from test_schadenentscheidung import DecisionCase
from test_versichererkuendigung import InsurerCase
import reasons
from backend.database import applications as store
from backend.database import dispute_review
from backend.jobs import daily, erasure
from backend.modules.customers.privacy import inventory, retention
from backend.modules.disputes import checkpoints, journal
from backend.modules.documents import remedies
from backend.modules.products.demo_tariff import calculate_demo

SECRET = "Interne Einschätzung"


class Reviews(Disputes):
    """Bewertung und Entscheidung mit kurzen Aufrufen. Zuständig ist, wen die Regel bestimmt hat."""
    def points(self, item, **results):
        return {point["code"]: {"result": results.get(point["code"], "met"), "evidence": "Geprüft"} for point in self.staff(item)["checklist"]}

    def assess(self, item, actor=None, points=None, **results):
        values = {"points": points or self.points(item, **results), "summary": SECRET, "prospects": "open", "amount": "120.00", "recommendation": "rejected"}
        return store.assess_dispute(item["id"], values, actor or self.staff(item)["assignee"])

    def decide(self, item, outcome="granted", kind=None, actor=None, content="Wir haben alles geprüft", **remedy):
        options = {key: remedy.pop(key) for key in ("agreed_on", "agreed_channel") if key in remedy}
        return store.decide_dispute(item["id"], outcome, content, actor or self.staff(item)["assignee"],
                                    remedy=kind if isinstance(kind, dict) else {"kind": kind, **remedy} if kind else None, **options)

    def settle(self, item, outcome="granted", kind=None, **options):
        self.assess(item)
        return self.decide(item, outcome, kind, **options)

    def kinds(self, item):
        return [option["kind"] for option in self.staff(item)["remedies"]]

    def answer(self):
        return self.dispute_letters()[-1]


class RuleTests(unittest.TestCase):
    def test_new_date_of_an_interim_notice(self):
        rules = journal.RULES
        self.assertEqual(rules.extended_to("2026-02-01", "2026-01-15", "2026-01-10"), "2026-02-01")
        for day in ("2026-01-15", "2026-01-10", "2026-03-12"):
            with self.subTest(day), self.assertRaises(ValueError):
                rules.extended_to(day, "2026-01-15", "2026-01-10")

    def test_every_kind_has_points_and_payment_default_the_statutory_month(self):
        for kind in journal.KINDS:
            for code in ("payment_default", "insurer_ordinary", "insurer_after_claim") if kind == "insurer_cancellation" else (None,):
                with self.subTest(kind=kind, code=code):
                    codes = [point.code for point in checkpoints.required(kind, code)]
                    self.assertEqual(len(codes), len(set(codes)))
                    self.assertTrue(codes)
                    self.assertEqual("no_late_payment" in codes, code == "payment_default")


class DecisionTests(Reviews, HolderCase):
    begins_in = -200

    def setUp(self):
        super().setUp()
        self.accounts()

    def test_only_the_responsible_person_with_an_own_complete_assessment(self):
        item = self.object()
        with self.assertRaisesRegex(ValueError, "zuerst selbst"):
            self.decide(item, "rejected")
        for call in (lambda: self.assess(item, "carla"), lambda: self.decide(item, "rejected", actor="carla"),
                     lambda: store.question_dispute(item["id"], "Was?", "carla"), lambda: store.extend_dispute(item["id"], str(today() + timedelta(days=30)), "x", "carla")):
            with self.assertRaisesRegex(ValueError, "nur die zuständige"):
                call()
        self.assess(item)
        store.assign_dispute(item["id"], "carla", "anna")
        with self.assertRaisesRegex(ValueError, "zuerst selbst"):
            self.decide(item, "rejected")
        self.assess(item, facts="open")
        with self.assertRaisesRegex(ValueError, "geklärt"):
            self.decide(item, "granted")
        self.assess(item, conduct="not_met")
        with self.assertRaisesRegex(ValueError, "nicht zurückweisen"):
            self.decide(item, "rejected")
        self.assertEqual(self.decide(item, "partly_granted")["state"], "partly_granted")

    def test_points_must_match_the_checklist(self):
        item = self.object()
        points = self.points(item)
        for change in ({"facts": None}, {"mehr": {"result": "met", "evidence": "x"}}, {"facts": {"result": "ja", "evidence": "x"}},
                       {"facts": {"result": "met", "evidence": " "}}, {"facts": {"result": "met"}}):
            with self.subTest(change), self.assertRaises(ValueError):
                self.assess(item, points={**points, **change})
        with self.assertRaises(ValueError):
            store.assess_dispute(item["id"], {"points": points}, "anna")
        self.assertEqual(self.rows("SELECT * FROM dispute_assessments"), [])

    def test_new_statements_require_a_new_assessment_and_all_versions_stay(self):
        item = self.object()
        self.assess(item)
        store.supplement_dispute(item["id"], "Neuer Beleg", "kunde", customer_id=self.ada)
        with self.assertRaisesRegex(ValueError, "neue Angaben"):
            self.decide(item, "rejected")
        self.assertEqual(len(self.assess(item)["assessments"]), 2)
        done = self.decide(item, "rejected")
        self.assertEqual((done["state"], done["due_on"], len(done["assessments"]), done["decision_taken"]["remedy"]), ("rejected", None, 2, None))
        for call in (lambda: self.assess(item, "anna", {"facts": {}}), lambda: self.decide(item, "granted", actor="anna"), lambda: self.withdraw(item)):
            with self.assertRaisesRegex(ValueError, "bereits beendet"):
                call()

    def test_answer_names_result_reason_and_ways_but_no_internals(self):
        for outcome, words, further in (("rejected", "bleiben dabei", True), ("partly_granted", "teilweise ab", True), ("granted", "Sie haben recht", False)):
            with self.subTest(outcome):
                item = self.object(text=outcome)
                self.settle(item, outcome, content="Der Grund")
                letter = self.answer()
                self.assertIn(words, letter)
                self.assertIn("Begründung:\nDer Grund", letter)
                self.assertEqual(remedies.FURTHER in letter, further)
                own = store.dispute_details(item["id"], customer_id=self.ada)
                self.assertEqual((own["state"], own["entries"][-1]["content"]), (outcome, "Der Grund"))
                self.assertTrue({"assessments", "checklist", "remedies", "staff", "decision_taken"}.isdisjoint(own))
                for text in (SECRET, "anna", "bernd", "carla", "Aussicht"):
                    self.assertNotIn(text, letter + str(own))
        disclosed = str(store.disclose(self.ada, "Anfrage", "tester"))
        self.assertIn("Der Grund", disclosed)
        for text in (SECRET, "Geprüft'", "dispute_assessment"):
            self.assertNotIn(text, disclosed)

    def test_another_person_decides_about_the_next_objection(self):
        first = self.object()
        self.settle(first, "rejected")
        second = self.object(text="Neue Tatsachen")
        self.assertEqual((self.staff(second)["assignee"], "anna" in self.staff(second)["staff"]), ("bernd", False))
        self.settle(second, "rejected")
        self.assertEqual(self.staff(self.object(text="Noch einmal"))["staff"], ["carla", "dora"])

    def test_settlement_needs_the_consent_of_the_customer(self):
        item = self.object()
        self.assess(item)
        for values in ({}, {"agreed_on": str(today())}, {"agreed_on": str(today() + timedelta(days=1)), "agreed_channel": "phone"},
                       {"agreed_on": str(today() - timedelta(days=1)), "agreed_channel": "phone"}):
            with self.subTest(values), self.assertRaises(ValueError):
                self.decide(item, "settled", **values)
        with self.assertRaisesRegex(ValueError, "nur zu einem Vergleich"):
            self.decide(item, "granted", agreed_on=str(today()), agreed_channel="phone")
        self.assertEqual(self.decide(item, "settled", agreed_on=str(today()), agreed_channel="phone")["state"], "settled")
        self.assertIn(f"am {today()} zugestimmt", self.answer())

    def test_question_and_interim_notice(self):
        item = self.object()
        store.question_dispute(item["id"], "Wann war das?", "anna")
        own = store.dispute_details(item["id"], customer_id=self.ada)
        self.assertEqual((own["state"], own["due_on"], own["entries"][-1]["kind"]), ("waiting", item["due_on"], "question"))
        self.assertIn("Wann war das?", self.answer())
        self.assertEqual(self.keys("complaint"), [])
        self.assertEqual(store.supplement_dispute(item["id"], "Gestern", "kunde", customer_id=self.ada)["state"], "open")
        later = str(today() + timedelta(days=30))
        self.assertEqual(store.extend_dispute(item["id"], later, "Gutachten fehlt", "anna")["due_on"], later)
        self.assertIn(f"bis zum {later}", self.answer())
        with self.assertRaisesRegex(ValueError, "neue Termin"):
            store.extend_dispute(item["id"], later, "Noch einmal", "anna")
        after = str(today() + timedelta(days=20))
        with self.at(after):
            self.assertEqual(daily.run_disputes(after)["created"], 0)
        overdue = str(today() + timedelta(days=31))
        with self.at(overdue):
            self.assertEqual([daily.run_disputes(overdue)["created"] for _ in range(2)], [1, 0])

    def test_failure_leaves_no_trace(self):
        item = self.object()
        self.assess(item)
        before = self.rows("SELECT * FROM documents")
        with patch.object(dispute_review, "letter", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.decide(item, "rejected")
        self.assertEqual((self.rows("SELECT * FROM dispute_decisions"), self.rows("SELECT * FROM documents"), self.staff(item)["state"]), ([], before, "open"))

    def test_database_protects_the_decision(self):
        item = self.object()
        self.assess(item, "anna", conduct="not_met")
        insert = ("INSERT INTO dispute_decisions (dispute_id, assessment_id, outcome, ruleset, recorded_by, recorded_at, effective_at) "
                  "SELECT dispute_id, id, ?, 'x', ?, recorded_at, effective_at FROM dispute_assessments")
        for outcome, actor, text in (("rejected", "anna", "contradicts"), ("granted", "carla", "missing or incomplete")):
            with self.subTest(outcome), self.assertRaisesRegex(sqlite3.DatabaseError, text):
                self.execute(insert, outcome, actor)
        with self.assertRaisesRegex(sqlite3.DatabaseError, "without a decision"), closing(store.open_store()) as db, db:
            journal.add(db, item["id"], "decision", "insurer", "anna", store.clock.utc_now(), content="x")
        self.decide(item, "partly_granted")
        for table in ("dispute_assessments", "dispute_assessment_points", "dispute_decisions"):
            for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET recorded_by = 'x'"):
                with self.subTest(sql), self.assertRaises(sqlite3.DatabaseError):
                    self.execute(sql)
        self.assertEqual(self.rows("PRAGMA foreign_key_check"), [])

    def test_customers_wish_is_agreed_later(self):
        wanted = str(today() - timedelta(days=150))
        with self.assertRaisesRegex(ValueError, "Rückdatierungsfrist"):
            store.cancel(self.pid, wanted, reason="customer_request")
        item = self.object(self.keys("request_refusal")[0])
        self.assertIn("Gewünscht zum " + wanted, str(self.staff(item)["checklist"]))
        self.assess(item)
        with self.assertRaisesRegex(ValueError, "nicht vor dem gewünschten"):
            self.decide(item, "granted", "end_contract", effective_at=str(today() - timedelta(days=151)))
        self.decide(item, "granted", "end_contract", effective_at=wanted)
        end = store.policy_at(self.pid, str(today()))
        self.assertEqual((end["status"], end["cancelled_by"], end["effective_at"]), ("cancelled", "customer", wanted))
        self.assertIn(f"endet zum {wanted}", self.answer())

    def test_refused_withdrawal_counts_from_its_true_day(self):
        late, true = str(today() - timedelta(days=100)), self.day(5)
        with self.at(self.day(0)):
            self.assertEqual(daily.run_deliveries(self.day(0))["failed"], 0)
        with self.at(late):
            self.assertEqual(store.withdraw_own_contract(self.pid, self.ada, "kunde")["outcome"], "rejected")
        item = self.object(self.keys("request_refusal")[0])
        self.assertEqual(self.kinds(item)[:2], ["end_contract", "accept_withdrawal"])
        self.assess(item)
        for day, text in ((str(today()), "nicht nach dem Tag"), (late, "nicht wirksam")):
            with self.subTest(day), self.assertRaisesRegex(ValueError, text):
                self.decide(item, "granted", "accept_withdrawal", received_on=day)
        self.decide(item, "granted", "accept_withdrawal", received_on=true)
        self.assertIn(f"am {true} eingegangen und wirksam", self.answer())
        self.assertEqual([row["outcome"] for row in self.rows("SELECT outcome FROM withdrawal_decisions ORDER BY recorded_at")][-1], "accepted")

    def test_remedy_is_needed_and_must_fit(self):
        [key] = self.keys("invoice")
        item = self.object(key)
        self.assess(item)
        for kind, values, text in ((None, {}, "wie dem Einspruch"), ("waiver", {}, "unvollständig"), ("withdraw_cancellation", {}, "nicht möglich"),
                                   ("unbekannt", {}, "unvollständig"), ("waiver", {"invoice_id": "fremd", "amount": "1"}, "bestrittene Rechnung"),
                                   ("waiver", {"invoice_id": key.split(":")[1], "amount": "99999"}, "höchstens")):
            with self.subTest(kind=kind, values=values), self.assertRaisesRegex(ValueError, text):
                self.decide(item, "granted", kind, **values)
        with self.assertRaisesRegex(ValueError, "keine Abhilfe"):
            self.decide(item, "rejected", "waiver", invoice_id="x", amount="1")
        self.assertEqual(self.staff(item)["state"], "open")

    def test_waived_premium_is_not_charged_again(self):
        invoice = self.keys("invoice")[0]
        before = float(self.account()["balance"])
        item = self.object(invoice)
        self.settle(item, "partly_granted", "waiver", invoice_id=invoice.split(":")[1], amount="20")
        self.assertAlmostEqual(float(self.account()["balance"]), before - 20)
        self.assertIn("Wir verzichten auf 20.00 EUR", self.answer())
        store.change_policy(self.pid, {"children": 1}, str(today()), "Geburt")
        with closing(store.open_store()) as db:
            sums = db.execute("SELECT SUM(CAST(amount AS REAL)), SUM(CASE WHEN kind = 'goodwill' THEN CAST(amount AS REAL) END), "
                              "SUM(CAST(tax_amount AS REAL)) FROM invoices").fetchone()
            segments = db.execute("SELECT SUM(CAST(amount AS REAL)) FROM invoice_segments WHERE invoice_id = (SELECT id FROM invoices ORDER BY recorded_at DESC, rowid DESC LIMIT 1)").fetchone()
        self.assertAlmostEqual(sums[1], -20)
        self.assertAlmostEqual(sums[0], segments[0] - 20, 2)
        self.assertLess(sums[2], sums[0])

    def test_performed_correction_must_be_real(self):
        invoice = self.keys("invoice")[0]
        item = self.object(invoice)
        self.assertNotIn("performed", self.kinds(item))
        store.record_payment(self.pid, "10.00", str(today()), "tester")
        self.assess(item)
        with self.assertRaisesRegex(ValueError, "nicht ausgeführt"):
            self.decide(item, "granted", "performed", correction="payment:999")
        [done] = next(option for option in self.staff(item)["remedies"] if option["kind"] == "performed")["values"]["corrections"]
        self.decide(item, "granted", "performed", correction=done["id"])
        self.assertIn("Zahlung über 10.00 EUR gebucht", self.answer())

    def test_everything_is_erased_with_the_contract(self):
        item = self.object(text="Vertraulich")
        self.settle(item, "partly_granted")
        store.cancel(self.pid, self.day(365), reason="customer_request")
        with patch.object(retention, "_account", lambda *_: (0, 0)), self.at(f"{today().year + 12}-02-01"):
            self.assertEqual(erasure.approve(erasure.preview("admin")["run_id"], "admin")["failed"], 0)
        for table, column in (("dispute_assessments", "summary"), ("dispute_assessment_points", "evidence")):
            self.assertEqual({row[column] for row in self.rows(f"SELECT {column} FROM {table}")}, {inventory.ERASED})


class ClaimTests(Reviews, DecisionCase):
    def setUp(self):
        super().setUp()
        self.accounts()

    def refused(self, outcome="rejected", amount=None):
        claim = self.reviewed()
        DecisionCase.decide(self, claim, self.entry(claim, 1, outcome, amount, "Kein Nachweis"))
        return claim, self.object(self.keys("claim_decision")[0])

    def test_better_decision_replaces_the_contested_one_but_payment_needs_a_second_person(self):
        claim, item = self.refused("partial", "10")
        self.assess(item)
        for outcome, values, text in (("granted", ("partial", "50"), "nur teilweise"), ("granted", ("full", "10"), "höhere Leistung"),
                                      ("partly_granted", ("rejected", ""), "höhere Leistung")):
            with self.subTest(values), self.assertRaisesRegex(ValueError, text):
                self.decide(item, outcome, {"kind": "claim_decision", "outcome": values[0], "amount": values[1]})

    def test_new_decision_and_payment(self):
        claim, item = self.refused("partial", "10")
        self.assess(item)
        store.decide_dispute(item["id"], "granted", "Beleg anerkannt", "bernd", remedy={"kind": "claim_decision", "outcome": "full", "amount": "80.50"})
        full = store.claim_details(claim["id"])
        self.assertEqual((full["items"][0]["decision"]["amount"], full["reviewer"], full["items"][0]["paid"]), ("80.50", "bernd", "0.00"))
        self.assertEqual(len(full["decisions"]), 2)
        self.assertIn("jetzt 80.50 EUR", self.answer())
        self.assertIn("zweite Person", self.answer())

    def test_outdated_decision_cannot_be_replaced_but_a_later_correction_counts(self):
        claim, item = self.refused()
        DecisionCase.decide(self, claim, self.entry(claim, 1, "full", "60", "Doch belegt"))
        self.assertEqual(self.kinds(item), ["performed"])
        [done] = self.staff(item)["remedies"][0]["values"]["corrections"]
        self.settle(item, "granted", "performed", correction=done["id"])
        self.assertIn("60.00 EUR", self.answer())

    def test_missing_cover_is_corrected_with_the_true_day(self):
        claim = self.report(100, "personal_injury")
        store.assign_claim(claim["id"], self.pid, str(self.start - timedelta(days=5)), "Tippfehler", "anna")
        item = self.object(self.keys("claim_cover")[0])
        self.assertEqual(self.staff(item)["assignee"], "bernd")
        self.assertEqual(self.kinds(item), ["claim_reassignment"])
        self.assess(item)
        with self.assertRaisesRegex(ValueError, "Auch mit diesen Angaben"):
            self.decide(item, "granted", "claim_reassignment", policy_id=self.pid, occurred_on=str(self.start - timedelta(days=3)), damage_kind="personal_injury")
        self.assertEqual(len(store.claim_details(claim["id"])["assignments"]), 2)
        self.decide(item, "granted", "claim_reassignment", policy_id=self.pid, occurred_on=self.day(100), damage_kind="personal_injury")
        self.assertEqual(store.claim_details(claim["id"])["outcome"], "insured")


class CancellationTests(Reviews, InsurerCase):
    def setUp(self):
        super().setUp()
        self.accounts()

    def cancelled(self, by="anna"):
        self.default()
        with self.on(40):
            reasons.insurer_cancel(self.pid, "payment_default", self.day(44), by)
            return self.object(self.keys("insurer_cancellation")[0])

    def test_withdrawal_closes_the_gap_and_checks_claims_in_between(self):
        item = self.cancelled()
        with self.on(50):
            claim = store.report_claim(self.pid, {"occurred_on": self.day(47), "description": "Sturz", "location": None, "items": [
                {"damage_kind": "personal_injury", "description": "Sturz"}]}, "kunde", customer_id=self.customer)
            self.assertEqual(claim["outcome"], "not_insured")
            texts = str(self.staff(item)["checklist"])
            for text in ("zugestellt am", "Gemahnt: Rechnung", "Letzter Tag für die Zahlung"):
                self.assertIn(text, texts)
            self.assess(item, receipt="not_met")
            with self.assertRaisesRegex(ValueError, "nicht zurückweisen"):
                self.decide(item, "rejected")
            self.decide(item, "granted", "withdraw_cancellation")
            self.assertEqual(store.policy_at(self.pid, self.day(47))["status"], "active")
            self.assertEqual(store.claim_details(claim["id"])["outcome"], "insured")
            self.assertIn("ohne Unterbrechung", self.answer())
            self.assertIn(claim["number"], self.answer())

    def test_own_cancellation_is_restored(self):
        end = self.day(365)
        with self.on(5):
            store.cancel(self.pid, end, reason="customer_request")
        item = self.cancelled()
        with self.on(41):
            self.settle(item, "granted", "withdraw_cancellation")
            stand = store.policy_at(self.pid, end)
            self.assertEqual((stand["status"], stand["cancelled_by"], stand["effective_at"]), ("cancelled", "customer", end))
            self.assertIn(f"Ihre eigene Kündigung zum {end} gilt weiter", self.answer())

    def test_waiver_ends_the_reminder_and_the_holds(self):
        dun(self.day(1))
        with self.on(5):
            item = self.object(self.keys("dunning_notice")[0])
            values = self.staff(item)["remedies"][0]["values"]["invoices"][0]
            self.settle(item, "granted", "waiver", invoice_id=values["id"], amount=values["amount"])
            self.assertEqual(float(store.policy_account(self.pid)["balance"]), 0)
        self.assertEqual(store.policy_account(self.pid, self.day(6))["dunning"]["cases"][0]["status"], "ended")

    def test_pause_until_a_day_and_rejection_restart_the_reminders(self):
        dun(self.day(1))
        with self.on(5):
            item = self.object(self.keys("dunning_notice")[0])
            self.settle(item, "partly_granted", "dunning_hold", last_day=self.day(30))
        self.assertEqual(dun(self.day(20), self.day(31)), [0, 1])

    def test_rejection_lifts_the_protection(self):
        with self.on(0):
            item = self.object(self.keys("invoice")[0])
        self.assertEqual(dun(self.day(1)), [0])
        with self.on(2):
            self.settle(item, "rejected")
            self.assertIn("Schutz vor Mahnungen endet", self.answer())
        self.assertEqual(dun(self.day(3)), [1])


class AdjustmentTests(Reviews, AdjustmentCase):
    def test_reversal_restores_the_premium_for_later_changes_and_invoices(self):
        self.accounts()
        before = self.premium_at(self.near(10))
        self.approved()
        self.run_at(self.near(-40))
        self.assertGreater(self.premium_at(self.near(10)), before)
        with self.at(self.near(-20)):
            daily.run(self.near(-20))
            store.change_policy(self.pid, {"children": 1}, self.near(30), "Geburt")
            item = self.object(self.keys("premium_adjustment")[0])
            self.assertEqual(self.staff(item)["staff"], ["dora"])  # Bernd und Carla haben die Anpassung beschlossen
            self.assess(item)
            for approver in ("bernd", "carla"):
                with self.subTest(approver), self.assertRaisesRegex(sqlite3.DatabaseError, "involved person"):
                    self.execute("INSERT INTO dispute_decisions (dispute_id, assessment_id, outcome, ruleset, recorded_by, recorded_at, effective_at) "
                                 "SELECT dispute_id, id, 'rejected', 'x', ?, recorded_at, effective_at FROM dispute_assessments", approver)
            self.assertIn("5.00 %, Jahresbeitrag von", str(self.staff(item)["checklist"]))
            self.settle(item, "granted", "reverse_adjustment")
            self.assertIn("Wir nehmen die Anpassung um 5", self.answer())
            self.assertEqual(self.keys("premium_adjustment"), [])
        self.assertEqual(self.premium_at(self.near(10)), before)
        for day in (10, 40):
            self.assertNotIn("adjustment_factor", self.stand(self.near(day))["quote"])
        billed = self.rows("SELECT SUM(CAST(amount AS REAL)) AS n FROM invoices WHERE period_from = ?", self.year)[0]["n"]
        yearly = self.premium_at(self.near(40))
        self.assertTrue(float(before) <= billed <= float(yearly), (before, billed, yearly))
        self.assertEqual(self.run_at(self.near(-10))["created"], 0)


class ApplicationReviewTests(Reviews, HolderCase):
    begins_in = 40

    def test_application_is_checked_again_by_a_person_with_the_same_rules(self):
        self.accounts()
        second = store.submit(self.risk, calculate_demo(self.risk), str(self.start), customer=DEMO_CUSTOMER)["id"]
        with self.assertRaises(ValueError):
            store.issue(second)
        item = self.object(self.keys("application_refusal")[0])
        self.assertIn("Alter: 35", str(self.staff(item)["checklist"]))
        self.assess(item)
        with self.assertRaisesRegex(ValueError, "nach den Regeln nicht annehmen"):
            self.decide(item, "granted", "reassess_application")
        store.revoke_application(self.app, "customer_request")
        self.decide(item, "granted", "reassess_application")
        self.assertEqual(store.application_status(second)["status"], "start_confirmation")  # Der Antrag enthält noch keine Zustimmung zum Beginn.
        letter = self.rows("SELECT content FROM application_letters WHERE application_id = ? AND kind = 'dispute' ORDER BY rowid", second)[-1]
        self.assertIn("Wir nehmen Ihren Antrag an. Bitte bestätigen Sie noch den Beginn", letter["content"])


class RouteTests(Reviews, HolderCase):
    begins_in = -200

    def test_only_staff_can_review(self):
        self.accounts()
        item = self.object()
        points, staff, owner = self.points(item), {**USERS["internal"], "username": "anna"}, {**USERS["customer"], "customer_id": self.ada}
        for path, body in (("question", {"content": "Was?"}), ("assessment", {"assessment": {}}), ("decision", {"outcome": "rejected", "content": "x"}),
                           ("interim-notice", {"due_on": "2030-01-01", "content": "x"})):
            with self.subTest(path):
                self.assertEqual(request(f"/api/internal/disputes/{item['id']}/{path}", body).status, 401)
                self.assertEqual(request(f"/api/internal/disputes/{item['id']}/{path}", body, owner).status, 403)
                self.assertEqual(request(f"/api/customer/disputes/{item['id']}/{path}", body, owner).status, 404)
                self.assertEqual(request(f"/api/internal/disputes/unbekannt/{path}", body, staff).status, 404 if path != "assessment" else 400)
                self.assertEqual(request(f"/api/internal/disputes/{item['id']}/{path}", {**body, "mehr": 1}, staff).status, 400)
        base = f"/api/internal/disputes/{item['id']}/"
        self.assertEqual(request(base + "question", {"content": "Was?"}, staff).json()["dispute"]["state"], "waiting")
        given = {"points": points, "summary": "Kurz", "prospects": "poor", "amount": None, "recommendation": "rejected"}
        self.assertEqual(request(base + "assessment", {"assessment": given}, staff).status, 200)
        self.assertEqual(request(base + "decision", {"outcome": "rejected", "content": "Grund"}, staff).json()["dispute"]["state"], "rejected")


if __name__ == "__main__":
    unittest.main()
