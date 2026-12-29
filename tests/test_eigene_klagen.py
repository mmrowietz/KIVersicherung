"""Eigene Klagen und Mahnbescheide: Forderungen, Freigabe, Verlauf, Verzicht, Trennung und Datenschutz."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch

from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from dunning_case import dun
from holder_case import RISK
from test_schadenzahlung import PaymentCase
from test_todesfall import CONTACT
from test_verfahren import NOW, Proceedings
from backend.auth import service as auth
from backend.database import applications as store
from backend.database.migrations import runner
from backend.database.paths import contracts_path
from backend.jobs import daily
from backend.modules.billing import dunning
from backend.modules.customers.privacy import inventory, retention
from backend.modules.disputes import ancillary, proceedings, recoveries
from backend.modules.documents import deliveries
from backend.modules.products.demo_tariff import calculate_demo

HOME = "10115 Teststadt"
LOCAL, CENTRAL = "Amtsgericht Teststadt", "Zentrales Mahngericht"


class RecoveryCase(Proceedings, PaymentCase):
    """``anna`` schlägt vor, ``bernd`` gibt frei. Zuständig ist nach Regel ``bernd``."""
    decide = PaymentCase.decide

    def setUp(self):
        super().setUp()
        self.accounts()

    def dunned(self):
        """Der erste Beitrag ist zwei Wochen nach dem Beginn fällig. Beide Mahnfristen enden bis Tag 70."""
        self.assertEqual(dun(self.day(20), self.day(40)), [1, 1])

    def reclaim(self, amount="50"):
        """80,50 EUR gezahlt, danach weniger entschieden. Die Zahlungsfrist von 30 Tagen ist heute abgelaufen."""
        with self.at(self.day(150)):
            claim = self.redecide(self.paid(), amount=amount) if amount else self.redecide(self.paid(), "rejected", None)
        return claim

    def found(self):
        return store.list_recoveries()["receivables"]

    def suggest(self, route="payment_order", actor="anna", entry=None, **more):
        entry = entry or self.found()[0]
        values = {"claim_id": entry["claim_id"], "items": [item["key"] for item in entry["items"]], **more}
        return store.propose_recovery(entry["policy_id"], entry["customer_id"], route, "Nicht gezahlt", actor=actor, **values)

    def approved(self, route="payment_order", **more):
        return store.approve_recovery(self.suggest(route, **more)["id"], "bernd")

    def submit(self, item, actor="bernd", **values):
        order = item["route"] == "payment_order"
        values = {"body": CENTRAL if order else LOCAL, "venue": LOCAL if order else None, "residence": HOME, "filed_on": store.clock.today(), **values}
        return store.file_recovery(item["id"], actor=actor, **values)

    def filed(self, route="payment_order", **more):
        item = self.submit(self.approved(route, **more))
        return item, item["proceedings"][-1]

    def file(self, item):
        return store.recovery_details(item["id"])

    def judged(self, case, outcome, amount=None, basis="final"):
        store.record_proceeding_result(case["id"], outcome, "Tenor", store.clock.today(), case["assignee"], amount=amount)
        return self.effect(case, basis, case["assignee"]) if basis else self.now(case)

    def carry_out(self, case, amounts=None):
        store.implement_proceeding(case["id"], "So setzen wir es um", case["assignee"], amounts=amounts)
        return self.now(case)

    def pay(self, amount):
        store.record_payment(self.pid, str(amount), store.clock.today(), "anna")

    def last(self, kind="dunning"):
        letter = self.rows("SELECT title, content FROM documents WHERE kind = ? ORDER BY rowid", kind)[-1]
        return letter["title"] + "\n" + letter["content"]

    def execute(self, sql, *params):
        with closing(store.open_store()) as db, db:
            db.execute(sql, params)


class RuleTests(unittest.TestCase):
    def test_every_result_has_a_customer_text_and_a_way_to_end(self):
        for kind in proceedings.OWN:
            for outcome in proceedings.RESULTS[kind]:
                with self.subTest(kind=kind, outcome=outcome):
                    self.assertTrue(proceedings.told(kind, outcome))
                    self.assertNotIn("provisional", proceedings.bases(kind, outcome))
        self.assertEqual(proceedings.bases("payment_order", "objected"), ())
        self.assertLessEqual(set(proceedings.needs_amount("recovery")), set(proceedings.PAYING))
        self.assertEqual(list(proceedings.parties("payment_order")), ["customer"])

    def test_rules_need_a_version_and_a_period(self):
        self.assertEqual(recoveries.RULES.reclaim_due("2026-01-15"), "2026-02-14")
        for values in (("", 30), ("v", 0)):
            with self.subTest(values), self.assertRaises(ValueError):
                recoveries.RecoveryRules(*values)


class AncillaryTests(unittest.TestCase):
    def test_fee_follows_the_official_steps(self):
        for value, expected in (("0.01", "40"), ("500", "40"), ("500.01", "61"), ("1000", "61"), ("1500", "82"), ("2000", "103"), ("3000", "125.50"), ("5000", "170.50"),
                                ("10000", "283"), ("13000", "313.50"), ("25000", "435.50"), ("50000", "638"), ("65000", "778"), ("200000", "2038"), ("230000", "2248"), ("500000", "4138")):
            with self.subTest(value):
                self.assertEqual(ancillary.fee(value), D(expected))
        with self.assertRaises(ValueError):
            ancillary.fee("0")

    def test_order_has_a_minimum_and_is_credited(self):
        self.assertEqual(ancillary.court_fee("payment_order", "50"), (D("38.00"), D("0.00")))
        self.assertEqual(ancillary.court_fee("payment_order", "3000"), (D("62.75"), D("0.00")))
        self.assertEqual(ancillary.court_fee("recovery", "3000"), (D("376.50"), D("0.00")))
        self.assertEqual(ancillary.court_fee("recovery", "2000", "3000"), (D("309.00"), D("51.50")))

    def test_interest_follows_rates_days_and_payments(self):
        full = [("2026-01-01", "1000")]
        self.assertEqual(ancillary.interest(full, "2026-01-01", "2026-12-31"), D("63.96"))  # 181 Tage 6,27 %, 184 Tage 6,52 %
        self.assertEqual(ancillary.interest(full, "2024-01-01", "2024-06-30"), D("0.00"))  # vorher war nichts offen
        self.assertEqual(ancillary.interest([("2024-01-01", "1000")], "2024-01-01", "2024-06-30"), D("42.86"))  # Schaltjahr
        self.assertEqual(ancillary.interest([*full, ("2026-02-01", "0")], "2026-01-01", "2026-12-31"), D("5.33"))
        self.assertEqual([ancillary.interest(full, start, "2026-03-01") for start in (None, "2026-03-02")], [D("0.00")] * 2)
        with self.assertRaises(ValueError):
            ancillary.rate_on("2012-12-31")

    def test_limitation(self):
        def case(filed, ended=None, title=None):
            return {"filed_on": filed, "ended_on": ended, "title_on": title}
        for cases, today, state, last in (
                ([], "2026-12-26", "running", "2029-12-31"), ([], "2029-12-31", "running", "2029-12-31"), ([], "2030-01-01", "expired", "2029-12-31"),
                ([case("2028-01-01")], "2031-01-01", "suspended", None), ([case("2030-02-01")], "2031-01-01", "expired", "2029-12-31"),
                ([case("2028-01-01", "2028-01-31")], "2028-03-01", "running", "2030-07-31"),  # 31.01. bis 31.07. zählt als Nachlauf
                ([case("2028-01-01", "2028-01-31"), case("2028-01-31", "2028-01-31")], "2028-03-01", "running", "2030-07-31"),  # keine doppelte Hemmung
                ([case("2026-06-01", "2026-06-30")], "2026-12-26", "running", "2029-12-31"),  # Hemmung vor Beginn der Frist
                ([case("2028-01-01", "2028-06-01", "2028-05-01")], "2028-07-01", "titled", "2058-05-01")):
            with self.subTest(cases=cases, today=today):
                found = ancillary.limitation("2026-05-05", cases, today)
                self.assertEqual((found["state"], found["on"]), (state, last))
        self.assertEqual([ancillary.limitation("2026-05-05", [], day)["warn"] for day in ("2029-07-04", "2029-07-05")], [False, True])


class ReceivableTests(RecoveryCase):
    def test_premiums_appear_only_after_the_completed_dunning(self):
        self.assertEqual(self.found(), [])
        dun(self.day(20))
        self.assertEqual(self.found(), [])
        dun(self.day(40))
        entry, = self.found()
        self.assertEqual((entry["policy_id"], entry["customer_id"], entry["claim_id"], D(entry["total"])), (self.pid, self.ada, None, self.premium))
        with self.at(self.day(45)):
            self.assertEqual(self.found(), [])

    def test_contested_held_and_settled_premiums_are_excluded(self):
        self.dunned()
        key, = self.keys("invoice")
        dispute = self.object(key)
        self.assertEqual(self.found(), [])
        store.withdraw_dispute(dispute["id"], "kunde", customer_id=self.ada)
        self.assertEqual(self.found(), [])  # Nach dem Ende des Einspruchs läuft die Mindestfrist erneut.
        with self.at(NOW(20)):
            self.assertEqual(len(self.found()), 1)
            store.place_dunning_hold(self.pid, "Klärung", actor="anna")
            self.assertEqual(self.found(), [])
            store.release_dunning_hold(self.pid, "Geklärt", "anna")
            self.assertEqual(len(self.found()), 1)
            self.pay(self.premium)
            self.assertEqual(self.found(), [])

    def test_reclaims_appear_after_the_payment_period(self):
        claim = self.reclaim()
        for day, count in ((180, 0), (181, 1)):
            with self.subTest(day), self.at(self.day(day)):
                self.assertEqual(len(self.found()), count)
        entry, = self.found()
        self.assertEqual((entry["claim_id"], entry["claim_number"], entry["total"], entry["items"][0]["due"]), (claim["id"], claim["number"], "30.50", self.day(180)))

    def test_contested_and_defended_claims_and_deaths_are_excluded(self):
        claim = self.reclaim()
        dispute = self.object(self.keys("claim_decision")[-1])
        self.assertEqual(self.found(), [])
        store.withdraw_dispute(dispute["id"], "kunde", customer_id=self.ada)
        self.assertEqual(len(self.found()), 1)
        store.open_defence(claim["id"], LOCAL, "Schadensersatz", NOW(), "Vera Beispielfrau", [1], "anna")
        self.assertEqual(self.found(), [])

    def test_death_excludes_every_receivable(self):
        self.dunned()
        self.reclaim()
        self.assertEqual(len(self.found()), 2)
        store.report_death(self.ada, NOW(), "Sterbeurkunde", CONTACT, "anna")
        self.assertEqual(self.found(), [])


class ApprovalTests(RecoveryCase):
    def test_the_system_determines_the_amount(self):
        self.dunned()
        self.pay("10")
        item = self.suggest()
        self.assertRegex(item["number"], r"^FOR-\d{4}-000001$")
        self.assertEqual((item["state"], D(item["amount"]), item["route_label"], item["residence"]), ("open", self.premium - 10, "Mahnbescheid beantragen", HOME))
        self.assertEqual(self.found(), [])
        self.assertEqual([entry["id"] for entry in store.list_recoveries()["running"]], [item["id"]])

    def test_proposals_check_their_input(self):
        self.dunned()
        entry, = self.found()
        claim = self.reclaim()
        for values in ({"route": "enforcement"}, {"route": None}, {"items": []}, {"items": "x"}, {"items": ["charge:fehlt"]}, {"items": [entry["items"][0]["key"]] * 2},
                       {"items": [1]}, {"claim_id": claim["id"]}, {"previous_id": "fehlt"}):
            with self.subTest(values), self.assertRaises(ValueError):
                self.suggest(entry=entry, **values)
        for changed in ({"policy_id": "fehlt"}, {"customer_id": "fehlt"}, {"customer_id": None}):
            with self.subTest(changed), self.assertRaises(ValueError):
                self.suggest(entry={**entry, **changed})
        with self.assertRaises(ValueError):
            store.propose_recovery(self.pid, self.ada, "recovery", " ", [entry["items"][0]["key"]], "anna")
        self.assertEqual(self.count("recoveries"), 0)

    def test_only_a_legal_person_approves(self):
        self.dunned()
        item = self.suggest(actor="bernd")
        for actor in ("carla", "technik", "fehlt"):
            with self.subTest(actor), self.assertRaises(ValueError):
                store.approve_recovery(item["id"], actor)
        with self.assertRaisesRegex(ValueError, "zurückziehen"):
            store.reject_recovery(item["id"], "Nein", "bernd")
        self.assertEqual(store.approve_recovery(item["id"], "dora")["state"], "approved")
        with self.assertRaisesRegex(ValueError, "Stand"):
            store.approve_recovery(item["id"], "dora")

    def test_whoever_decided_the_claim_does_not_approve(self):
        with self.at(self.day(150)):
            claim = self.paid()
            self.review(claim, "bernd")
            self.decide(store.claim_details(claim["id"]), self.entry(claim, outcome="partial", amount="50", reason="Neu"), actor="bernd")
        item = self.suggest("recovery")
        with self.assertRaisesRegex(ValueError, "nicht über den Schaden"):
            store.approve_recovery(item["id"], "bernd")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "did not decide"):
            self.execute("INSERT INTO recovery_decisions (recovery_id, outcome, recorded_by, recorded_at, effective_at) VALUES (?, 'approved', 'bernd', '9', '9')",
                         item["id"])
        self.assertEqual(store.approve_recovery(item["id"], "dora")["state"], "approved")

    def test_rejected_and_withdrawn_proposals_can_be_repeated(self):
        self.dunned()
        with self.assertRaises(ValueError):
            store.reject_recovery(self.suggest()["id"], "", "bernd")
        first = store.list_recoveries()["running"][0]
        self.assertEqual(store.reject_recovery(first["id"], "Zu teuer", "bernd")["state"], "rejected")
        second = self.approved()
        self.assertEqual(store.withdraw_recovery(second["id"], "Ratenzahlung vereinbart", "carla")["state"], "withdrawn")
        with self.assertRaisesRegex(ValueError, "Stand"):
            self.submit(second)
        self.assertEqual(len(self.found()), 1)
        self.assertEqual({entry["state"] for entry in store.list_recoveries()["finished"]}, {"rejected", "withdrawn"})

    def test_settled_proposals_lapse_with_the_daily_job(self):
        self.dunned()
        item = self.approved()
        self.assertEqual((daily.run_disputes()["failed"], self.file(item)["state"]), (0, "approved"))
        self.pay(self.premium)
        with self.assertRaisesRegex(ValueError, "ausgeglichen"):
            self.submit(item)
        self.assertEqual((daily.run_disputes()["failed"], self.file(item)["state"]), (0, "lapsed"))


class FilingTests(RecoveryCase):
    def test_filing_opens_the_proceeding_without_a_letter(self):
        self.dunned()
        letters = self.count("documents")
        item, case = self.filed()
        self.assertEqual((item["state"], case["kind_label"], case["state"], case["assignee"], case["venue"], case["residence"], case["reserves"][-1]["amount"]),
                         ("filed", "Mahnbescheid des Versicherers", "running", "bernd", LOCAL, HOME, "150.00"))
        self.assertEqual((D(case["claimed_amount"]), {key: D(value) for key, value in case["filed"].items()}), (self.premium, {"1": self.premium}))
        self.assertEqual(self.count("documents"), letters)

    def test_only_what_is_still_open_is_filed(self):
        self.dunned()
        item = self.approved()
        self.pay("10")
        self.assertEqual(D(self.submit(item)["proceedings"][-1]["claimed_amount"]), self.premium - 10)

    def test_a_later_increase_is_not_covered_by_the_approval(self):
        claim = self.reclaim()
        item = self.approved("recovery")
        self.redecide(claim, amount="40")
        with self.assertRaisesRegex(ValueError, "nicht durchsetzbar"):
            self.submit(item)  # Für die neue Entscheidung läuft die Zahlungsfrist noch.
        with self.at(NOW(40)):
            self.assertEqual(self.submit(item)["proceedings"][-1]["claimed_amount"], "30.50")

    def test_filing_checks_approval_residence_day_and_courts(self):
        self.dunned()
        with self.assertRaisesRegex(ValueError, "Stand"):
            self.submit(self.suggest())
        item = store.approve_recovery(store.list_recoveries()["running"][0]["id"], "bernd")
        for values in ({"body": " "}, {"venue": None}, {"residence": "80331 Musterstadt"}, {"residence": None}, {"filed_on": NOW(1)}, {"filed_on": NOW(-1)}, {"filed_on": "x"},
                       {"actor": "anna"}):
            with self.subTest(values), self.assertRaises(ValueError):
                self.submit(item, **values)
        self.object(self.keys("invoice")[0])
        with self.assertRaisesRegex(ValueError, "nicht durchsetzbar"):
            self.submit(item)
        self.assertEqual(self.count("proceedings"), 0)

    def test_a_lawsuit_names_one_court(self):
        self.reclaim()
        item = self.approved("recovery")
        with self.assertRaisesRegex(ValueError, "unmittelbar"):
            self.submit(item, venue=LOCAL)
        case = self.submit(item)["proceedings"][-1]
        self.assertEqual((case["body"], case["venue"], case["reserves"][-1]["amount"], case["kind_label"]), (LOCAL, LOCAL, "3000.00", "Klage des Versicherers, 1. Instanz"))


class ResultTests(RecoveryCase):
    def test_enforcement_order_ends_without_a_change(self):
        self.dunned()
        item, case = self.filed()
        case = self.judged(case, "upheld")
        self.assertEqual((case["state"], D(case["amount"]), self.file(item)["state"]), ("ended", self.premium, "completed"))
        self.assertEqual(self.found(), [])  # Der Titel liegt vor, die Forderung wird nicht erneut geltend gemacht.
        for text in ("Ergebnis zu unserer Forderung", "Unser Mahnbescheid gegen Sie", "Vollstreckungsbescheid gegen Sie", f"Noch offen sind {self.premium}"):
            self.assertIn(text, self.last())
        for text in ("bernd", "Nicht gezahlt"):
            self.assertNotIn(text, self.last())

    def test_paid_only_when_the_account_is_settled(self):
        self.dunned()
        item, case = self.filed()
        with self.assertRaisesRegex(ValueError, "offen"):
            self.judged(case, "satisfied", basis=None)
        self.pay(self.premium)
        self.assertEqual(self.judged(case, "satisfied", basis=None)["state"], "ended")
        self.assertIn("nichts mehr offen", self.last())
        self.assertEqual(self.file(item)["state"], "completed")

    def test_lost_premiums_are_waived_and_never_dunned_again(self):
        self.dunned()
        item, case = self.filed("recovery")
        case = self.judged(case, "repelled")
        self.assertEqual(case["state"], "effective")
        self.assertEqual(self.carry_out(case)["state"], "ended")
        account = self.account(self.ada)
        self.assertEqual((account["balance"], [entry["kind"] for entry in account["invoices"]]), ("0.00", ["premium", "goodwill"]))
        self.assertEqual((self.found(), self.file(item)["open"]), ([], "0.00"))
        self.assertIn(f"Wir verzichten auf {self.premium}", self.last())
        self.assertEqual(dun(NOW(20)), [0])

    def test_partial_success_waives_only_the_rest(self):
        self.dunned()
        _, case = self.filed("recovery")
        for amount in (None, "0", str(self.premium), "viel"):
            with self.subTest(amount), self.assertRaises(ValueError):
                self.judged(case, "partly_upheld", amount)
        with self.assertRaisesRegex(ValueError, "kein Betrag"):
            self.judged(case, "upheld", "5")
        case = self.judged(case, "partly_upheld", "20")
        for amounts in (None, {}, {"1": "19"}, {"1": "20", "2": "0"}, {"1": str(self.premium)}):
            with self.subTest(amounts), self.assertRaises(ValueError):
                self.carry_out(case, amounts)
        self.carry_out(case, {"1": "20"})
        self.assertEqual(self.account(self.ada)["balance"], "20.00")
        self.assertIn("Davon stehen uns zu: 20.00 EUR", self.last())

    def test_payments_during_the_lawsuit_are_not_waived_twice(self):
        self.dunned()
        _, case = self.filed("recovery")
        self.pay("30")
        self.carry_out(self.judged(case, "partly_upheld", "20"), {"1": "20"})
        self.assertEqual(self.account(self.ada)["balance"], "0.00")
        self.assertIn("10.00 EUR sind bereits beglichen", self.last())

    def test_lost_reclaim_closes_the_claim(self):
        claim = self.reclaim()
        _, case = self.filed("recovery")
        self.carry_out(self.judged(case, "repelled"))
        claim = store.claim_details(claim["id"])
        self.assertEqual((claim["status"], self.money(claim), claim["items"][0]["waived"]), ("closed", ("80.50", "0.00", "0.00"), "30.50"))
        self.assertEqual(self.found(), [])
        self.assertIn("Wir verzichten auf 30.50 EUR", self.last("claim"))

    def test_acknowledgement_and_settlement_can_be_binding(self):
        self.reclaim()
        _, case = self.filed("recovery")
        case = self.judged(case, "settled", "20", basis="accepted")
        self.assertEqual(self.carry_out(case, {"1": "20"})["state"], "ended")
        self.assertEqual(store.claim_details(self.rows("SELECT id FROM claims")[0]["id"])["items"][0]["reclaim"], "20.00")

    def test_several_receivables_share_the_result(self):
        with self.at(self.day(150)):
            claim = self.reviewed("property_damage", "personal_injury")
            claim = self.decide(claim, self.entry(claim, 1), self.entry(claim, 2))
            for position in (1, 2):
                claim = self.approve(self.propose(claim, position), position=position)
            self.decide(claim, *(self.entry(claim, position, "rejected", None, reason="Neu") for position in (1, 2)))
        _, case = self.filed("recovery")
        self.assertEqual((case["claimed_amount"], case["filed"]), ("161.00", {"1": "80.50", "2": "80.50"}))
        case = self.judged(case, "partly_upheld", "100")
        with self.assertRaisesRegex(ValueError, "höchstens"):
            self.carry_out(case, {"1": "100", "2": "0"})
        self.carry_out(case, {"1": "80.50", "2": "19.50"})
        self.assertEqual([part["reclaim"] for part in store.claim_details(claim["id"])["items"]], ["80.50", "19.50"])

    def test_open_deadlines_keep_the_proceeding_open(self):
        self.dunned()
        _, case = self.filed("recovery")
        self.deadline(case)
        with self.assertRaisesRegex(ValueError, "Fristen"):
            self.judged(case, "upheld")
        self.assertEqual(self.now(case)["state"], "decided")

    def test_withdrawn_lawsuits_can_be_repeated(self):
        self.dunned()
        item, case = self.filed("recovery")
        self.assertEqual(self.judged(case, "withdrawn", basis=None)["state"], "ended")
        self.assertEqual((self.file(item)["state"], len(self.found())), ("completed", 1))


class InstallmentTests(RecoveryCase):
    """Zweiter Vertrag mit monatlicher Zahlweise."""
    def setUp(self):
        super().setUp()
        with self.at(self.start):
            person = dict(DEMO_CUSTOMER, first_name="Rita", last_name="Rate", street="Ratenweg", email="rita@example.invalid")
            app = store.submit(RISK, calculate_demo(RISK), str(self.start), customer=person, payment_frequency="monthly")
            self.ada, self.pid = app["customer_id"], store.issue(app["id"])["policy_id"]

    def test_a_waiver_settles_the_claimed_installments_and_not_the_last_ones(self):
        dun(self.day(20), self.day(40))
        entry, = (entry for entry in self.found() if entry["policy_id"] == self.pid)
        claimed = {item["key"] for item in entry["items"]}
        case = self.submit(self.approved("recovery", entry=entry))["proceedings"][-1]
        self.carry_out(self.judged(case, "repelled"))
        with closing(store.open_store()) as db:
            still = dunning.open_amounts(db, self.pid, self.ada, NOW())
        self.assertLess(len(claimed), len(self.account(self.ada)["invoices"][0]["installments"]))
        self.assertTrue(still)
        self.assertFalse({f"charge:{key}" for key in still} & claimed)


class ObjectionTests(RecoveryCase):
    def setUp(self):
        super().setUp()
        self.dunned()
        self.item, case = self.filed()
        self.case = self.judged(case, "objected", basis=None)

    def test_objection_needs_a_new_approval_for_the_lawsuit(self):
        self.assertEqual((self.case["state"], self.case["bases"], self.case["state_label"]), ("decided", {}, "Widerspruch eingelegt, streitiges Verfahren möglich"))
        self.assertEqual(self.found(), [])
        offer = self.file(self.item)["continuation"]
        entry = {"policy_id": self.pid, "customer_id": self.ada, "claim_id": None, "items": offer["items"]}
        with self.assertRaises(ValueError):
            self.suggest("payment_order", entry=entry, previous_id=offer["previous_id"])
        with self.assertRaises(ValueError):
            self.suggest("recovery", entry=entry)
        suit = self.approved("recovery", entry=entry, previous_id=offer["previous_id"])
        self.assertIsNone(self.file(self.item)["continuation"])
        with self.assertRaisesRegex(ValueError, "zuständig"):
            self.submit(suit, actor="dora")
        case = self.submit(suit)["proceedings"][-1]
        self.assertEqual((case["kind"], case["instance"], case["previous_id"]), ("recovery", 1, self.case["id"]))
        self.assertEqual((self.now(self.case)["state"], self.file(self.item)["state"], self.now(self.case)["reserves"][-1]["amount"]), ("ended", "completed", "0.00"))

    def test_the_customer_can_demand_the_lawsuit(self):
        with self.assertRaises(ValueError):
            store.appeal_proceeding(self.case["id"], "insurer", LOCAL, "Zahlung", NOW(), "bernd")
        store.appeal_proceeding(self.case["id"], "customer", LOCAL, "Zahlung", NOW(), "bernd")
        case = self.file(self.item)["proceedings"][-1]
        self.assertEqual((case["kind"], case["instance"], D(case["claimed_amount"]), case["filed"].keys(), case["venue"]), ("recovery", 1, self.premium, {"1"}, LOCAL))
        self.carry_out(self.judged(case, "repelled"))
        self.assertEqual((self.file(self.item)["state"], self.account(self.ada)["balance"]), ("completed", "0.00"))

    def test_without_a_lawsuit_the_order_ends_by_withdrawal(self):
        self.assertEqual(self.judged(self.case, "withdrawn", basis=None)["state"], "ended")
        self.assertEqual(len(self.found()), 1)

    def test_appeal_opens_the_next_instance(self):
        store.appeal_proceeding(self.case["id"], "customer", LOCAL, "Zahlung", NOW(), "bernd")
        case = self.judged(self.file(self.item)["proceedings"][-1], "repelled", basis=None)
        store.appeal_proceeding(case["id"], "insurer", "Landgericht Teststadt", "Zahlung", NOW(), "bernd")
        case = self.file(self.item)["proceedings"][-1]
        self.assertEqual((case["instance"], case["kind_label"], case["filed"].keys()), (2, "Klage des Versicherers, 2. Instanz", {"1"}))


class SeparationTests(RecoveryCase):
    """Niemand verteidigt den Kunden und klagt zugleich gegen ihn."""
    def defend(self):
        claim = self.reviewed(day=120)
        return store.open_defence(claim["id"], LOCAL, "Schadensersatz", NOW(), "Vera Beispielfrau", [1], "anna")["proceedings"][-1]

    def test_the_defender_neither_approves_nor_files(self):
        self.dunned()
        self.assertEqual(self.defend()["assignee"], "bernd")
        item = self.suggest()
        with self.assertRaisesRegex(ValueError, "verteidigt"):
            store.approve_recovery(item["id"], "bernd")
        store.approve_recovery(item["id"], "dora")
        case = self.submit(item, actor="dora")["proceedings"][-1]
        self.assertEqual((case["assignee"], self.file(item)["proceeding_staff"]), ("dora", ["dora"]))
        with self.assertRaises(ValueError):
            store.assign_proceeding(case["id"], "bernd", "anna")

    def test_the_plaintiff_does_not_defend(self):
        self.dunned()
        _, case = self.filed()
        self.assertEqual((case["assignee"], self.defend()["assignee"]), ("bernd", "dora"))


class ViewTests(RecoveryCase):
    def test_customer_sees_only_filed_proceedings_without_internals(self):
        self.dunned()
        item = self.approved()
        user = {"username": "kunde", "roles": ["customer"], "customer_id": self.ada}
        shown = lambda: request(f"/api/customer/policies/{self.pid}/account", user=user)
        self.assertEqual(shown().json()["account"]["recoveries"], [])
        self.submit(item, reference="M 7/26")
        response = shown()
        entry, = response.json()["account"]["recoveries"]
        self.assertEqual((entry["kind_label"], entry["reference"], D(entry["claimed_amount"]), entry["state"]), ("Unser Mahnbescheid gegen Sie", "M 7/26", self.premium, "running"))
        for hidden in ("Nicht gezahlt", "bernd", "anna", "150.00", item["number"]):
            self.assertNotIn(hidden, response.wfile.getvalue().decode())

    def test_routes_are_internal_and_cover_the_whole_way(self):
        self.dunned()
        user = lambda name: {"username": name, "roles": ["internal"], "customer_id": None}
        base = "/api/internal/recoveries"
        entry = request(base, user=user("anna")).json()["receivables"][0]
        body = {"policy_id": self.pid, "customer_id": self.ada, "route": "payment_order", "reason": "Nicht gezahlt", "items": [entry["items"][0]["key"]]}
        for wrong in (USERS["customer"], USERS["technical"]):
            self.assertEqual(request(base, body, user=wrong).status, 403)
        self.assertEqual(request(base, {**body, "amount": "1"}, user=user("anna")).status, 400)
        item = request(base, body, user=user("anna")).json()["recovery"]
        path = f"{base}/{item['id']}"
        self.assertEqual(request(f"{path}/approval", {}, user=user("anna")).status, 400)
        self.assertEqual(request(f"{path}/approval", {}, user=user("bernd")).json()["recovery"]["state"], "approved")
        filing = {"body": CENTRAL, "venue": LOCAL, "residence": HOME, "filed_on": NOW()}
        case = request(f"{path}/filing", filing, user=user("bernd")).json()["recovery"]["proceedings"][0]
        note = {"topic": "reference", "content": "M 9/26", "occurred_on": NOW()}
        self.assertEqual(request(f"/api/internal/proceedings/{case['id']}/notes", note, user=user("anna")).json()["recovery"]["proceedings"][0]["reference"], "M 9/26")
        self.assertEqual(request(f"{base}/fehlt", user=user("anna")).status, 404)
        self.assertEqual(request(f"{path}/withdrawal", {"reason": "x"}, user=user("anna")).status, 400)

    def test_deadlines_and_missing_staff_show_up_in_the_list(self):
        self.dunned()
        _, case = self.filed()
        self.deadline(case, NOW(3))
        entry, = store.list_recoveries()["running"]
        self.assertEqual((entry["proceeding"], entry["assignee"], entry["deadline_alerts"][0]["due_on"]), (case["number"], "bernd", NOW(3)))


class PrivacyTests(RecoveryCase):
    def unit(self):
        with closing(store.open_store()) as db:
            return next(entry for entry in retention.customer_units(db, self.ada, self.day(9000)) if entry.kind == "contract")

    def test_running_matters_block_the_erasure(self):
        self.dunned()
        store.cancel(self.pid, NOW(40), reason="customer_request")
        free = self.unit().blocked
        item = self.suggest()
        self.assertNotEqual(self.unit().blocked, free)
        store.withdraw_recovery(item["id"], "Doch nicht", "anna")
        self.assertEqual(self.unit().blocked, free)

    def test_disclosure_withholds_reasons_and_erasure_keeps_amounts(self):
        self.dunned()
        self.filed()
        disclosed = str(store.disclose(self.ada, "Anfrage", "tester"))
        self.assertIn("Klagen des Versicherers", disclosed)
        self.assertIn(LOCAL, disclosed)
        for hidden in ("Nicht gezahlt", "bernd"):
            self.assertNotIn(hidden, disclosed)
        with closing(store.open_store()) as db, db:
            inventory.erase(db, inventory.subject(db, [self.ada], self.pid), ("contract",))
        left = str([self.rows(f"SELECT * FROM {table}") for table in ("recoveries", "recovery_items", "recovery_decisions", "proceedings", "proceeding_recovery_items")])
        for hidden in ("Nicht gezahlt", LOCAL, HOME, CENTRAL):
            self.assertNotIn(hidden, left)
        self.assertIn(str(self.premium), left)


class DatabaseTests(RecoveryCase):
    def test_database_enforces_the_approval(self):
        self.dunned()
        item = self.suggest(actor="bernd")
        decision = "INSERT INTO recovery_decisions (recovery_id, outcome, reason, recorded_by, recorded_at, effective_at) VALUES (?, ?, ?, ?, '9', '9')"
        opening = """INSERT INTO proceedings (id, number, recovery_id, kind, claimed_amount, venue, residence, instance, opened_by, body, subject, received_on, ruleset, recorded_by, recorded_at, effective_at)
            VALUES ('x', 'x', ?, 'recovery', ?, ?, 'x', 1, 'insurer', 'x', 'x', '1', 'x', 'x', '9', '9')"""
        for sql, params, message in (
                (decision, (item["id"], "rejected", None, "dora"), "CHECK"),
                (opening, (item["id"], "5", "x"), "needs approval"), (opening, (item["id"], None, "x"), "CHECK|approval"),
                ("UPDATE recoveries SET route = 'recovery'", (), "final"), ("DELETE FROM recovery_items", (), "final"), ("UPDATE recovery_items SET amount = '1'", (), "final")):
            with self.subTest(sql=sql[:50], params=params), self.assertRaisesRegex(sqlite3.IntegrityError, message):
                self.execute(sql, *params)
        store.approve_recovery(item["id"], "dora")
        self.submit(item)
        amount = "INSERT INTO proceeding_recovery_items (proceeding_id, item_id, amount, recorded_by, recorded_at, effective_at) VALUES (?, ?, ?, 'x', '9', '9')"
        case = self.rows("SELECT id FROM proceedings")[0]["id"]
        for sql, params, message in ((amount, (case, 1, "9999"), "not approved"), (amount, (case, 99, "1"), "not approved"),
                                     (decision, (item["id"], "withdrawn", "x", "anna"), "closed")):
            with self.subTest(sql=sql[:50], params=params), self.assertRaisesRegex(sqlite3.IntegrityError, message):
                self.execute(sql, *params)

    def test_parallel_proposals_claim_once(self):
        self.dunned()
        entry, = self.found()
        self.suggest(entry=entry)
        with self.assertRaisesRegex(ValueError, "schon geltend gemacht"):
            self.suggest(entry=entry)

    def test_a_failing_letter_waives_nothing(self):
        self.dunned()
        _, case = self.filed("recovery")
        case = self.judged(case, "repelled")
        with patch("backend.modules.documents.service.create_recovery_result", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.carry_out(case)
        self.assertEqual((self.now(case)["state"], D(self.account(self.ada)["balance"])), ("effective", self.premium))


class MigrationTests(RecoveryCase):
    def test_stored_proceedings_and_repayments_survive(self):
        """Bestand der Version 39 mit Verfahren, Fristen und einer Rückzahlung."""
        with self.at(self.day(150)):
            claim = self.redecide(self.paid())
        store.record_claim_repayment(claim["id"], 1, "10", "anna")
        case = store.open_defence(claim["id"], LOCAL, "Schadensersatz", NOW(), "Vera Beispielfrau", [1], "anna")["proceedings"][-1]
        self.deadline(case)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "alt.db"
            with closing(sqlite3.connect(path)) as db:
                db.row_factory = sqlite3.Row
                for migration in runner.MIGRATIONS[:39]:
                    migration.apply(db)
                db.commit()
                db.execute("PRAGMA foreign_keys = OFF")
                db.execute("ATTACH ? AS neu", (str(contracts_path()),))
                triggers = db.execute("SELECT name, sql FROM main.sqlite_master WHERE type = 'trigger'").fetchall()
                for name, _ in triggers:
                    db.execute(f"DROP TRIGGER main.{name}")
                tables = [row[0] for row in db.execute("SELECT name FROM main.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
                for table in tables:
                    columns = [row["name"] for row in db.execute(f"PRAGMA main.table_xinfo({table})") if not row["hidden"]]
                    db.execute(f"DELETE FROM main.{table}")
                    db.execute(f"INSERT INTO main.{table} ({', '.join(columns)}) SELECT {', '.join(columns)} FROM neu.{table}")
                for _, sql in triggers:
                    db.execute(sql)
                db.commit()
                db.execute("DETACH neu")
                db.execute("PRAGMA user_version = 39")
                db.commit()
                before = {table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in tables}
            with closing(store.open_store(path)) as db:
                self.assertEqual((runner.version(db), db.execute("PRAGMA foreign_key_check").fetchall()), (runner.LATEST, []))
                self.assertEqual({table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in tables}, before)
                self.assertEqual([tuple(row) for row in db.execute("SELECT amount, kind FROM claim_repayments")], [("10.00", "payment")])
                self.assertEqual(tuple(db.execute("SELECT kind, claim_id, recovery_id, venue FROM proceedings").fetchone()), ("defence", claim["id"], None, None))
                with self.assertRaisesRegex(sqlite3.IntegrityError, "final"):
                    db.execute("UPDATE proceedings SET kind = 'lawsuit'")



class StatementTests(RecoveryCase):
    def test_premium_carries_interest_from_the_first_reminder(self):
        with self.at(self.day(20)):
            daily.run_dunning()
            daily.run_deliveries()
        dun(self.day(40))
        entry, = self.found()
        self.assertEqual(entry["items"][0]["limitation"]["state"], "running")
        item = self.suggest(entry=entry)
        shown = item["statement"]
        self.assertEqual(shown["items"][0]["interest_from"], self.day(25))  # vier Tage bis zum Zugang, dann der nächste
        self.assertGreater(D(shown["interest"]), 0)
        self.assertEqual((D(shown["court_fee"]), D(shown["total"])), (D("38.00"), self.premium + D(shown["interest"]) + D("38.00")))

    def test_without_delivery_there_is_no_interest(self):
        self.dunned()
        item = self.suggest()
        with patch.object(deliveries, "by_policy", lambda *_: {}):
            shown = self.file(item)["statement"]
        self.assertEqual((shown["interest"], shown["items"][0]["interest_from"]), ("0.00", None))

    def test_reclaim_waits_for_service_and_counts_from_the_first_payment(self):
        self.reclaim()
        item = self.suggest()
        self.assertEqual((item["statement"]["interest"], item["statement"]["items"][0]["interest_from"]), ("0.00", None))
        paid = self.rows("SELECT MIN(effective_at) AS day FROM claim_payments")[0]["day"]
        self.assertEqual(item["items"][0]["limitation"]["on"], f"{int(paid[:4]) + 3}-12-31")

    def test_filing_stores_the_statement_and_suspends(self):
        self.dunned()
        item, case = self.filed()
        self.assertEqual((case["statement"]["court_fee"], case["statement"]["ruleset"]), ("38.00", ancillary.VERSION))
        self.assertEqual(item["items"][0]["limitation"]["state"], "suspended")
        row, = self.rows("SELECT principal, limitation_state FROM recovery_statement_items")
        self.assertEqual((D(row["principal"]), row["limitation_state"]), (self.premium, "running"))
        for sql in ("UPDATE recovery_statements SET interest = '1'", "UPDATE recovery_statement_items SET interest = '1'"):
            with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                self.execute(sql)
        self.judged(case, "upheld")
        done = self.file(item)
        self.assertEqual((done["items"][0]["limitation"]["state"], done["statement"]), ("titled", None))

    def test_lawsuit_after_objection_credits_the_order(self):
        self.dunned()
        item, case = self.filed()
        self.judged(case, "objected", basis=None)
        follow = self.file(item)["continuation"]
        entry = {"policy_id": self.pid, "customer_id": self.ada, "claim_id": None, "items": follow["items"]}
        shown = self.suggest("recovery", entry=entry, previous_id=follow["previous_id"])["statement"]
        self.assertEqual((shown["court_fee"], shown["court_fee_credit"], shown["court_fee_due"]), ("120.00", "38.00", "82.00"))


if __name__ == "__main__":
    unittest.main()
