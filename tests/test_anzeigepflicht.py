"""Falsche Angaben im Antrag und Gefahrerhöhung (§§ 19 bis 27 VVG): Regel, Anhörung, Entscheidung, Schriftform und Folgen."""
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from decimal import Decimal as D

from api_client import USERS, request
from disclosure_case import DisclosureCase, record_notice
from test_vorgangspfade import ObservedCase
from backend.database import applications as store
from backend.database import disclosure_store, worklist_store
from backend.modules.claims import service as claims
from backend.modules.disclosure import journal, rules
from backend.modules.documents import pre_contract

FOUND = rules.Finding("2026-02-01", True, True, "", "50.00", "70.00", "EUR")
KNOWN, TODAY = "2027-01-01", "2027-01-05"


def measures(fault, finding=FOUND, kind=rules.STATEMENT, cause=None, known=KNOWN, today=TODAY):
    return [item.measure for item in rules.options(kind, cause, known, finding, fault, today)]


class RuleTests(unittest.TestCase):
    def test_false_statement_follows_fault_and_insurability(self):
        refused = replace(FOUND, insurable=False, premium_after=None)
        expected = {"none": (["waive", "adjust"], ["waive", "terminate_notice"]), "slight": (["waive", "adjust"], ["waive", "terminate_notice"]),
                    "gross": (["waive", "adjust"], ["waive", "rescind"]), "intent": (["waive", "rescind"], ["waive", "rescind"]),
                    "fraud": (["waive", "rescind", "contest"], ["waive", "rescind", "contest"])}
        for fault, (insurable, uninsurable) in expected.items():
            with self.subTest(fault):
                self.assertEqual((measures(fault), measures(fault, refused)), (insurable, uninsurable))
        retroactive = {fault: rules.options(rules.STATEMENT, None, KNOWN, FOUND, fault, TODAY)[1].retroactive for fault in ("none", "slight", "gross")}
        self.assertEqual(retroactive, {"none": False, "slight": True, "gross": True})
        self.assertTrue(all(item.written for item in rules.options(rules.STATEMENT, None, KNOWN, FOUND, "intent", TODAY)[1:]))

    def test_without_separate_notice_only_fraud_has_a_consequence(self):
        silent = replace(FOUND, notified=False)
        self.assertEqual({fault: measures(fault, silent) for fault in rules.FAULTS},
                         {"none": ["waive"], "slight": ["waive"], "gross": ["waive"], "intent": ["waive"], "fraud": ["waive", "contest"]})
        self.assertIn("§ 19 Abs. 5", rules.obstacle(rules.STATEMENT, KNOWN, silent, None))
        self.assertIsNone(rules.obstacle(rules.STATEMENT, KNOWN, silent, "Gefälschter Nachweis"))

    def test_risk_increase_follows_cause_and_fault(self):
        for cause, fault, expected in (("own", "none", ["waive"]), ("own", "slight", ["waive", "adjust", "terminate_notice"]), ("own", "gross", ["waive", "adjust", "terminate_now"]),
                                       ("own", "intent", ["waive", "adjust", "terminate_now"]), ("external", "none", ["waive", "adjust", "terminate_notice"])):
            with self.subTest(cause=cause, fault=fault):
                self.assertEqual(measures(fault, replace(FOUND, notified=False), rules.INCREASE, cause), expected)
        self.assertNotIn("fraud", rules.faults(rules.INCREASE))

    def test_immaterial_facts_and_early_knowledge_exclude_every_right(self):
        cheaper = replace(FOUND, premium_after="50.00")
        self.assertEqual((measures("gross", cheaper), measures("slight", cheaper, rules.INCREASE, "own")), (["waive"], ["waive"]))
        self.assertIn("§ 27", rules.obstacle(rules.INCREASE, KNOWN, cheaper, None))
        self.assertIn("schon beim Vertragsschluss bekannt", rules.obstacle(rules.STATEMENT, FOUND.concluded_on, FOUND, "Hinweis"))
        self.assertEqual(measures("intent", known=FOUND.concluded_on, today=FOUND.concluded_on), ["waive"])

    def test_deadlines(self):
        self.assertEqual((rules.due_on("2027-01-31"), rules.sent_until("2027-02-28")), ("2027-02-28", "2027-02-24"))
        last = rules.sent_until(rules.due_on(KNOWN))
        self.assertEqual((measures("gross", today=last), measures("gross", today="2027-01-29")), (["waive", "adjust"], ["waive"]))
        old, older = replace(FOUND, concluded_on="2021-06-01"), replace(FOUND, concluded_on="2016-06-01")  # über fünf und über zehn Jahre
        self.assertEqual((measures("gross", old), measures("intent", old), measures("fraud", older)), (["waive"], ["waive", "rescind"], ["waive"]))
        self.assertEqual(rules.contest_until(KNOWN, "2017-03-01"), "2027-03-01")

    def test_hearing_leaves_time_to_decide(self):
        days = rules.deadlines(rules.STATEMENT, KNOWN, FOUND, None)
        self.assertEqual((days, rules.answer_until(days, KNOWN), rules.answer_until(days, "2027-01-15")), (["2027-01-28"], "2027-01-19", None))
        both = rules.deadlines(rules.STATEMENT, KNOWN, FOUND, "Hinweis")
        self.assertEqual((both[1], rules.answer_until(both, "2027-01-15")), ("2027-12-28", "2027-02-02"))

    def test_own_termination_needs_more_than_ten_percent(self):
        self.assertEqual((rules.may_terminate("50.00", "55.00"), rules.may_terminate("50.00", "55.01")), (False, True))

    def test_contract_ends_with_receipt_or_a_month_later(self):
        self.assertEqual((rules.contract_day(rules.RESCIND, "2027-01-27"), rules.contract_day(rules.NOTICE, "2027-01-27")), ("2027-01-31", "2027-02-28"))


