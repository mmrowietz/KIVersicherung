"""Messung und Freigabe je Anwendung (E56, E65): Schwellen, Grundlage, Fortsetzung, Rollen und Wirkung. Alle Modelle sind nachgestellt."""
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from api_client import USERS, request
from model_server import LABEL, FakeModel, assign, measured, serve
from test_ki_agent import AgentCase, finding, solve
from test_ki_benchmark import CLAUDE, MISTRAL, providers
from test_modelle_pruefen import LEGAL, RunCase
from backend.database import ai_store, clock, cross_test_store, measurement_store
from backend.jobs import case_sets, cross_test, legal_agent, measurements
from backend.jobs.models import external, own_server
from backend.modules.ai import measurement, register
from backend.modules.ai.contract import ModelUnavailable

NOW = "2026-12-31T10:00:00+00:00"
REVIEW, READING = "legal-review", "legal-interpretation"
RELEASES, START = "/api/internal/legal/ai-releases", "/api/technical/ai-measurements"


def rows(total, wrong=0, unusable=0, careful_wrong=0, invented=0):
    made = [{"case_id": str(number), "expected": "a", "careful": False, "unchecked": number % 2 == 0, "result": "a", "attempts": 1, "invented": 0} for number in range(total)]
    for row in made[:wrong]:
        row["result"] = "b"
    for row in made[wrong:wrong + unusable]:
        row["result"] = None
    for row in made[-careful_wrong:] if careful_wrong else ():
        row |= {"careful": True, "result": "b"}
    made[-1]["invented"] = invented
    return made


class RuleTests(unittest.TestCase):
    def test_thresholds_are_exact(self):
        for name, changes, passed in (("alles richtig", {}, True), ("genau 95 %", {"wrong": 10}, True), ("knapp darunter", {"wrong": 11}, False), ("genau 99 % verwertbar", {"unusable": 2}, True),
                                      ("weniger verwertbar", {"unusable": 3}, False), ("heikler Fall falsch", {"careful_wrong": 1}, False), ("eine erfundene Angabe", {"invented": 1}, False)):
            with self.subTest(name):
                self.assertEqual(measurement.judge(rows(200, **changes))[0], passed)
        self.assertFalse(measurement.judge([])[0])

    def test_rounding_never_helps(self):
        passed, figures = measurement.judge(rows(100_000, wrong=5_001))
        self.assertEqual((passed, figures["correct"]), (False, 0.95))

    def test_a_release_ends_with_its_basis_or_a_failure(self):
        basis = measurement.Basis("r1", "c1")
        decision = {"outcome": "released", "ruleset": "r1", "cases": "c1", "rules": measurement.RULES}
        self.assertEqual([measurement.release_state(*values) for values in ((None, basis, False), (decision, basis, False), (decision, basis, True), (decision | {"outcome": "revoked"}, basis, False))],
                         ["none", "released", "outdated", "revoked"])
        for change in ({"ruleset": "r2"}, {"cases": "c2"}, {"rules": "x"}):
            self.assertEqual(measurement.release_state(decision | change, basis, False), "outdated")


class FreigabeCase(AgentCase):
    LAWYER = LEGAL[0]
    LEADER = {"username": "lena", "roles": ["internal", "management"], "customer_id": None}

    def own(self):
        return own_server.configured()

    def measure(self, reply=solve, application=REVIEW):
        self.model.reply = reply
        return measurements.measure(application, self.own(), actor="tina")

    def state(self, application=REVIEW, key=("rented", LABEL)):
        return measurement_store.releases(application, case_sets.basis(application)).get(key, {"id": "none"})["id"]

    def newest(self, application=REVIEW):
        return measurement_store.measurements(application, case_sets.basis(application))[0]

    def settle(self, outcome="released", user=None, **changes):
        body = {"application": REVIEW, "path": "rented", "model": LABEL, "outcome": outcome, "measurement": self.newest()["id"], "reason": "Geprüft"} | changes
        return request(RELEASES, body, user or self.LAWYER)


