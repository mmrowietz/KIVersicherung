"""Modelle prüfen Modelle: Regeln, erzeugte Fälle, Lauf, Prüfung durch Personen und Zugriffe. Alle Modelle sind nachgestellt."""
import os
import tempfile
import unittest
from unittest.mock import patch

from api_client import USERS, request
from model_server import LABEL, FakeModel, data, serve
from test_ki_benchmark import CLAUDE, GPT, providers
from backend.database import cross_test_store
from backend.jobs import cross_test
from backend.modules.ai import cross_test as rules
from backend.modules.law_compliance_reporting.legal import generated_cases

LEGAL = [{"username": name, "roles": ["internal", "legal"], "customer_id": None} for name in ("recht-a", "recht-b", "recht-c")]
SECRET = "Geheime Begründung des Erzeugers"
TEXT = "Der Versicherer bestätigt die Kündigung innerhalb von sieben Tagen."
OWN, OUTSIDE = ["rented", LABEL], [CLAUDE.provider, CLAUDE.label]


def law(number):
    return {"name": f"§ {number} ErfundenG", "title": "Bestätigung", "text": TEXT}


def review_case(number, expected="deviation"):
    return {"provision": law(number), "point": f"Die Bestätigung {number} folgt nach dreißig Tagen.", "expected": expected,
            "reasoning": SECRET, "quote": "innerhalb von sieben Tagen", "careful": number % 5 == 0}


def reply(wrong=()):
    """Antwortet als Erzeuger und als geprüftes Modell. ``wrong``: Nummern der Fälle, die falsch beantwortet werden."""
    made = []

    def answer(body):
        unit = data(body)
        if "anzahl" in unit:
            start = len(made)
            made.extend(range(unit["anzahl"]))
            return {"cases": [review_case(start + offset + 1) for offset in range(unit["anzahl"])]}
        number = int(unit["vorschriften"][0]["name"].split()[1])
        return {"reasoning": "Die Vorschrift nennt eine Frist von sieben Tagen.", "provisions": [{"provision": "V1", "quote": "innerhalb von sieben Tagen"}], "interpretations": [],
                "result": "fulfilled" if number in wrong else "deviation", "statement": "Die Frist der Vorschrift wird nicht eingehalten.", "uncertainty": "", "to_clarify": "Frist vor der Umsetzung klären."}
    return answer


class RuleTests(unittest.TestCase):
    def test_family_is_the_provider_or_the_origin_of_the_weights(self):
        self.assertEqual(rules.family("anthropic", "claude-opus-5-6", True), "anthropic")
        self.assertEqual(rules.family("rented", "Mistral-Small-4 · Q4", False), "mistral")
        self.assertEqual(rules.family("rented", "gemma-4", False), "google")
        self.assertEqual(rules.family("rented", "Eigenbau", False), "eigenbau")

    def test_one_family_creates_no_cases(self):
        self.assertEqual(rules.shares({"a": "x", "b": "x"}), {})
        self.assertEqual(rules.shares({"a": "x", "b": "y", "c": "x"}), {"a": 17, "b": 17, "c": 16})

    def test_no_model_answers_cases_of_its_own_family(self):
        families = {"a": "x", "b": "y", "c": "x"}
        self.assertEqual((rules.testers(families, "a"), rules.testers(families, "b")), (["b"], ["a", "c"]))

    def test_deviations_and_a_sample_go_to_review(self):
        passed = [(number, "a", ["a", "a"]) for number in range(100)]
        chosen = rules.selection([*passed, (200, "a", ["b", "a"]), (201, "a", [None]), (202, "a", [])])
        self.assertEqual((chosen[200], sum(kind == "sample" for kind in chosen.values()), 201 in chosen, 202 in chosen), ("deviation", 10, False, False))
        self.assertEqual(len(rules.selection(passed[:3])), 3)  # Weniger als das Minimum: alle
        self.assertEqual(rules.selection(passed), rules.selection(passed))

    def test_two_equal_verdicts_decide(self):
        self.assertIsNone(rules.decision(["a"]))
        self.assertIsNone(rules.decision(["a", "b"]))
        self.assertEqual(rules.decision(["a", "b", "b"]), "b")
        self.assertEqual(rules.decision(["", ""]), "")

    def test_unchecked_cases_count_and_discarded_ones_do_not(self):
        row = lambda result, verdict=None, careful=False: {"expected": "a", "result": result, "careful": careful, "verdict": verdict, "cost": 0.5, "milliseconds": 10}
        found = rules.figures([row("a"), row("b", careful=True), row("b", "b"), row(None, rules.FAULTY)])
        self.assertEqual((found["cases"], found["correct"], found["careful"], found["confirmed"], found["discarded"], found["cost_usd"]), (3, 0.667, 0.0, 1, 1, 2.0))


class CaseTests(unittest.TestCase):
    def test_truth_and_reasoning_never_reach_the_tested_model(self):
        case = generated_cases.check("review", review_case(1))
        request_, _ = generated_cases.question("review", case)
        sent = str(request_.messages)
        self.assertNotIn(SECRET, sent)
        self.assertNotIn("expected", sent)

    def test_unusable_cases_are_refused(self):
        for change in ({"quote": "steht nirgends im Text"}, {"expected": "vielleicht"}, {"point": ""}, {"careful": "ja"}, {"provision": None}):
            with self.subTest(change), self.assertRaises(ValueError):
                generated_cases.check("review", review_case(1) | change)

    def test_interpretation_without_supporting_source(self):
        item = {"provision": law(1), "sources": [{"court": "Erfundenes Gericht", "text": TEXT}] * 2, "expected": generated_cases.NONE, "reasoning": "Keine trägt.", "quote": "", "careful": False}
        case = generated_cases.check("interpretation", item)
        self.assertEqual((case["expected"], case["careful"]), ("", True))
        with self.assertRaises(ValueError):
            generated_cases.check("interpretation", item | {"expected": "Q3"})


class RunCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        setting = patch.dict(os.environ, {"KIV_DATA_DIR": folder.name, "KIV_MODEL_LOCATION": ""})
        setting.start()
        self.addCleanup(setting.stop)

    def run_models(self, wrong=(), limit=50):
        answer = reply(wrong)
        with serve(FakeModel(answer)), providers(answer):
            run = cross_test.create("review", [OWN, OUTSIDE], limit, "technik")
            return run, cross_test.execute(run)


class RunTests(RunCase):
    def test_each_model_tests_only_the_other_family(self):
        run, outcome = self.run_models(wrong={3})
        found = cross_test_store.run_details(run)
        self.assertEqual((outcome, len(found["cases"])), ("complete", 50))
        for case in found["cases"]:
            self.assertEqual(len(case["answers"]), 1)
            self.assertNotEqual(case["answers"][0]["path"], case["path"])
        overview = cross_test.overview()[0]
        self.assertEqual((overview["state"], overview["to_review"], overview["open"]), ("complete", 6, 6))  # eine Abweichung, dazu 10 % von 49
        self.assertEqual({item["figures"]["cases"] for item in overview["models"]}, {25})
        self.assertEqual(sum(item["figures"]["cost_usd"] or 0 for item in overview["models"]) > 0, True)

    def test_cost_limit_interrupts_and_the_run_continues_without_repeating(self):
        run, outcome = self.run_models(limit=0.05)
        self.assertEqual(outcome, "interrupted")
        before = sum(len(case["answers"]) for case in cross_test_store.run_details(run)["cases"])
        answer = reply()
        with serve(FakeModel(answer)), providers(answer) as server, patch.object(cross_test.external.Access, "__init__", _unlimited):
            self.assertEqual(cross_test.execute(run), "complete")
            self.assertTrue(server.requests)
        found = cross_test_store.run_details(run)
        self.assertEqual(sum(len(case["answers"]) for case in found["cases"]), 50)
        self.assertGreaterEqual(50, before)

    def test_nothing_is_sent_without_two_families_or_switch(self):
        with serve(FakeModel(reply())), providers(reply()) as server:
            for chosen, limit in (([OUTSIDE], 5), ([OWN, OWN], 5), ([OWN, OUTSIDE], 0), ([OWN, ["x", "y"]], 5), ("alle", 5)):
                with self.subTest(chosen=chosen), self.assertRaises(ValueError):
                    cross_test.create("review", chosen, limit, "technik")
            cross_test.create("review", [OUTSIDE, [GPT.provider, GPT.label]], 5, "technik")
            self.assertEqual(server.requests, [])
        self.assertEqual(cross_test.overview()[0]["state"], "interrupted")  # angelegt, aber nie gearbeitet


def _unlimited(access, limit, *arguments):
    _ORIGINAL(access, 1000.0, *arguments)


_ORIGINAL = cross_test.external.Access.__init__


class ReviewTests(RunCase):
    def judge(self, case, person, verdict, reason="Frist im Text."):
        return request(f"/api/internal/legal/test-cases/{case}", {"verdict": verdict, "reason": reason}, person)

    def test_two_people_decide_and_do_not_see_each_other(self):
        self.run_models(wrong={3})
        first, second, third = LEGAL
        shown = request("/api/internal/legal/test-cases", user=first).json()
        case = next(item for item in shown["cases"] if item["kind"] == "deviation")
        self.assertEqual((shown["open"], case["expected"], case["answers"][0]["result"]), (6, "deviation", "fulfilled"))
        self.assertEqual(self.judge(case["id"], first, "fulfilled").status, 200)
        self.assertEqual(self.judge(case["id"], first, "fulfilled").status, 400)
        self.assertEqual(self.judge(case["id"], second, "quatsch").status, 400)
        self.assertEqual(self.judge(case["id"], second, "deviation", "").status, 400)
        self.assertEqual(self.judge(case["id"], second, "deviation").status, 200)
        other = next(item for item in request("/api/internal/legal/test-cases", user=third).json()["cases"] if item["id"] == case["id"])
        self.assertEqual((other["judged"], "verdicts" in other), (2, False))
        self.assertEqual(self.judge(case["id"], third, "fulfilled").status, 200)
        self.assertEqual(self.judge(case["id"], second, "fulfilled").status, 400)
        overview = cross_test.overview()[0]
        self.assertEqual(overview["open"], 5)
        self.assertEqual(sum(item["figures"]["confirmed"] for item in overview["models"]), 1)
        self.assertEqual({item["figures"]["correct"] for item in overview["models"]}, {1.0})  # Die Prüfung gab dem Modell recht

    def test_access_follows_the_roles(self):
        self.assertEqual(request("/api/internal/legal/test-cases/1", {"verdict": "deviation", "reason": "x"}, USERS["internal"]).status, 403)
        self.assertEqual(request("/api/technical/cross-tests", user=USERS["internal"]).status, 403)
        found = request("/api/technical/cross-tests", user=USERS["technical"]).json()
        self.assertEqual((found["cases"], found["runs"], sorted(found["areas"])), (50, [], ["interpretation", "review"]))
        self.assertEqual(self.judge(1, LEGAL[0], "deviation").status, 404)


if __name__ == "__main__":
    unittest.main()
