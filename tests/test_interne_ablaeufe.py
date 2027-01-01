"""Schritt 54: Testarten für Experimente, Übernahme erkannter Tarife, Konten aus der Personaldatei und neu gerechnete Leistungsideen. Alle Angaben sind erfunden."""
import os
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

from api_client import USERS, request
from test_experimente import BUTTON, LEGAL, MAIL, ExperimentCase
from test_produktentwicklung import WEAR
from test_tarifvorschlaege import B, SuggestionCase, page
from backend.auth import service as auth
from backend.database import analysis_store, experiment_store, market_store, oversight_store, personnel_store
from backend.jobs import daily, rulesets
from backend.modules.access import personnel
from backend.modules.experiments import register
from backend.modules.market import tariff_rules

ADMIN = {"username": "admin", "roles": ["admin"], "customer_id": None}

KIND = {"title": "Reihenfolge im Postfach", "elements": [MAIL], "max_days": 60, "metrics": ["interaction", "customer_message"], "abort_points": 10,
        "stop_rule": "Abschalten bei Beschwerden.", **LEGAL}


class KindTests(ExperimentCase):
    def kind(self, **changes):
        if experiment_store.overview()["catalogue"]["released"] is None:
            experiment_store.release_elements("berta")
        return experiment_store.add_kind({**KIND, **changes}, "berta", True)

    def approved(self):
        number = self.kind()
        experiment_store.approve_kind(number, {"reason": "Sinnvoll."}, "anna", False)
        return number

    def test_one_approval_starts_nothing(self):
        self.kind()
        number = self.add()
        self.assertEqual(experiment_store.start_within_kinds(), (0, 0, 0))
        self.assertEqual(self.state(number)["state"], "draft")

    def test_the_same_person_does_not_approve_twice(self):
        number = self.kind()
        with self.assertRaisesRegex(ValueError, "andere Person"):
            experiment_store.approve_kind(number, LEGAL, "berta", True)

    def test_rights_elements_never_belong_to_a_kind(self):
        with self.assertRaisesRegex(ValueError, "zwei Freigaben"):
            self.kind(elements=[BUTTON])

    def test_a_fitting_draft_starts_and_others_wait(self):
        self.approved()
        longer = self.add(days=90)
        other_stop = self.add(stop_rule="Nie.")
        fitting = self.add()
        self.assertEqual(experiment_store.start_within_kinds()[1], 1)
        self.assertEqual([self.state(item)["state"] for item in (longer, other_stop, fitting)], ["draft", "draft", "running"])
        start = self.state(fitting)["log"][-1]
        self.assertEqual((start["actor"], start["reason"]), ("Testregel", "Testart Nr. 1"))

    def test_revocation_stops_running_experiments(self):
        kind = self.approved()
        number = self.add()
        experiment_store.start_within_kinds()
        experiment_store.revoke_kind(kind, "Bedenken.", "anna")
        self.assertEqual(self.state(number)["state"], "shut_down")
        self.add()
        self.assertEqual(experiment_store.start_within_kinds(), (0, 0, 0))

    def test_the_abort_rule_shuts_a_harmful_variant_down(self):
        self.approved()
        number = self.add()
        experiment_store.start_within_kinds()
        with patch.object(register, "harmful", return_value="first"):
            self.assertEqual(experiment_store.abort_harmful(), (1, 1, 0))
        self.assertEqual(self.state(number)["state"], "shut_down")

    def test_abort_rule_needs_enough_customers_and_a_clear_difference(self):
        self.assertIsNone(register.harmful({"standard": (99, 0), "first": (99, 99)}, "standard", 10))
        self.assertIsNone(register.harmful({"standard": (100, 5), "first": (100, 15)}, "standard", 10))
        self.assertEqual(register.harmful({"standard": (100, 5), "first": (100, 16)}, "standard", 10), "first")

    def test_the_daily_job_starts_experiments(self):
        self.approved()
        number = self.add()
        self.assertEqual(daily.run_experiment_starts()["created"], 1)
        self.assertEqual(self.state(number)["state"], "running")

    def test_routes_and_roles(self):
        experiment_store.release_elements("berta")
        answer = request("/api/internal/experiments/kinds", KIND, USERS["internal"])
        self.assertEqual(answer.status, 200, answer.json())
        self.assertEqual(answer.json()["kinds"][0]["state"], "draft")
        self.assertIn(request("/api/internal/experiments/kinds", KIND, USERS["customer"]).status, (401, 403))


ONE = replace(tariff_rules.ADOPTION, reviewed=1, sample_every=1000)