class NoticeTests(DisclosureCase):
    notice = False

    def test_old_contracts_have_no_notice_and_the_case_ends_at_once(self):
        case = self.open()
        self.assertEqual((case["state"], case["result"]["outcome"], case["hearing"]), ("closed", "no_right", None))
        self.assertEqual(self.documents("disclosure"), [])
        record_notice(self.app, "pre-contract-demo-v1")
        self.assertEqual(self.open()["result"]["outcome"], "no_right")

    def test_suspected_fraud_is_heard_without_notice(self):
        case = self.open(deception="Nachweis passt nicht zur Person")
        self.assertEqual(case["state"], "hearing")
        case = self.answer(case)
        self.assertEqual([item["measures"][-1]["measure"] for item in case["options"]], ["waive"] * 4 + ["contest"])

    def test_documents_before_the_application_carry_the_notice(self):
        self.assertIn(pre_contract.RULESET, rules.NOTICE_RULESETS)
        text = " ".join(pre_contract.duty_notice())
        for word in ("§ 19 Abs. 5 VVG", "zurücktreten", "einem Monat", "10 Prozent", "schriftlich", "fünf Jahre", "anfechten"):
            self.assertIn(word, text)


class StatementTests(DisclosureCase):
    def test_hearing_comes_first_and_names_the_circumstances(self):
        case = self.open()
        self.assertEqual((case["state"], case["due_on"], case["stated"], case["actual"]), ("hearing", rules.due_on(self.day(100)), {"family": "Single"}, {"family": "Couple"}))
        letter, = self.documents("disclosure")
        for text in ("Schreiben des Kunden", "Paar", case["hearing"]["answer_until"], "Entschieden ist noch nichts"):
            self.assertIn(text, letter["content"])
        with self.assertRaisesRegex(ValueError, "Stellung nehmen"):
            self.decide(case, "gross", "adjust")
        with closing(store.open_store()) as db, db, self.assertRaisesRegex(sqlite3.IntegrityError, "heard first"):
            journal.add(db, "disclosure_decisions", {"case_id": case["id"], "fault": "gross", "measure": "waive", "basis": "", "written": 0, "retroactive": 0, "reason": "x",
                                                     "ruleset": "x"}, "tester", store.clock.utc_now())
        late = (store.date.fromisoformat(case["hearing"]["answer_until"]) - self.start).days + 1 if hasattr(store, "date") else 120
        with self.at(self.day(late)):
            self.assertEqual(disclosure_store.details(case["id"])["state"], "decision")

    def test_adjustment_waits_for_the_signature_and_reprices_from_the_start(self):
        case = self.answer(self.open())
        self.assertEqual(case["state"], "decision")
        case = self.decide(case, "slight", "adjust")
        self.assertEqual((case["state"], self.policy(102)["inputs"]["family"]), ("signature", "Single"))
        before = len(self.documents())
        letter, closed = self.sign(case)
        self.assertEqual((closed["state"], closed["result"]["outcome"], closed["result"]["contract_day"]), ("closed", "adjusted", self.day(0)))
        policy = self.policy(1)
        self.assertEqual((policy["inputs"]["family"], policy["quote"]["premium"]), ("Couple", "68.85"))
        self.assertGreater(len(self.documents()), before)
        text = self.documents("disclosure")[-1]["content"]
        for part in (*letter["lines"][:3], "50.38", "68.85", "Kündigungsrecht", "Einspruch", closed["result"]["terminable_until"]):
            self.assertIn(part, text)
        self.assertEqual({row["change_code"] for row in self.rows("SELECT change_code FROM policy_versions WHERE change_key <> 'issue'")}, {"disclosure_adjustment"})
        self.assertGreater(D(self.account(today=self.day(103))["billed"]), self.premium)
        with self.assertRaisesRegex(ValueError, "abgeschlossen"):
            self.decide(case, "none", "waive", 103)

    def test_without_fault_the_adjustment_starts_with_the_current_year(self):
        case = self.answer(self.open(400), 401)
        self.decide(case, "none", "adjust", 402)
        _, closed = self.sign(case, 402)
        self.assertEqual(closed["result"]["contract_day"], str(self.start.replace(year=self.start.year + 1)))
        self.assertEqual((self.policy(300)["inputs"]["family"], self.policy(402)["inputs"]["family"]), ("Single", "Couple"))

    def test_changed_letter_must_be_signed_again(self):
        case = self.decide(self.answer(self.open()), "slight", "adjust")
        for day, fingerprint in ((102, "falsch"), (104, case["letter"]["sha256"])):
            with self.at(self.day(day)), self.assertRaisesRegex(ValueError, "hat sich geändert"):
                disclosure_store.sign(case["id"], fingerprint, "tester")
        self.assertEqual(self.rows("SELECT * FROM disclosure_results"), [])
        self.assertEqual(self.policy(104)["inputs"]["family"], "Single")

    def test_intent_allows_rescission_until_the_month_is_over(self):
        case = self.answer(self.open())
        with self.assertRaisesRegex(ValueError, "nicht oder nicht mehr zulässig"):
            self.decide(case, "slight", "rescind")
        case = self.decide(case, "intent", "rescind")
        late = (store.clock.date.fromisoformat(case["act_until"]) - self.start).days + 1
        with self.at(self.day(late)), self.assertRaisesRegex(ValueError, "abgelaufen"):
            disclosure_store.sign(case["id"], case["letter"]["sha256"], "tester")
        _, closed = self.sign(case)
        self.assertEqual((closed["result"]["outcome"], closed["result"]["contract_day"]), ("rescinded", self.day(106)))
        self.assertEqual(self.policy(106)["status"], "cancelled")
        review, = self.rows("SELECT * FROM change_reviews WHERE change_code = 'disclosure_rescission'")
        self.assertEqual((review["outcome"], review["request_id"]), ("accepted", closed["result"]["request_id"]))
        self.assertIn("§ 21 Abs. 2", self.documents("cancellation")[-1]["content"])

    def test_contest_needs_no_signature(self):
        case = self.decide(self.answer(self.open(deception="Gefälschter Nachweis")), "fraud", "contest")
        self.assertEqual((case["state"], case["result"]["outcome"]), ("closed", "contested"))
        self.assertNotIn("Gefälschter", self.documents("disclosure")[0]["content"])

    def test_wrong_birth_date_corrects_the_customer_and_blocks_a_second_repricing(self):
        case = self.answer(self.open(400, actual={"birth_date": "2004-05-05"}), 401)
        self.assertEqual(case["stated"], {"birth_date": "1991-05-05"})
        self.decide(case, "none", "adjust", 402)
        self.sign(case, 402)
        self.assertEqual((self.policy(300)["quote"]["premium"], self.policy(402)["quote"]["premium"]), ("50.38", "58.06"))
        with self.at(self.day(403)), self.assertRaisesRegex(ValueError, "unverändert"):
            store.correct_birth_date(self.ada, "2004-05-05", "Noch einmal")
        self.assertEqual(self.policy(300)["quote"]["premium"], "50.38")

    def test_correction_by_staff_does_not_reprice_against_a_case_without_right(self):
        case = self.decide(self.answer(self.open(actual={"birth_date": "2004-05-05"})), "slight", "waive")
        self.assertEqual(case["result"]["outcome"], "waived")
        with self.at(self.day(103)):
            self.assertEqual(store.correct_birth_date(self.ada, "2004-05-05", "Ausweis")["policies"], [])
        self.assertEqual(self.policy(103)["quote"]["premium"], "50.38")

    def test_uninsurable_age_ends_the_contract_after_a_month(self):
        case = self.open(actual={"birth_date": "2010-05-05"})
        self.assertEqual((case["finding"]["insurable"], case["finding"]["premium_after"]), (False, None))
        case = self.decide(self.answer(case), "slight", "terminate_notice")
        _, closed = self.sign(case)
        self.assertEqual(closed["result"]["contract_day"], rules.contract_day(rules.NOTICE, self.day(102)))

    def test_irrelevant_or_known_facts_need_no_hearing(self):
        self.assertEqual(self.open(actual={"birth_date": "1990-05-05"})["result"]["outcome"], "no_right")
        self.assertEqual(self.open(known=self.day(0))["result"]["outcome"], "no_right")
        self.assertEqual(self.open(known=self.day(80))["result"]["outcome"], "expired")
        self.assertEqual(self.documents("disclosure"), [])

    def test_invalid_entries(self):
        for more, text in (({"actual": {"family": "Single"}}, "schon so"), ({"actual": {"family": "Couple", "birth_date": "1990-01-01"}}, "entweder"), ({"actual": {"children": True}}, "Kinderzahl"),
                           ({"known": self.day(101)}, "Tag der Kenntnis"), ({"cause": "own"}, "Art des Falls"), ({"evidence": " "}, "Quelle"), ({"deception": 3}, "Text")):
            with self.subTest(more), self.assertRaisesRegex(ValueError, text):
                self.open(**more)
        self.open()
        with self.assertRaisesRegex(ValueError, "schon ein solcher Fall"):
            self.open()

    def test_new_holder_did_not_make_the_statements(self):
        with self.at(self.day(10)):
            self.change(self.day(20))
        with self.assertRaisesRegex(ValueError, "früheren Versicherungsnehmer"):
            self.open(actual={"children": 5})

    def test_records_are_final(self):
        case = self.decide(self.answer(self.open()), "slight", "waive")
        for table, column in (("disclosure_cases", "known_on"), ("disclosure_answers", "position"), ("disclosure_decisions", "fault"), ("disclosure_results", "outcome"),
                              ("disclosure_hearings", "answer_until")):
            with self.subTest(table), closing(store.open_store()) as db, self.assertRaises(sqlite3.IntegrityError):
                db.execute(f"UPDATE {table} SET {column} = {column}")
        with self.assertRaisesRegex(ValueError, "abgeschlossen"):
            self.answer(case, 103)


