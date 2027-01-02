"""Kleine Schäden nach Regel: Bestätigung des Kunden, zwei Stufen, Auffälligkeiten, Grenzen und Freigabe."""
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from business_time import today
from file_samples import JPEG, png
from oversight_case import release
from test_folgearbeiten import pause
from test_schadendialog import DialogueCase, VASE
from test_vorgangspfade import ahead
import reasons
from backend.database import applications as store
from backend.database import oversight_store, sanctions_store, small_claim_store, worklist_store
from backend.database.migrations import v056_small_claims as migration
from backend.jobs import daily, rulesets
from backend.modules.claims import demands, small_claim_cases, small_claim_journal, small_claims
from backend.modules.customers.privacy import inventory
from backend.modules.oversight import journal as oversight
from backend.modules.oversight import register

ACTOR, NAME = small_claims.ACTOR, "Erika Beispiel"


class RuleTests(unittest.TestCase):
    def test_every_invented_case_has_the_expected_result(self):
        for item in small_claim_cases.CASES:
            with self.subTest(item.id):
                result = small_claims.assess(item.case)
                self.assertEqual(result.granted, item.reason is None, result.reasons)
                if item.reason:
                    self.assertIn(item.reason, {reason["code"] for reason in result.reasons})
        report = small_claim_cases.report()
        self.assertEqual((report["false_grants"], report["missed"], report["referred"]), ([], [], []))

    def test_rule_only_grants_or_refers(self):
        self.assertEqual({small_claims.assess(item.case).outcome for item in small_claim_cases.CASES}, {"grant", "person"})

    def test_rule_and_database_know_the_same_actor_and_limits(self):
        self.assertEqual(migration.ACTOR, ACTOR)
        self.assertEqual((migration.CLAIM_CENTS, migration.DAILY_CENTS), (small_claims.RULES.claim_limit * 100, small_claims.RULES.daily_limit * 100))

    def test_invalid_rules_are_refused(self):
        for change in ({"version": ""}, {"kinds": ()}, {"claim_limit": Decimal(0)}, {"daily_limit": Decimal(1)}, {"unconfirmed_days": 400}):
            with self.subTest(change), self.assertRaises(ValueError):
                replace(small_claims.RULES, **change)

    def test_invoice_key_ignores_spelling(self):
        self.assertEqual(demands.invoice_key("R-2026/17", "Glas GmbH"), demands.invoice_key("r 2026 17", "GLAS gmbh"))
        self.assertNotEqual(demands.invoice_key("R-1", "Glas GmbH"), demands.invoice_key("R-2", "Glas GmbH"))


class SmallClaimCase(DialogueCase):
    def release(self):
        release(register.SMALL_CLAIMS, small_claims.RULES.version)

    def ready(self, facts=VASE, **more):
        """Versicherter Schaden mit abgeschlossenem Dialog und Beleg."""
        claim = self.answer(self.claim(claimant=NAME, **more), facts)
        return self.with_file(claim)

    def another(self, text="Noch ein Testfall", data=None):
        """Weiterer Schaden desselben Kunden am selben Tag."""
        claim = store.report_claim(self.policy_id, {"occurred_on": str(today()), "description": text, "items": [
            {"damage_kind": "property_damage", "description": "Teil", "claimant": NAME}]}, "anna")
        return self.with_file(self.answer(claim, VASE), data)

    def with_file(self, claim, data=None, name="beleg.jpg"):
        self.file = store.attach_to_claim(claim["id"], name, data or JPEG, "kunde", customer_id=self.customer_id)
        return store.claim_details(claim["id"])

    def values(self, claim, amount="180.00", item=None, **more):
        shown = store.claim_details(claim["id"], customer_id=self.customer_id)["demand"]  # Nur was der Kunde sieht
        entry = {"position": 1, "assessment_id": shown["assessments"][1], "amount": amount, "invoice_number": "R-17", "issuer": "Glaserei Muster",
                 "attachment_id": self.file["id"], **(item or {})}
        return {"items": [entry], "recipient": "claimant", "recipient_name": NAME, "course_confirmed": True, "liability": "accepted", "child": "no",
                "notice_version": demands.NOTICE_VERSION, **more}

    def confirm_demand(self, claim, *args, **more):
        store.confirm_claim_demand(claim["id"], self.values(claim, *args, **more), "kunde", customer_id=self.customer_id)
        return store.claim_details(claim["id"])

    def codes(self, claim):
        return {reason["code"] for reason in store.claim_details(claim["id"])["small_claim"]["check"]["reasons"]}

    def checks(self):
        return [(row["stage"], row["outcome"]) for row in self.rows("SELECT * FROM claim_rule_checks ORDER BY id")]

    def decide(self, claim, outcome="full", amount="180.00"):
        store.start_claim_review(claim["id"], "anna")
        entry = {"position": 1, "assessment_id": claim["items"][0]["assessment_id"], "outcome": outcome, "reason": "Geprüft"}
        return reasons.decide_claim(claim["id"], [entry | ({"amount": amount} if amount else {})], "anna")


