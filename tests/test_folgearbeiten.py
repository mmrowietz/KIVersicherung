"""Folgearbeiten nach Regeln, siehe docs/betrieb/folgearbeiten.md. Die Nummern nennen die Abnahmekriterien."""
import unittest
from contextlib import closing
from datetime import date, timedelta
from unittest.mock import patch

from api_client import USERS, request
from dunning_case import as_later_premium, dun
from holder_case import HolderCase
from test_abwehr import VICTIM
from test_datenschutz import PrivacyCase
from test_dokumentenversand import DeliveryCase, broken
from test_eigene_klagen import RecoveryCase
from test_einspruch import Disputes
from test_pruefliste import TODAY, ReviewCase
from test_schadenzahlung import PaymentCase
from test_verfahren import NOW, Proceedings
from backend.database import applications as store
from backend.database import dispute_rule_store, oversight_store, recovery_rule_store, worklist_store
from backend.database.paths import data_dir
from backend.jobs import daily, erasure, rulesets
from backend.modules.documents import channels
from backend.modules.followups import rules
from backend.modules.oversight import register


def pause(code):
    """Eine zuständige Person hält den Ablauf an."""
    oversight_store.switch(code, "paused", "Prüfung", "lena", True, rulesets.current())


def decisions(test, process):
    return test.rows("SELECT * FROM rule_decisions WHERE process = ? ORDER BY id", process)


class RuleValueTests(unittest.TestCase):
    def test_rules_need_a_version_and_positive_values(self):
        for build in (lambda: rules.DeferralRules("", 30, 12), lambda: rules.DeferralRules("v", 0, 12),
                      lambda: rules.ErasureLimits("v", 0), lambda: rules.RetryRules("v", 0)):
            with self.assertRaises(ValueError):
                build()


class ClaimPaymentTests(PaymentCase):
    """1: Der Zahlungsvorschlag entsteht mit der Entscheidung, die Freigabe bleibt bei einer zweiten Person."""

    def decide_with(self, **payment):
        claim = self.confirmed(self.reviewed())
        return self.decide(claim, self.entry(claim, **({"payment": payment} if payment else {})))

    def test_recipient_creates_the_proposal_and_a_second_person_approves(self):
        claim = self.decide_with(recipient="customer")
        self.assertEqual([(p["amount"], p["proposed_by"]) for p in store.list_claims()["pending_payments"]], [("80.50", "anna")])
        with self.assertRaises(ValueError):
            self.approve(claim, actor="anna")
        self.assertEqual(self.approve(claim)["status"], "closed")

    def test_without_recipient_there_is_no_proposal(self):
        self.decide_with()
        self.assertEqual(store.list_claims()["pending_payments"], [])

    def test_recipient_only_with_a_benefit(self):
        claim = self.reviewed()
        with self.assertRaisesRegex(ValueError, "Empfänger"):
            self.decide(claim, self.entry(claim, outcome="rejected", payment={"recipient": "customer"}))
        self.assertEqual(self.rows("SELECT * FROM claim_decisions"), [])