class MeasurementTests(FreigabeCase):
    def test_each_application_is_measured_and_released_on_its_own(self):
        self.assertTrue(self.measure()[0])
        self.assertEqual(self.settle().status, 200)
        self.assertEqual((self.state(), self.state(READING)), ("released", "none"))
        self.assertEqual([legal_agent.status(task)["ready"] for task in ("review", "interpretation")], [True, False])

    def test_an_invented_source_counts_even_when_corrected(self):
        def reply(body):
            answer = solve(body)
            if len(body["messages"]) == 2 and answer["provisions"]:
                return answer | {"provisions": [answer["provisions"][0] | {"quote": "Diese Stelle steht in keiner Unterlage."}]}
            return answer
        passed, figures = self.measure(reply)
        self.assertEqual((passed, figures["correct"], figures["invented"] > 0), (False, 1.0, True))
        self.assertEqual(self.settle().status, 400)

    def test_an_interrupted_measurement_goes_on_and_keeps_its_answers(self):
        def reply(body):
            if len(self.model.requests) == 5:
                self.model.status = 503
            return solve(body)
        self.assertRaises(ModelUnavailable, self.measure, reply)
        first = self.newest()
        self.assertEqual((first["result"], first["answered"]), ("interrupted", 5))
        self.assertEqual(self.settle().status, 400)
        self.model.status, before = 200, len(self.model.requests)
        self.assertTrue(self.measure()[0])
        last = self.newest()
        self.assertEqual((last["id"], last["result"], len(self.model.requests) - before), (first["id"], "passed", last["planned"] - 5))

    def test_changed_rules_need_a_new_measurement(self):
        self.measure()
        self.settle()
        for target, name in ((measurements.case_sets.agent, "RULESET"), (measurements.case_sets.model_cases, "VERSION")):
            with self.subTest(name), patch.object(target, name, "neu"):
                self.assertEqual((self.state(), legal_agent.status("review")["ready"]), ("outdated", False))
        self.assertEqual(self.state(), "released")
        with patch.dict("os.environ", {"KIV_MODEL_VERSION": "Q8"}):
            self.assertFalse(legal_agent.status("review")["ready"])
        with patch.dict("os.environ", {"KIV_MODEL_LOCATION": "own"}):  # Derselbe Name auf einem anderen Weg ist ein anderes Modell.
            self.assertEqual(self.state(key=("own", LABEL)), "none")

    def test_a_failed_measurement_ends_the_release_and_a_good_one_does_not_restore_it(self):
        self.measure()
        self.settle()
        self.assertFalse(self.measure(lambda body: {})[0])
        self.assertEqual(self.state(), "outdated")
        self.assertTrue(self.measure()[0])
        self.assertEqual(self.state(), "outdated")
        self.assertIn("neu entscheiden", legal_agent.status("review")["hint"])
        shown = next(item for item in measurements.overview()["applications"][0]["models"] if item["model"] == LABEL)
        self.assertEqual((shown["count"], shown["releasable"]), (3, True))  # Die Zahl der Versuche bleibt sichtbar.
        self.assertEqual((self.settle().status, self.state()), (200, "released"))

    def test_a_second_measurement_cannot_start_meanwhile(self):
        with measurements.alone(measurements.LOCK):
            self.assertRaisesRegex(ValueError, "läuft schon", self.measure)
            self.assertIn("läuft schon", request(START, {"application": REVIEW, "path": "rented", "model": LABEL, "max_cost": 0}, USERS["technical"]).json()["error"])
        self.assertEqual(measurements.overview()["applications"][0]["former"], 0)