class DemandTests(SmallClaimCase):
    def test_demand_is_stored_and_the_latest_counts(self):
        claim = self.ready()
        own = store.claim_details(claim["id"], customer_id=self.customer_id)["demand"]
        self.assertEqual((own["available"], own["current"], own["notice"]["version"]), (True, None, demands.NOTICE_VERSION))
        self.confirm_demand(claim)
        self.confirm_demand(claim, "90.00")
        own = store.claim_details(claim["id"], customer_id=self.customer_id)["demand"]
        self.assertEqual((own["current"]["items"][0]["amount"], own["outdated"]), ("90.00", False))
        self.assertEqual([row["amount"] for row in self.rows("SELECT * FROM claim_demand_items ORDER BY id")], ["180.00", "90.00"])
        self.assertEqual(self.checks(), [("comparison", "grant"), ("comparison", "person")])

    def test_wrong_input_stores_nothing(self):
        claim = self.ready()
        foreign = self.file["id"]
        other = self.another(data=png())
        cases = ({"course_confirmed": False}, {"course_confirmed": 1}, {"liability": "x"}, {"liability": None}, {"child": []}, {"notice_version": "alt"}, {"items": []}, {"items": "x"},
                 {"recipient": "jemand"}, {"recipient_name": None}, {"recipient": "customer"}, {"extra": 1}, {"item": {"amount": "0"}}, {"item": {"amount": "-5"}},
                 {"item": {"invoice_number": "--"}}, {"item": {"issuer": ""}}, {"item": {"attachment_id": foreign}}, {"item": {"attachment_id": "unbekannt"}}, {"item": {"assessment_id": 999}},
                 {"item": {"position": 2}}, {"item": {"position": True}})
        for case in cases:
            with self.subTest(case), self.assertRaises(ValueError):
                self.confirm_demand(other, **case)
        self.assertEqual(self.rows("SELECT * FROM claim_demands"), [])
        self.assertTrue(claim)

    def test_question_appears_only_when_it_can_help(self):
        open_claim = store.claim_details(self.claim(claimant=NAME)["id"], customer_id=self.customer_id)
        self.assertFalse(open_claim["demand"]["available"])
        claim = self.answer(open_claim, VASE)
        self.assertTrue(store.claim_details(claim["id"], customer_id=self.customer_id)["demand"]["available"])
        claim = self.decide(self.with_file(claim))
        self.assertFalse(store.claim_details(claim["id"], customer_id=self.customer_id)["demand"]["available"])
        with self.assertRaisesRegex(ValueError, "keine Bestätigung nötig"):
            self.confirm_demand(claim)

    def test_a_failing_rule_does_not_lose_the_answer(self):
        claim = self.ready()
        with patch.object(small_claim_store, "examine", side_effect=RuntimeError):
            self.confirm_demand(claim)
        self.assertEqual((len(self.rows("SELECT * FROM claim_demands")), self.checks()), (1, []))
        result = daily.run_small_claims()
        self.assertEqual((result["checked"], result["failed"], self.checks()), (2, 0, [("comparison", "grant")]))  # Suche und Regel