class IncreaseTests(DisclosureCase):
    notice = False  # Auf den Hinweis im Antrag kommt es hier nicht an

    def test_adjustment_from_the_day_of_the_increase(self):
        case = self.decide(self.answer(self.increase()), "slight", "adjust")
        self.assertEqual((case["state"], case["result"]["contract_day"]), ("closed", self.day(50)))
        self.assertEqual((self.policy(49)["inputs"]["children"], self.policy(50)["inputs"]["children"], self.policy(50)["quote"]["premium"]), (0, 2, "82.74"))

    def test_gross_negligence_ends_the_contract_without_notice(self):
        case = self.decide(self.answer(self.increase(cause="own")), "gross", "terminate_now")
        self.assertEqual((case["result"]["outcome"], case["result"]["contract_day"]), ("terminated", self.day(106)))
        self.assertEqual(self.policy(106)["cancellation_reason_code"], "risk_increase_termination")

    def test_days_must_fit_the_contract(self):
        for more in ({"since": -5}, {"known": self.day(40)}):
            with self.subTest(more), self.assertRaises(ValueError):
                self.increase(**more)


class FollowUpTests(DisclosureCase):
    def test_customer_may_leave_after_a_strong_increase(self):
        self.decide(self.answer(self.increase()), "slight", "adjust")
        with self.at(self.day(103)):
            self.assertEqual(store.list_policies(self.ada)[0]["disclosure_termination"]["contract_day"], self.day(104))
            disclosure_store.terminate_after_adjustment(self.pid, "ada", customer_id=self.ada)
            self.assertIsNone(store.list_policies(self.ada)[0]["disclosure_termination"])
        self.assertEqual((self.policy(104)["status"], self.policy(104)["cancelled_by"]), ("cancelled", "customer"))

    def test_this_right_ends_after_a_month(self):
        self.decide(self.answer(self.increase()), "slight", "adjust")
        with self.at(self.day(145)), self.assertRaisesRegex(ValueError, "kein Kündigungsrecht"):
            disclosure_store.terminate_after_adjustment(self.pid, "ada", customer_id=self.ada)

    def test_daily_run_closes_expired_cases(self):
        case = self.open()
        with self.at(self.day(110)):
            self.assertEqual(disclosure_store.supervise(), (1, 0, 0))
        with self.at(self.day(140)):
            self.assertEqual(disclosure_store.supervise(), (1, 1, 0))
            self.assertEqual(disclosure_store.details(case["id"])["result"]["outcome"], "expired")
            self.assertEqual(disclosure_store.supervise(), (0, 0, 0))

    def test_worklist_names_the_last_day(self):
        case = self.open()
        entries = lambda day: [(item["key"], item["due_on"]) for item in self._cases(day) if item["kind"] == "disclosure-case"]
        self.assertEqual(entries(101), [])
        self.answer(case)
        self.assertEqual(entries(102), [(str(case["id"]), rules.sent_until(case["due_on"]))])
        self.decide(case, "slight", "adjust")
        self.assertEqual(len(entries(103)), 1)
        self.sign(case, 103)
        self.assertEqual(entries(104), [])

    def _cases(self, day):
        with self.at(self.day(day)), closing(store.open_store()) as db:
            return worklist_store.cases(db, self.day(day))

    def test_claims_during_a_case_go_to_a_person(self):
        doubts = lambda day: self._doubts(day)
        self.assertEqual(doubts(60), [])
        case = self.answer(self.increase())
        self.assertEqual((doubts(40), len(doubts(60))), ([], 1))
        self.decide(case, "slight", "adjust")
        self.assertEqual((len(doubts(60)), doubts(102)), (1, []))
        self.open(103, actual={"children": 1})
        self.assertIn("Angaben im Antrag", doubts(103)[0])

    def test_termination_keeps_the_cover(self):
        case = self.decide(self.answer(self.open(actual={"birth_date": "2010-05-05"})), "slight", "terminate_notice")
        self.sign(case)
        self.assertEqual(self._doubts(60), [])

    def test_rescission_reaches_earlier_claims(self):
        case = self.decide(self.answer(self.open(actual={"birth_date": "2010-05-05"})), "intent", "rescind")
        self.sign(case)
        self.assertIn("Rücktritt", self._doubts(60)[0])

    def test_expired_increase_still_matters_for_earlier_claims(self):
        self.increase()
        with self.at(self.day(140)):
            disclosure_store.supervise()
        self.assertEqual((len(self._doubts(60)), self._doubts(141)), (1, []))

    def _doubts(self, day):
        with closing(store.open_store()) as db:
            return claims._doubts(db, self.pid, self.ada, self.day(day))

    def test_insurer_cannot_bypass_the_hearing(self):
        with self.at(self.day(100)):
            options = {item["code"] for item in store.insurer_options(self.pid)}
            self.assertFalse(options & {"disclosure_rescission", "risk_increase_termination"})
            with self.assertRaisesRegex(ValueError, "Anhörung"):
                store.insurer_cancel(self.pid, "disclosure_rescission", self.day(106), {}, "x", "tester")

    def test_customer_sees_the_own_case_without_internal_notes(self):
        self.open(deception="Interner Hinweis")
        with self.at(self.day(101)):
            shown, = disclosure_store.own_cases(self.pid, self.ada)["cases"]
            self.assertNotIn("Interner Hinweis", str(shown))
            self.assertNotIn("tester", str(shown))
            self.assertTrue(shown["open"])
            with self.assertRaises(disclosure_store.UnknownCase):
                disclosure_store.answer(shown["id"], "confirmed", "", "fremd", customer_id="andere")
            answered = disclosure_store.answer(shown["id"], "confirmed", "", "ada", customer_id=self.ada)
            self.assertEqual(answered["answers"][0]["channel"], "customer")