class DeferralTests(HolderCase):
    """2: Kurze Aufschübe sagt die Regel zu, alles andere entscheidet eine Person."""
    begins_in = 1

    def setUp(self):
        super().setUp()
        as_later_premium(self)
        dun(self.day(20))
        self.today = self.day(22)

    def ask(self, days=10, today=None):
        today = today or self.today
        with self.at(today):
            return store.request_payment_deferral(self.pid, str(date.fromisoformat(today) + timedelta(days=days)), "ada", customer_id=self.ada)

    def test_short_request_is_granted_and_ends_by_itself(self):
        answer = self.ask()
        self.assertTrue(answer["granted"])
        self.assertEqual(dun(self.day(25)), [0])
        self.assertEqual(dun(self.day(45)), [1])
        [entry] = decisions(self, register.DEFERRALS)
        self.assertEqual((entry["outcome"], entry["ruleset"], entry["provisions"]), ("granted", rules.DEFERRALS.version, "§ 38 VVG"))
        self.assertTrue(self.rows("SELECT 1 FROM documents WHERE title LIKE 'Zahlungsaufschub%'"))

    def test_longer_and_repeated_requests_go_to_a_person(self):
        longer = self.ask(31)
        self.assertEqual((longer["granted"], bool(longer["conversation_id"])), (False, True))
        self.assertTrue(self.ask(30)["granted"])
        with self.at(self.day(23)):
            store.release_dunning_hold(self.pid, "Zurückgenommen", "tester")
        self.assertFalse(self.ask(5, self.day(23))["granted"])
        self.assertEqual([d["outcome"] for d in decisions(self, register.DEFERRALS)], ["referred", "granted", "referred"])

    def test_running_termination_and_held_rule_go_to_a_person(self):
        dun(self.day(40), self.day(60))
        self.assertIn("Kündigung", self.summary_of(self.ask(today=self.day(61))))
        pause(register.DEFERRALS)
        self.assertIn("angehalten", self.summary_of(self.ask(today=self.day(62))))

    def summary_of(self, answer):
        self.assertFalse(answer["granted"])
        return decisions(self, register.DEFERRALS)[-1]["summary"]

    def test_past_day_and_foreign_contract_are_refused(self):
        with self.assertRaises(ValueError):
            self.ask(0)
        self.assertEqual(decisions(self, register.DEFERRALS), [])

    def test_only_the_policyholder_asks_through_the_portal(self):
        path, body = f"/api/customer/policies/{self.pid}/payment-deferral", {"until": self.day(30)}
        stranger = dict(USERS["customer"], customer_id="fremd")
        self.assertEqual(request(path, body, stranger).status, 404)
        self.assertEqual(request(path, body, USERS["internal"]).status, 403)
        with self.at(self.today):
            answer = request(path, body, dict(USERS["customer"], customer_id=self.ada))
        self.assertEqual(answer.status, 200, answer.wfile.getvalue())
        self.assertTrue(answer.json()["deferral"]["granted"])


class DisputeRemedyTests(Disputes, HolderCase):
    """3: Die Regel gibt nur statt, wenn der angegriffene Punkt nachweislich erledigt ist."""
    begins_in = 1

    def setUp(self):
        super().setUp()
        self.accounts()
        as_later_premium(self)
        dun(self.day(20))

    def notice_key(self):
        [key] = self.keys("dunning_notice")
        return key

    def pay(self, day):
        with self.at(self.day(25)):
            store.record_payment(self.pid, self.account()["balance"], day, "anna")

    def test_notice_after_payment_is_upheld_at_filing(self):
        self.pay(self.day(19))
        with self.at(self.day(26)):
            item = self.staff(self.object(self.notice_key()))
        self.assertNotIn(item["state"], ("open", "waiting"))
        [entry] = decisions(self, register.DISPUTE_REMEDIES)
        self.assertEqual((entry["outcome"], entry["recorded_by"]), ("granted", "Abhilferegel"))
        self.assertIn("Wir geben Ihrem Einspruch statt", self.dispute_letters()[-1])

    def test_notice_that_was_right_stays_with_a_person(self):
        self.pay(self.day(24))
        with self.at(self.day(26)):
            self.object(self.notice_key())
            self.assertEqual(dispute_rule_store.supervise(self.day(26))[1:], (0, 0))
        self.assertEqual(decisions(self, register.DISPUTE_REMEDIES), [])

    def test_held_rule_leaves_the_dispute_and_the_daily_job_catches_up(self):
        self.pay(self.day(19))
        pause(register.DISPUTE_REMEDIES)
        with self.at(self.day(26)):
            self.object(self.notice_key())
            self.assertEqual(decisions(self, register.DISPUTE_REMEDIES), [])
            oversight_store.switch(register.DISPUTE_REMEDIES, "running", "Fortsetzen", "lena", True, rulesets.current())
            self.assertEqual(dispute_rule_store.supervise(self.day(26)), (1, 1, 0))