class TrialTests(SmallClaimCase):
    def test_new_store_starts_with_the_trial(self):
        with closing(store.open_store()) as db:
            self.assertEqual(oversight.standing(db, register.SMALL_CLAIMS, small_claims.RULES.version), "unreleased")
        self.assertEqual(self.stopped(), [])  # Kein Dauerfall im Arbeitskorb

    def test_trial_changes_nothing_and_stays_hidden_until_the_decision(self):
        claim = self.confirm_demand(self.ready())
        self.assertEqual((claim["status"], claim["items"][0]["decision"], claim["small_claim"]["hidden"], claim["small_claim"]["check"]), ("reported", None, True, None))
        claim = self.decide(claim)
        self.assertEqual((claim["small_claim"]["hidden"], claim["small_claim"]["check"]["outcome"]), (False, "grant"))
        self.assertEqual([item["verdict"] for item in self.comparisons()], ["same"])

    def comparisons(self):
        with closing(store.open_store()) as db:
            return small_claim_journal.comparisons(db)

    def test_false_grant_blocks_the_release(self):
        self.decide(self.confirm_demand(self.ready()), "partial", "100.00")
        self.assertEqual([item["verdict"] for item in self.comparisons()], ["false_grant"])
        with self.assertRaisesRegex(ValueError, "nicht freigegeben werden"):
            self.by_person()
        deviation = next(item for item in oversight_store.overview(rulesets.current())["deviations"] if item["code"] == "small-claims")
        self.assertEqual((deviation["decided"], deviation["deviating"]), (1, 1))

    def by_person(self, opinions=("G1", "B16", "B17", "B18", "N10")):
        return oversight_store.release_rules(register.SMALL_CLAIMS, small_claims.RULES.version, "Testbestand ohne falsche Zusage", "Folgen geprüft", "lena", True, rulesets.current(), set(opinions))

    def test_rejection_and_higher_amount(self):
        self.decide(self.confirm_demand(self.ready()), "rejected", None)
        self.assertEqual([item["verdict"] for item in self.comparisons()], ["false_grant"])

    def test_higher_amount_is_no_false_grant(self):
        self.decide(self.confirm_demand(self.ready()), "full", "200.00")
        self.assertEqual([item["verdict"] for item in self.comparisons()], ["more"])
        self.by_person()

    def test_new_information_makes_the_cases_incomparable(self):
        claim = self.confirm_demand(self.ready())
        store.supplement_claim(claim["id"], "Die Vase war schon gesprungen.", "kunde", customer_id=self.customer_id)
        self.decide(store.claim_details(claim["id"]), "partial", "100.00")
        self.assertEqual(self.comparisons(), [])

    def test_release_needs_opinions_and_case_set(self):
        with self.assertRaisesRegex(ValueError, "Gutachten"):
            self.by_person(opinions=("G1",))
        with patch.object(small_claim_cases, "report", return_value={**small_claim_cases.report(), "false_grants": ["x"]}), self.assertRaisesRegex(ValueError, "Testbestand"):
            self.by_person()
        self.assertEqual(self.by_person()["state"], "running")

    def test_paused_rule_keeps_calculating(self):
        self.release()
        pause(register.SMALL_CLAIMS)
        claim = self.confirm_demand(self.ready())
        self.assertEqual((claim["status"], self.checks()), ("reported", [("comparison", "grant")]))
        self.assertIsNotNone(daily.run_small_claims()["run_id"])
        self.assertIn(register.SMALL_CLAIMS, self.stopped())

    def stopped(self):
        return [case["key"] for case in worklist_store.overview()["cases"] if case["kind"] == "oversight"]