class RiskEndTests(DisclosureCase):
    def report(self, kind, facts, day=100, **more):
        with self.at(self.day(day)):
            return disclosure_store.report_risk_end(self.pid, kind, facts, "ada", customer_id=self.ada, **more)

    def test_lapsed_risk_ends_the_contract_with_the_report(self):
        result = self.report("risk_lapsed", {"reason": "abroad", "lapsed_on": self.day(90)})
        self.assertEqual((result["outcome"], result["contract_day"]), ("accepted", self.day(101)))
        self.assertEqual(self.policy(101)["cancellation_reason_code"], "risk_lapsed")
        stored, = self.rows("SELECT * FROM risk_end_reports")
        self.assertEqual((stored["channel"], stored["outcome"]), ("customer", "accepted"))
        self.assertEqual(len(self.documents("cancellation")), 1)
        with self.assertRaisesRegex(ValueError, "steht bereits fest"):
            self.report("risk_lapsed", {"reason": "abroad", "lapsed_on": self.day(120)})

    def test_future_day_ends_it_then(self):
        self.assertEqual(self.report("risk_lapsed", {"reason": "abroad", "lapsed_on": self.day(130)})["contract_day"], self.day(130))

    def test_double_insurance_needs_an_earlier_contract_and_no_knowledge(self):
        facts = {"insurer": "Andere Versicherung", "other_start": self.day(-50), "unaware": True}
        for more, text in (({"other_start": self.day(5)}, "erst nach"), ({"unaware": False}, "nichts von der doppelten")):
            result = self.report("double_insurance", {**facts, **more}, 99)
            self.assertEqual((result["outcome"], result["contract_day"]), ("rejected", None))
            self.assertIn(text, result["reason"])
        self.assertEqual(self.policy(101)["status"], "active")
        self.assertEqual(self.report("double_insurance", facts)["contract_day"], self.day(101))
        self.assertEqual([row["outcome"] for row in self.rows("SELECT outcome FROM change_reviews WHERE change_code = 'double_insurance' ORDER BY recorded_at")],
                         ["rejected", "rejected", "accepted"])

    def test_other_reasons_point_to_the_ordinary_termination(self):
        result = self.report("risk_lapsed", {"reason": "other", "lapsed_on": self.day(90)})
        self.assertEqual(result["outcome"], "rejected")
        self.assertIn("üblichen Frist", result["reason"])

    def test_invalid_reports(self):
        for kind, facts in (("x", {}), ("risk_lapsed", {"reason": "abroad"}), ("risk_lapsed", {"reason": "abroad", "lapsed_on": "morgen"}),
                            ("double_insurance", {"insurer": " ", "other_start": self.day(1), "unaware": True}), ("double_insurance", {"insurer": "A", "other_start": self.day(1), "unaware": "ja"})):
            with self.subTest(kind=kind, facts=facts), self.assertRaises(ValueError):
                self.report(kind, facts)