class DecisionTests(FreigabeCase):
    def test_only_legal_releases_and_only_technical_measures(self):
        self.measure()
        self.assertEqual([self.settle(user=user).status for user in (USERS["internal"], USERS["technical"])], [403, 403])
        self.assertEqual(request(START, {}, USERS["internal"]).status, 403)
        self.assertEqual((*({item["id"]: item["can_decide"] for item in request(RELEASES, user=user).json()["applications"]} for user in (USERS["internal"], self.LAWYER, self.LEADER)),),
                         tuple({name: register.APPLICATIONS[name].release_role == role for name in case_sets.APPLICATIONS} for role in (None, "legal", "management")))
        self.assertEqual(self.state(), "none")

    def test_a_decision_needs_reason_measurement_and_state(self):
        measured(released=False)
        for changes in ({"reason": " "}, {"measurement": 99}, {"measurement": None}, {"outcome": "vielleicht"}, {"outcome": "revoked"}, {"model": "anderes · 1"}, {"application": "legal-prediction"}, {"path": 3}):
            with self.subTest(changes):
                self.assertIn(self.settle(**changes).status, (400, 404))
        self.assertEqual((self.settle().status, self.settle().status, self.settle("revoked").status, self.state()), (200, 400, 200, "revoked"))

    def test_an_older_measurement_cannot_be_released(self):
        measured(released=False)
        old = self.newest()["id"]
        measured(released=False)
        self.assertIn("neuere Messung", self.settle(measurement=old).json()["error"])

    def test_the_database_refuses_a_release_without_a_passed_measurement(self):
        measured(passed=False)
        with closing(sqlite3.connect(ai_store.ai_path())) as db:
            self.assertRaisesRegex(sqlite3.IntegrityError, "bestandene Messung", db.execute,
                                   "INSERT INTO ai_releases (application, path, model, outcome, measurement_id, reason, actor, recorded_at) VALUES (?, 'rented', ?, 'released', 1, 'x', 'x', 'x')", (REVIEW, LABEL))
            for table in ("ai_measurements", "ai_measurement_answers", "ai_measurement_results"):
                if db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]:
                    self.assertRaises(sqlite3.IntegrityError, db.execute, f"DELETE FROM {table}")

    def test_start_through_the_webapp(self):
        body = {"application": REVIEW, "path": "rented", "model": LABEL, "max_cost": 0}
        for changes in ({"application": "legal-prediction"}, {"model": "fremd"}, {"max_cost": -1}, {"max_cost": True}, {"path": "mistral", "model": MISTRAL.label}):
            with self.subTest(changes):
                self.assertEqual(request(START, body | changes, USERS["technical"]).status, 400)
        self.assertEqual((self.model.requests, measurements.overview()["applications"][0]["models"][0]["count"]), ([], 0))
        self.model.reply = solve
        with patch.object(measurements, "begin", measurements.execute):
            answer = request(START, body, USERS["technical"])
        shown = answer.json()["measurements"]["applications"][0]["models"][0]
        self.assertEqual((answer.status, shown["newest"]["result"], shown["releasable"], shown["state"]["id"]), (200, "passed", True, "none"))


class EffectTests(FreigabeCase):
    def waiting_order(self):
        review = self.small()
        self.order_agent(f"reviews/{review}/agent")
        return review

    def test_revoking_stops_the_running_order_before_the_next_question(self):
        measured()
        review = self.small("Erster.", "Zweiter.")
        self.order_agent(f"reviews/{review}/agent")

        def reply(body):
            measurement_store.revoke(REVIEW, "rented", LABEL, case_sets.basis(REVIEW), "Test", "lena", NOW)
            return finding()
        self.model.reply = reply
        self.assertEqual((legal_agent.run_pending(), len(self.model.requests)), (["interrupted"], 1))
        self.assertEqual((legal_agent.run_pending(), len(self.model.requests)), ([], 1))
        self.assertEqual(self.orders(review)[0]["state"]["id"], "waiting")

    def released_outside(self):
        ai_store.release_path("mistral", "internal", contract="Vertrag", retention="Keine", no_training=True, valid_until="2027-03-31", reason="Test", actor="lena", now=NOW)
        measured(MISTRAL.label, "mistral")
        assign("mistral", MISTRAL.label)

    def test_a_released_external_model_works(self):
        measured()
        review = self.waiting_order()
        with patch.object(ai_store, "business_day", lambda now: "2027-01-02"), providers(lambda body: finding()) as server:
            self.released_outside()
            self.assertEqual((legal_agent.run_pending(), len(server.requests), self.model.requests), (["complete"], 1, []))
        self.assertEqual(self.orders(review)[0]["state"]["id"], "done")
        call = ai_store.calls()[0]
        self.assertEqual((call["path"], call["data_class"], call["cost_usd"] > 0), ("mistral", "internal", True))

    def test_without_a_released_path_nothing_leaves(self):
        measured()
        self.waiting_order()
        with providers(lambda body: finding()) as server:
            measured(MISTRAL.label, "mistral")
            assign("mistral", MISTRAL.label)
            self.assertEqual((legal_agent.run_pending(), server.requests), ([], []))
            self.assertIn("nicht freigegeben", legal_agent.status("review")["hint"])

    def test_an_exhausted_budget_lets_the_order_wait(self):
        measured()
        review = self.waiting_order()
        with patch.object(ai_store, "business_day", lambda now: "2027-01-02"), providers(lambda body: finding()) as server:
            self.released_outside()
            ai_store.set_limit(0.01, "Test", "chefin", NOW)
            for _ in range(7):
                try:
                    legal_agent.run_pending()
                except ModelUnavailable:
                    pass
            order = self.orders(review)[0]
            self.assertEqual((order["state"]["id"], len(order["runs"]), server.requests), ("waiting", 1, []))  # Danach kein weiterer Lauf, der den Auftrag scheitern ließe.
            ai_store.set_limit(25, "Test", "chefin", clock.utc_now())
            self.assertEqual((legal_agent.run_pending(), len(server.requests)), (["complete"], 1))