class AdoptionTests(SuggestionCase):
    def review(self, item, **data):
        return market_store.decide_tariff(item["id"], data or {"decision": "new", "name": item["name"], "entry": "a1"}, "anna")

    def test_nothing_happens_before_enough_suggestions_were_checked(self):
        self.prepared()
        self.assertEqual(market_store.adopt_tariffs(), (0, 0, 0))
        self.assertEqual(len(market_store.tariff_suggestions()["open"]), 2)

    def test_clear_suggestions_are_taken_and_marked(self):
        first, _ = self.prepared()
        self.review(first)
        self.fetch(content=page(Basis=("nein", "ja", "auf Anfrage"), Komfort=("ja", "ja", "ja"), Premium=("ja", "ja", "ja")))
        with patch.object(tariff_rules, "ADOPTION", ONE):
            self.assertEqual(daily.run_tariff_adoption()["created"], 2)  # Nur Alpha AG meldet die Sparte, also ist der Anbieter eindeutig
        found = market_store.tariff_suggestions()
        self.assertEqual({item["name"] for item in found["automatic"]}, {"Komfort", "Premium"})
        self.assertEqual((found["open"], found["quality"]["reviewed"]), ([], 1))

    def test_two_possible_providers_stay_with_a_person(self):
        first, _ = self.prepared()
        self.review(first)
        self.approve(self.sources()["b.example"])
        self.fetch(B, page(Solo=("ja", "ja", "ja"), Duo=("nein", "ja", "ja")))
        with patch.object(tariff_rules, "ADOPTION", ONE):
            market_store.adopt_tariffs()
        self.assertEqual([item["name"] for item in market_store.tariff_suggestions()["open"]], ["Solo", "Duo"])

    def test_errors_stop_the_adoption(self):
        first, second = self.prepared()
        self.review(first, decision="reject", reason="Kein Tarif")
        with patch.object(tariff_rules, "ADOPTION", ONE):
            self.assertFalse(market_store.tariff_suggestions()["quality"]["active"])
            self.assertEqual(market_store.adopt_tariffs(), (0, 0, 0))

    def test_a_corrected_name_counts_as_error(self):
        first, _ = self.prepared()
        self.review(first, decision="new", name="Anders", entry="a1")
        self.assertEqual(market_store.tariff_suggestions()["quality"]["errors"], 1)


class PersonnelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        environment = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        environment.start()
        self.addCleanup(environment.stop)

    def person(self, username="nora.neu", **more):
        return {"staff_number": "P-1", "username": username, "starts_on": "2026-01-01", **more}

    def account(self, username="nora.neu"):
        return next((user for user in auth.list_users() if user["username"] == username), None)

    def test_account_with_the_base_role_only_and_disabled_on_the_day_of_leaving(self):
        personnel_store.import_file([self.person(left_on="2027-03-01")], "admin")
        self.assertEqual(personnel_store.apply("2026-12-31"), (1, 1, 0))
        user = self.account()
        self.assertEqual((user["roles"], bool(user["disabled_at"]), bool(user["must_change_password"])), ("internal", False, True))
        self.assertEqual(personnel_store.apply("2027-02-28"), (1, 0, 0))
        self.assertEqual(personnel_store.apply("2027-03-01"), (1, 1, 0))
        self.assertTrue(self.account()["disabled_at"])
        self.assertEqual({event["actor"] for event in auth.account_history()}, {personnel.ACTOR})

    def test_no_account_before_the_first_day(self):
        personnel_store.import_file([self.person(starts_on="2027-05-01")], "admin")
        self.assertEqual(personnel_store.apply("2027-04-30"), (1, 0, 0))
        self.assertIsNone(self.account())

    def test_customer_accounts_and_the_last_admin_are_never_touched(self):
        auth.create_user("kunde.eins", "x" * 20, ["customer"], "c-1")
        auth.create_user("chef", "y" * 20, ["admin", "internal"])
        personnel_store.import_file([self.person("kunde.eins", left_on="2026-01-02"), {**self.person("chef", left_on="2026-01-02"), "staff_number": "P-2"}], "admin")
        self.assertEqual(personnel_store.apply("2027-01-01"), (2, 0, 2))
        self.assertFalse(self.account("kunde.eins")["disabled_at"])
        self.assertFalse(self.account("chef")["disabled_at"])

    def test_files_are_checked_completely_and_history_is_kept(self):
        for wrong in ([], "x", [self.person(username="Ab")], [self.person(), self.person()], [self.person(starts_on="morgen")], [self.person(roles=["admin"])]):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                personnel_store.import_file(wrong, "admin")
        self.assertEqual(personnel_store.import_file([self.person()], "admin"), 1)
        self.assertEqual(personnel_store.import_file([self.person()], "admin"), 0)
        self.assertEqual(personnel_store.import_file([self.person(left_on="2027-02-01")], "admin"), 1)

    def test_a_paused_process_changes_nothing(self):
        personnel_store.import_file([self.person()], "admin")
        oversight_store.switch("staff-accounts", "paused", "Prüfung", "lena", True, rulesets.current())
        daily.run_staff_accounts("2027-01-01")
        self.assertIsNone(self.account())

    def test_routes_are_for_admins(self):
        self.assertEqual(request("/api/admin/personnel", {"people": [self.person()]}, ADMIN).status, 200)
        self.assertEqual(len(request("/api/admin/personnel", user=ADMIN).json()["people"]), 1)
        self.assertIn(request("/api/admin/personnel", user=USERS["internal"]).status, (401, 403))


class IdeaTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        environment = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        environment.start()
        self.addCleanup(environment.stop)

    def test_ideas_are_calculated_once_per_state(self):
        self.assertEqual(analysis_store.recalculate(), (0, 0, 0))
        analysis_store.add_claims({"contracts": 100, "years": 1, "seed": 1}, "anna")
        analysis_store.add_idea(WEAR, "anna")
        self.assertEqual(analysis_store.recalculate(), (1, 1, 0))
        self.assertEqual(analysis_store.recalculate(), (1, 0, 0))
        analysis_store.add_claims({"contracts": 100, "years": 1, "seed": 2}, "anna")
        self.assertEqual(analysis_store.recalculate(), (1, 1, 0))
        self.assertEqual({item["recorded_by"] for item in analysis_store.overview()["simulations"]}, {analysis_store.RULE_ACTOR})