class RouteTests(DisclosureCase):
    def setUp(self):
        super().setUp()
        self.customer, self.foreign = dict(USERS["customer"], customer_id=self.ada), dict(USERS["customer"], customer_id="fremd")

    def call(self, path, body=None, user=None, status=200):
        response = request(path, body, user or USERS["internal"])
        self.assertEqual(response.status, status, response.wfile.getvalue())
        return response.json()

    def test_staff_opens_hears_and_decides(self):
        cases = "/api/internal/disclosure-cases"
        case = {"kind": "false_statement", "cause": None, "actual": {"family": "Couple"}, "occurred_on": None, "known_on": self.day(100), "evidence": "Brief", "deception": None}
        with self.at(self.day(100)):
            self.call(cases, {"policy_id": self.pid, "case": case}, self.customer, 403)
            self.call(cases, {"policy_id": self.pid}, status=400)
            number = self.call(cases, {"policy_id": self.pid, "case": case})["case"]["id"]
            path, own = f"{cases}/{number}", f"/api/customer/disclosure-cases/{number}/answers"
            decision, answer = {"fault": "slight", "measure": "adjust", "reason": "Geprüft"}, {"position": "confirmed", "content": ""}
            self.call(path + "/decision", decision, status=400)
            self.call(own, answer, self.foreign, 404)
            self.call(own, answer, self.customer)
            letter = self.call(path + "/decision", decision)["case"]["letter"]
            self.call(path + "/signature", {"sha256": "falsch"}, status=400)
            self.call(path + "/signature", {"sha256": letter["sha256"]})
            self.assertEqual(self.call(path)["case"]["id"], number)
            self.call(cases + "/999", status=404)
            self.call(f"/api/customer/policies/{self.pid}/disclosure", user=self.foreign, status=404)
            self.call(f"/api/customer/policies/{self.pid}/disclosure", user=self.customer)
            self.call(f"/api/customer/policies/{self.pid}/disclosure-termination", {}, self.foreign, 404)
            self.call(f"/api/customer/policies/{self.pid}/disclosure-termination", {}, self.customer)
        self.assertEqual(self.policy(101)["status"], "cancelled")

    def test_risk_end_only_for_the_own_contract(self):
        path, body = f"policies/{self.pid}/risk-end", {"kind": "risk_lapsed", "facts": {"reason": "abroad", "lapsed_on": self.day(100)}}
        with self.at(self.day(100)):
            self.call("/api/customer/" + path, body, self.foreign, 404)
            self.call("/api/customer/" + path, {"kind": "risk_lapsed"}, self.customer, 400)
            self.call("/api/customer/" + path, body, self.customer)
        self.assertEqual(self.policy(101)["status"], "cancelled")