class AdoptionTests(RunCase):
    def finish(self, wrong=()):
        run, outcome = self.run_models(wrong)
        for person in ("recht-a", "recht-b"):
            for item in cross_test_store.review_cases(person, limit=100)["cases"]:
                cross_test_store.add_verdict(item["id"], item["expected"], "Test", person, NOW, cross_test.generated_cases.answers)
        return run

    def adopt(self, run, adopt=True, user=LEGAL[0], reason="Geeignet"):
        return request(f"/api/internal/legal/test-runs/{run}/adoption", {"adopt": adopt, "reason": reason}, user)

    def test_only_legal_adopts_and_only_judged_runs(self):
        run, _ = self.run_models({3})
        self.assertEqual(self.adopt(run).status, 400)  # Noch sind Fälle zu beurteilen.
        run = self.finish({3})
        self.assertEqual([self.adopt(run, user=user).status for user in (USERS["internal"], USERS["technical"])], [403, 403])
        self.assertEqual([self.adopt(run, reason="").status, self.adopt(run, adopt="ja").status, self.adopt(run, adopt=False).status, self.adopt(99).status], [400, 400, 400, 404])
        self.assertEqual((self.adopt(run).status, self.adopt(run).status), (200, 400))

    def test_adopted_cases_count_but_never_for_their_own_family(self):
        fixed, run = len(case_sets.cases(REVIEW)), self.finish()
        self.assertEqual(len(case_sets.cases(REVIEW)), fixed)
        self.adopt(run)
        found = case_sets.cases(REVIEW)
        self.assertEqual((len(found) - fixed, sum(case.unchecked for case in found)), (50, 45))  # Fünf waren in der Stichprobe.
        self.assertEqual((len(case_sets.cases(REVIEW, CLAUDE)) - fixed, len(case_sets.cases(READING))), (25, len(case_sets.model_cases.SOURCES)))
        self.assertNotIn("Geheime Begründung", str([case.request.messages for case in found]))

    def test_adopting_and_withdrawing_end_the_release(self):
        run = self.finish()
        measured()
        state = lambda application=REVIEW: measurement_store.releases(application, case_sets.basis(application))["rented", LABEL]["id"]
        self.assertEqual(state(), "released")
        self.adopt(run)
        self.assertEqual((state(), state(READING)), ("outdated", "released"))
        self.assertEqual(self.adopt(run, adopt=False).status, 200)
        self.assertEqual((state(), len(case_sets.cases(REVIEW))), ("outdated", len(case_sets.model_cases.REVIEWS)))  # Die alte Freigabe lebt nicht wieder auf.

    def test_a_change_during_the_measurement_interrupts_it(self):
        run = self.finish()
        with serve(FakeModel(lambda body: {})):
            start = measurements.create(REVIEW, "rented", LABEL, 0, "tina")
            self.adopt(run)
            measurements.execute(start)
        self.assertEqual(measurement_store.measurements(REVIEW, case_sets.basis(REVIEW)), [])
        with closing(sqlite3.connect(ai_store.ai_path())) as db:
            self.assertIn("geändert", db.execute("SELECT detail FROM ai_measurement_results").fetchone()[0])


del AgentCase, RunCase, FreigabeCase

if __name__ == "__main__":
    unittest.main()