class JudgmentTests(Proceedings, PaymentCase):
    """4: Ein rechtskräftiges Urteil mit festem Betrag zu einem Teilschaden wird zur Zahlung vorgeschlagen."""
    decide = PaymentCase.decide

    def setUp(self):
        super().setUp()
        self.accounts()

    def sue(self):
        claim = self.confirmed(self.reviewed())
        found = store.open_defence(claim["id"], positions=[1], actor="anna", body="Amtsgericht Musterstadt", subject="Schadensersatz",
                                   received_on=NOW(), claimant=VICTIM)
        return claim["id"], found["proceedings"][-1]

    def judge(self, case, outcome="upheld", amount="60.00"):
        store.record_proceeding_result(case["id"], outcome, "Tenor", NOW(), case["assignee"], amount=amount)
        return self.effect(case, "final", case["assignee"])

    def test_final_judgment_is_implemented_and_proposed(self):
        claim_id, case = self.sue()
        self.assertEqual(self.judge(case)["state"], "ended")
        [payment] = store.list_claims()["pending_payments"]
        self.assertEqual((payment["amount"], payment["proposed_by"]), ("60.00", case["assignee"]))
        claim = store.claim_details(claim_id)
        with self.assertRaises(ValueError):
            self.approve(claim, actor=case["assignee"])
        self.assertEqual([d["outcome"] for d in decisions(self, register.JUDGMENT_PAYMENTS)], ["implemented"])

    def test_judgment_with_an_open_deadline_stays_with_the_person(self):
        _, case = self.sue()
        store.enter_deadline(case["id"], "Kostenfestsetzung", self.day(30), "Schreiben des Gerichts", "anna")
        self.assertEqual(self.judge(case)["state"], "effective")
        self.assertEqual(store.list_claims()["pending_payments"], [])
        self.assertEqual(self.rows("SELECT * FROM claim_decisions"), [])
        self.assertEqual(decisions(self, register.JUDGMENT_PAYMENTS), [])


class RecoveryProposalTests(RecoveryCase):
    """5: Die Regel schlägt vor, eine sachkundige Person gibt frei."""

    def propose(self, offset):
        return recovery_rule_store.supervise(self.day(offset))[1:]

    def test_ripe_premiums_are_proposed_once_and_approved_by_one_person(self):
        self.dunned()
        self.assertEqual(self.propose(71), (0, 0))  # Die Wartezeit läuft noch.
        self.assertEqual(self.propose(100), (1, 0))
        self.assertEqual(self.propose(101), (0, 0))
        [entry] = store.list_recoveries()["running"]
        self.assertEqual((entry["recorded_by"], entry["state"]), ("Regel", "open"))
        self.assertEqual(store.approve_recovery(entry["id"], "bernd")["state"], "approved")

    def test_a_rejected_proposal_does_not_come_back(self):
        self.dunned()
        self.propose(100)
        store.reject_recovery(store.list_recoveries()["running"][0]["id"], "Zu teuer", "bernd")
        self.assertEqual(self.propose(101), (0, 0))

    def test_small_amounts_and_held_rule_are_not_proposed(self):
        self.dunned()
        with patch.object(recovery_rule_store, "RULES", rules.RecoveryProposalRules(rules.RECOVERY_PROPOSALS.version, 10**9, 14)):
            self.assertEqual(self.propose(100), (0, 0))
        pause(register.RECOVERY_PROPOSALS)
        self.assertEqual(self.propose(100), (0, 0))

    def test_approaching_limitation_shows_in_the_worklist(self):
        self.dunned()
        year = date.fromisoformat(self.day(14)).year + 3
        warned = lambda day: [case for case in self.cases(day) if case["kind"] == "recovery"]
        self.assertEqual(warned(f"{year - 1}-01-02"), [])
        [case] = warned(f"{year}-12-01")
        self.assertEqual((case["due_on"], case["href"]), (f"{year}-12-31", "#/recoveries"))

    def cases(self, day):
        with closing(store.open_store()) as db:
            return worklist_store.cases(db, day)