class PathTests(ObservedCase, DisclosureCase):
    """Übergänge des Vertrags, wie sie der Vorgangskatalog nennt."""
    def cancelled(self):
        with self.at(self.day(99)):
            store.cancel(self.pid, self.day(364), reason="customer_request")

    def test_insurer_ends_a_contract_the_customer_cancelled(self):
        self.cancelled()
        self.sign(self.decide(self.answer(self.open()), "intent", "rescind"))
        self.saw(("disclosure_rescission", "cancelled_customer", "cancelled_insurer"))

    def test_adjustment_of_a_cancelled_contract(self):
        self.cancelled()
        self.decide(self.answer(self.increase()), "slight", "adjust")
        self.saw(("disclosure_adjustment", "cancelled_customer", "cancelled_customer"))
        self.assertEqual(self.policy(364)["status"], "cancelled")
        with self.at(self.day(103)):
            disclosure_store.terminate_after_adjustment(self.pid, "ada", customer_id=self.ada)
        self.saw(("customer_after_disclosure", "cancelled_customer", "cancelled_customer"))

    def test_reported_ends_replace_a_later_one(self):
        self.cancelled()
        with self.at(self.day(100)):
            disclosure_store.report_risk_end(self.pid, "risk_lapsed", {"reason": "abroad", "lapsed_on": self.day(120)}, "ada", customer_id=self.ada)
            disclosure_store.report_risk_end(self.pid, "double_insurance", {"insurer": "A", "other_start": self.day(-9), "unaware": True}, "ada", customer_id=self.ada)
        self.saw(("risk_lapsed", "cancelled_customer", "cancelled_customer"), ("double_insurance", "cancelled_customer", "cancelled_customer"))


if __name__ == "__main__":
    unittest.main()