class GrantTests(SmallClaimCase):
    def setUp(self):
        super().setUp()
        self.release()

    def test_clear_claim_is_granted_paid_and_explained(self):
        claim = self.confirm_demand(self.ready())
        item, = claim["items"]
        self.assertEqual((claim["status"], item["decision"]["outcome"], item["decision"]["amount"], item["paid"], item["reserve"]["amount"]), ("closed", "full", "180.00", "180.00", "0.00"))
        self.assertEqual({row["recorded_by"] for table in ("claim_reviews", "claim_decisions", "claim_payments", "claim_payment_decisions") for row in self.rows(f"SELECT * FROM {table}")}, {ACTOR})
        letters = " ".join(row["content"] for row in self.rows("SELECT * FROM documents WHERE kind = 'claim'"))
        self.assertIn("feste Regel", letters)
        self.assertNotIn("interne Freigabe", letters)
        rule, = self.rows("SELECT * FROM rule_decisions")
        self.assertEqual((rule["process"], rule["outcome"], rule["ruleset"]), (register.SMALL_CLAIMS, "granted", small_claims.RULES.version))
        order, = self.rows("SELECT * FROM payment_orders")
        self.assertEqual(order["recipient"], NAME)
        self.assertEqual(self.checks(), [("decision", "grant")])
        self.assertEqual(daily.run_small_claims()["checked"], 0)

    def test_reasons_lead_to_a_person(self):
        claim = self.confirm_demand(self.ready(), "500.01", child="unknown")
        self.assertEqual((claim["status"], self.codes(claim)), ("reported", {"claim_limit", "child"}))
        self.assertEqual(self.rows("SELECT * FROM claim_decisions"), [])
        case = next(item for item in worklist_store.overview()["cases"] if item["kind"] == "claim")
        self.assertIn("500.01 EUR", str(case))

    def test_new_information_outdates_the_confirmation(self):
        claim = self.ready()
        with patch.object(small_claim_store, "examine"):
            self.confirm_demand(claim)
        store.supplement_claim(claim["id"], "Noch etwas", "kunde", customer_id=self.customer_id)
        daily.run_small_claims()
        self.assertEqual(self.codes(claim), {"new_information"})
        self.assertTrue(store.claim_details(claim["id"], customer_id=self.customer_id)["demand"]["outdated"])

    def test_person_at_work_is_not_disturbed(self):
        claim = self.ready()
        store.start_claim_review(claim["id"], "anna")
        claim = self.confirm_demand(claim)
        self.assertEqual((claim["reviewer"], self.codes(claim)), ("anna", {"person_active"}))

    def test_daily_limit_counts_all_grants(self):
        with patch.object(small_claim_journal, "granted_on", return_value=Decimal("4900")):
            claim = self.confirm_demand(self.ready())
        self.assertEqual(self.codes(claim), {"daily_limit"})

    def test_hit_on_the_sanctions_list_stops_everything(self):
        claim = self.ready()
        with patch.object(sanctions_store, "ensure_current", side_effect=sanctions_store.Held("Treffer")):
            claim = self.confirm_demand(claim)
        self.assertEqual((claim["status"], self.codes(claim), self.rows("SELECT * FROM claim_decisions")), ("reported", {"payment_held"}, []))
        daily.run_small_claims()  # Am selben Tag ohne Störung
        self.assertEqual(store.claim_details(claim["id"])["status"], "closed")

    def test_failure_rolls_everything_back(self):
        claim = self.ready()
        with patch("backend.modules.documents.service.create_claim_payment_document", side_effect=RuntimeError):
            claim = self.confirm_demand(claim)
        self.assertEqual((claim["status"], self.checks(), self.rows("SELECT * FROM claim_reviews")), ("reported", [], []))

    def test_sample_and_figures_include_the_rule(self):
        self.confirm_demand(self.ready())
        oversight_store.supervise()
        data = oversight_store.overview(rulesets.current())
        self.assertEqual([sample["decision"] for sample in data["samples"] if sample["process"] == register.SMALL_CLAIMS], ["Zugesagt"])
        process = next(item for item in data["processes"] if item["code"] == register.SMALL_CLAIMS)
        self.assertEqual((process["figures"]["cases"], process["figures"]["without_person"], process["evidence"]["blocked"]), (1, 100.0, None))


class DatabaseTests(SmallClaimCase):
    def test_rule_can_not_act_without_a_stored_grant(self):
        claim = self.confirm_demand(self.ready())
        store.start_claim_review(claim["id"], "anna")
        decision = ("INSERT INTO claim_decisions (assessment_id, outcome, reason, amount, advance, recorded_by, recorded_at, effective_at) "
                    "VALUES (?, ?, 'x', '180.00', 0, ?, '2026-01-01T00:00:00+00:00', ?)")
        for outcome in ("full", "partial"):
            with self.subTest(outcome), self.assertRaisesRegex(sqlite3.IntegrityError, "only grants"):
                self.execute(decision, claim["items"][0]["assessment_id"], outcome, ACTOR, str(today()))

    def test_limits_hold_without_the_rule(self):
        """Selbst eine fehlerhafte Regel zahlt nicht über die Grenzen."""
        self.release()
        claim = self.ready()
        with patch.object(small_claims, "_limit_reasons", return_value=()):
            claim = self.confirm_demand(claim, "500.01")
        self.assertEqual((claim["status"], self.rows("SELECT * FROM claim_payments")), ("reported", []))

    def test_second_person_is_still_needed_otherwise(self):
        claim = self.decide(self.ready())
        claim = store.propose_claim_payment(claim["id"], 1, claim["items"][0]["decision_id"], "claimant", "bernd", NAME)
        payment = claim["items"][0]["payments"][-1]["id"]
        for actor in ("anna", "bernd", ACTOR):
            with self.subTest(actor), self.assertRaises((ValueError, sqlite3.IntegrityError)):
                store.approve_claim_payment(claim["id"], str(payment), actor)

    def test_records_are_final(self):
        self.confirm_demand(self.ready())
        for sql in ("UPDATE claim_demands SET child = 'yes'", "DELETE FROM claim_demands", "UPDATE claim_demand_items SET amount = '1'", "DELETE FROM claim_rule_checks",
                    "UPDATE claim_rule_checks SET outcome = 'person'"):
            with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                self.execute(sql)