class DeliveryRetryTests(DeliveryCase):
    """6: Ein gescheiterter Versand wird nach drei Tagen einmal per Post neu versucht, danach entscheidet eine Person."""

    def setUp(self):
        self.base = date.today()  # Ein Datum für den ganzen Test, sonst wirkt ein Lauf über Mitternacht falsch.
        super().setUp()

    def deliver(self, offset=0):
        result = daily.run_deliveries(str(self.base + timedelta(days=offset)))
        self.assertEqual(result["failed"], 0)
        return result["created"]

    def fail(self, *offsets):
        with patch.dict(channels.SENDERS, {"post": broken, "portal": broken}):
            for offset in offsets:
                self.deliver(offset)

    def retry(self, offset):
        return daily.run_retries(str(self.base + timedelta(days=offset)))["created"]

    def test_one_retry_then_a_person(self):
        self.fail(0, 1, 2)
        self.assertEqual(self.retry(3), 0)
        self.assertEqual(self.retry(5), 2)
        self.fail(5, 6, 7)
        self.assertEqual(self.retry(20), 0)
        self.assertEqual({d["outcome"] for d in decisions(self, register.DELIVERY_RETRIES)}, {"retried"})
        self.assertEqual(store.list_deliveries()["counts"]["failed"], 2)


class ReviewClosureTests(ReviewCase):
    """7: Liegt das fehlende Dokument vor, schließt die Regel den Eintrag. Nach einem späteren Ereignis erzeugt sie es nicht selbst."""

    def test_entry_closes_only_with_the_document(self):
        self.execute("DELETE FROM document_deliveries")
        self.execute("DELETE FROM withdrawal_instructions")
        [document] = self.rows("SELECT * FROM documents WHERE kind = 'policy'")
        self.execute("DELETE FROM documents WHERE kind = 'policy'")
        store.change_policy(self.pid, {"family": "Couple"}, str(TODAY + timedelta(days=5)), "Heirat")
        self.assertEqual(self.evaluate(), 1)
        self.assertEqual(daily.run_reviews()["created"], 0)
        self.execute(f"INSERT INTO documents ({', '.join(document)}) VALUES ({', '.join('?' for _ in document)})", *document.values())
        self.assertEqual(daily.run_reviews()["created"], 1)
        self.assertEqual(store.list_reviews()["total"], 0)
        self.assertEqual([d["outcome"] for d in decisions(self, register.REVIEW_CLOSURE)], ["closed"])


class ErasureRunTests(PrivacyCase):
    """8: Der Löschlauf sichert zuerst. Über der Obergrenze löscht er nichts."""

    def test_run_backs_up_first_and_runs_once_a_month(self):
        self.expired()
        self.assertGreater(daily.run_erasure()["created"], 0)
        self.assertTrue(list((data_dir() / "backups").glob("automation-loeschlauf-*.db")))
        self.assertEqual(daily.run_erasure()["checked"], 0)
        self.assertEqual([d["outcome"] for d in decisions(self, register.ERASURE)], ["executed"])

    def test_too_many_entries_abort_without_deleting_and_show_in_the_worklist(self):
        self.expired()
        with patch.object(erasure, "LIMITS", rules.ErasureLimits(rules.ERASURE.version, 1)):
            result = daily.run_erasure()
        self.assertEqual((result["created"], result["failed"]), (0, 1))
        self.assertEqual(self.rows("SELECT * FROM erasure_results"), [])
        self.assertEqual([d["outcome"] for d in decisions(self, register.ERASURE)], ["aborted"])
        with closing(store.open_store()) as db:
            self.assertIn("erasure", {case["kind"] for case in worklist_store.cases(db, str(date.today()))})


if __name__ == "__main__":
    unittest.main()