class HintTests(SmallClaimCase):
    def pair(self):
        first = self.confirm_demand(self.ready())
        return first, self.confirm_demand(self.another())

    def test_matching_facts_lead_to_a_person_not_to_a_rejection(self):
        self.release()
        first, second = self.pair()
        self.assertEqual((first["status"], second["status"]), ("closed", "reported"))
        self.assertEqual({hint["kind"] for hint in second["small_claim"]["hints"]}, set(small_claims.HINTS))
        self.assertEqual(self.codes(second), set(small_claims.HINTS))
        own = store.claim_details(second["id"], customer_id=self.customer_id)
        self.assertNotIn(first["number"], str(own))
        self.assertNotIn("hints", str(own))

    def test_only_the_reviewing_person_closes_a_hint(self):
        _, second = self.pair()
        hint = second["small_claim"]["hints"][0]["id"]
        with self.assertRaisesRegex(ValueError, "selbst in Prüfung"):
            store.review_claim_hint(second["id"], hint, "dismissed", "Gleicher Umzug", "anna")
        store.start_claim_review(second["id"], "anna")
        for outcome, reason in (("x", "y"), ([], "y"), ("dismissed", " ")):
            with self.subTest(outcome), self.assertRaises(ValueError):
                store.review_claim_hint(second["id"], hint, outcome, reason, "anna")
        claim = store.review_claim_hint(second["id"], hint, "dismissed", "Gleicher Umzug", "anna")
        self.assertEqual(claim["small_claim"]["hints"][0]["outcome_label"], "Harmlos")
        for number in (hint, 999):
            with self.subTest(number), self.assertRaises(ValueError):
                store.review_claim_hint(second["id"], number, "confirmed", "Noch einmal", "anna")
        harmless = next(item for item in oversight_store.overview(rulesets.current())["deviations"] if item["code"] == f"claim-hint-{claim['small_claim']['hints'][0]['kind']}")
        self.assertEqual((harmless["decided"], harmless["deviating"]), (1, 1))

    def test_hints_are_deleted_after_their_time(self):
        _, second = self.pair()
        store.start_claim_review(second["id"], "anna")
        hints = second["small_claim"]["hints"]
        store.review_claim_hint(second["id"], hints[0]["id"], "confirmed", "Trifft zu", "anna", "Der Kunde hat keine Erklärung")
        store.review_claim_hint(second["id"], hints[1]["id"], "dismissed", "Harmlos", "anna")
        for days, left in ((180, 3), (181, 1), (365, 1), (366, 0)):
            with self.subTest(days), patch.object(store.clock, "today", return_value=ahead(days)):
                small_claim_store.forget_hints()
                self.assertEqual(len(self.rows("SELECT * FROM claim_hints")), left)
        self.assertEqual(self.rows("SELECT * FROM claim_hint_reviews"), [])

    def test_disclosure_hides_hints_and_erasure_leaves_no_personal_text(self):
        first, second = self.pair()
        store.start_claim_review(second["id"], "anna")
        hint = next(row for row in self.rows("SELECT * FROM claim_hints") if row["claim_id"] == second["id"])
        store.review_claim_hint(second["id"], hint["id"], "dismissed", "Zeugin Zoe", "anna")
        disclosed = store.disclose(self.customer_id, "Anfrage", "tester")
        text = str(disclosed)
        self.assertIn("Bestätigte Forderungen zu Schäden", text)
        self.assertIn("R-17", text)  # Eigene Angaben des Kunden
        for hidden in ("Auffälligkeiten", "same_invoice", "Zoe"):
            self.assertNotIn(hidden, text)
        with closing(store.open_store()) as db, db:
            inventory.erase(db, inventory.subject(db, [self.customer_id], self.policy_id), ("contract",))
        left = str([self.rows(f"SELECT * FROM {table}") for table in migration.TABLES])
        for erased in (NAME, "R-17", "Glaserei", demands.invoice_key("R-17", "Glaserei Muster"), "Zoe"):
            self.assertNotIn(erased, left)
        self.assertIn("180.00", left)


if __name__ == "__main__":
    unittest.main()
