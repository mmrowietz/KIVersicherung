"""Urteilsvorhersage: Ausgang aus dem Tenor, verdeckte Teile, Auswahl, Vergleichswerte, Fortsetzung und Rückruf. Alle Urteile sind erfunden."""
import json
import re
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

import legal_samples as samples
from model_server import LABEL, FakeModel, data, serve
from test_interpretationen import InterpretationCase
from backend.database import clock, legal_store, measurement_store
from backend.database.paths import legal_path
from backend.jobs import case_sets, legal_import, legal_prediction
from backend.modules.law_compliance_reporting.legal import prediction, prediction_repository
from backend.modules.law_compliance_reporting.legal.decisions import Decision, Passage
from backend.modules.law_compliance_reporting.legal.register import act

TENORS = {"dismissed": "Die Klage wird abgewiesen. GEHEIM-TENOR.",
          "partly": "Die Beklagte wird verurteilt, an den Kläger 100 Euro zu zahlen. Im Übrigen wird die Klage abgewiesen. GEHEIM-TENOR.",
          "granted": "Die Beklagte wird verurteilt, an den Kläger 200 Euro zu zahlen. GEHEIM-TENOR."}
HIDDEN = ("GEHEIM", "ECLI:", "Landgericht Köln", "LG Köln", "2025-0", "nrw-lgs")
FILLER = "Der Kläger verlangt Leistung aus einem Vertrag. Die Beklagte bestreitet den Anspruch. " * 12


def judgment(number, outcome, *, tenor=None, facts=FILLER, reasons="GEHEIM-GRUND nach § 28 VVG.", court="LG Köln", kind="Urteil", day=None):
    passages = (("Leitsatz", "GEHEIM-LEITSATZ zu § 28 VVG."), ("Titelzeile", "GEHEIM-TITEL"), ("Tenor", tenor or TENORS[outcome]),
                ("Tatbestand", f"{facts} Aktenzeichen {number}  O 7/25. Fall {number}."), ("Entscheidungsgründe", reasons))
    return Decision(court, "", kind, day or f"2025-0{number % 9 + 1}-01", f"{number} O 7/25", f"ECLI:DE:LGK:{number}", (), tuple(Passage(section, "", text) for section, text in passages))


def store(number, outcome="dismissed", **changes):
    legal_store.record_decision("nrw", f"nrw-lgs-koeln-{number}", judgment(number, outcome, **changes), url="https://example.invalid/", now=clock.utc_now(), state="", format_version="1")


def stock(each=2):
    for number in range(each * 3):
        store(number + 1, list(TENORS)[number % 3])


def guess(outcome="dismissed", chosen=("V1",)):
    return lambda body: {"reasoning": "Der Anspruch besteht nicht.", "provisions": list(chosen), "outcome": outcome}


class RuleTests(unittest.TestCase):
    def test_outcome_of_the_operative_part(self):
        for expected, tenor in TENORS.items():
            self.assertEqual(prediction.outcome(tenor), expected)
        for expected, tenor in (("dismissed", "Die Klagen werden als unzulässig abgewiesen. Der Kläger trägt die Kosten."), ("granted", "Es wird festgestellt, dass der Vertrag\nbesteht. Die Beklagte trägt die Kosten."),
                                ("partly", "Der Beklagten wird es untersagt, so zu werben. Die weitergehende Klage wird abgewiesen."), (None, "Die weitergehende Klage wird abgewiesen."), (None, "pp."),
                                (None, "Das Versäumnisurteil wird aufrechterhalten."), (None, "Die Klage wird abgewiesen. Auf die Widerklage wird der Kläger verurteilt."),
                                (None, "Die Klage ist dem Grunde nach gerechtfertigt."), (None, "Auf die Berufung wird die Klage abgewiesen."),
                                (None, "Die Beklagte wird verurteilt, 5 Euro zu zahlen. Die Kosten tragen der Kläger zu 40 % und die Beklagte zu 60 %."), (None, "Die Klage wird abgewiesen. " + "Lang. " * 1000)):
            self.assertEqual(prediction.outcome(tenor), expected, tenor[:80])

    def test_facts_without_hints(self):
        text, reason = prediction.facts(FILLER + "Az. 9  O 1/20 und 9 O 2/20.", "9 O 1/20, 9 O 2/20")
        self.assertEqual((reason, "O 1/20" in text, text.count("[Aktenzeichen]")), ("", False, 2))
        for reason, text in (("length", "Kurz."), ("length", FILLER * 20), ("hint", FILLER + "Die Kammer hat die Klägerin darauf hingewiesen, dass etwas fehlt."), ("assessment", FILLER + "Die zulässige Klage ist unbegründet.")):
            self.assertEqual(prediction.facts(text, ""), ("", reason))

    def test_request_and_reader(self):
        case = prediction.Case("Fall", ({"name": "§ 1 A", "title": "T", "text": "X"}, {"name": "§ 2 A", "title": "T", "text": "Y"}))
        request, blind = prediction.request(case), prediction.request(case, with_law=False)
        self.assertEqual(request.read(guess("partly", ("V2", "V2"))(None)), ("partly", [1], "Der Anspruch besteht nicht."))
        self.assertEqual(request.read(guess(prediction.OPEN, ())(None))[0], prediction.OPEN)
        self.assertNotIn("vorschriften", json.loads(blind.messages[1]["content"]))
        self.assertEqual(blind.read(guess("granted", ())(None))[:2], ("granted", []))
        for wrong in ({}, guess("won")(None), guess(["granted"])(None), guess("granted", ())(None), guess("granted", ("V3",))(None), guess()(None) | {"reasoning": " "}, guess()(None) | {"more": 1}):
            self.assertRaises(ValueError, request.read, wrong)
        self.assertRaises(ValueError, blind.read, guess()(None))

    def test_figures(self):
        item = lambda expected, result, day="2025-01-01", simple="dismissed": {"expected": expected, "simple": simple, "result": result, "decided_on": day, "chosen": [0, 1], "cited": [0], "shown": 4}
        good = [item(code, code) for code in prediction.OUTCOMES for _ in range(20)]
        found = prediction.figures(good)
        self.assertEqual((found["correct"], found["baseline"], found["simple"], found["provisions"], found["provisions_chance"], prediction.verdict(found)), (1.0, 0.333, 0.333, 0.5, 0.25, True))
        self.assertFalse(prediction.verdict(prediction.figures([entry | {"simple": entry["expected"]} for entry in good])))  # Der Wortzähler ist genauso gut
        self.assertFalse(prediction.verdict(prediction.figures(good[::20])))  # Zu wenige Fälle
        mixed = prediction.figures([item("dismissed", None), item("partly", prediction.OPEN), item("granted", "granted")])
        self.assertEqual((mixed["usable"], mixed["undecidable"], mixed["matrix"]["dismissed"]["unusable"]), (0.667, 0.333, 1))
        # Gewusst statt geschlossen: Vor dem Trainingsstand alles richtig, danach alles falsch
        known = prediction.figures(good + [item("granted", "dismissed", "2026-01-01")] * 20, "2025-12-31")
        self.assertEqual((known["better"], known["before"]["correct"], known["after"]["correct"], prediction.verdict(known)), (True, 1.0, 0.0, False))
        self.assertEqual((prediction.figures(good, "2026-01-01")["after"]["cases"], prediction.verdict(prediction.figures(good, "2026-01-01"))), (0, False))
        self.assertEqual(prediction.interval(50, 100), (0.404, 0.596))

    def test_word_counter(self):
        known = {code: [frozenset({code, "gemeinsam"})] * 3 for code in prediction.OUTCOMES}
        self.assertEqual(prediction.simple_guess(frozenset({"granted", "gemeinsam"}), known), "granted")


class PredictionCase(InterpretationCase):
    def setUp(self):
        super().setUp()
        web = samples.Web()
        web.german(act("vvg"), samples.german(("§ 28", "Obliegenheit", "<P>Text der Obliegenheit.</P>"), ("§ 1", "Pflichten", "<P>Text der Pflichten.</P>")))
        web.german(act("bgb"), samples.german(("§ 288", "Verzugszinsen", "<P>Text der Zinsen.</P>")))
        with patch.object(legal_import, "fetch", web):
            legal_import.import_act(act("vvg"))
            legal_import.import_act(act("bgb"))
        self.model = FakeModel(guess())
        server = serve(self.model)
        server.__enter__()
        self.addCleanup(server.__exit__, None, None, None)

    def command(self, *arguments):
        said = []
        with patch("builtins.print", lambda text="", **_: said.append(str(text))):
            return legal_prediction.main(list(arguments)), said

    def rows(self, query):
        with closing(sqlite3.connect(legal_path())) as db:
            return db.execute(query).fetchall()


class SelectionTests(PredictionCase):
    def test_only_suitable_judgments_in_equal_shares(self):
        stock()
        store(20, "granted", court="OLG Köln")
        store(21, "granted", kind="Versäumnisurteil")
        store(22, tenor="pp.")
        store(23, facts=FILLER + "Das Gericht hat einen Hinweis erteilt.")
        store(24, facts="Kurz.")
        store(25, reasons="GEHEIM ohne Vorschrift.")
        store(26, reasons="GEHEIM nach § 288 BGB.")
        store(27, "dismissed")
        status, said = self.command("--cases", "7")
        self.assertEqual(status, 0, said)
        found, = legal_store.prediction_sets()
        self.assertEqual((found["cases"], found["suitable"], [item["count"] for item in found["skipped"]]), (6, 7, [3, 1, 1, 1, 2]))
        self.assertEqual(sorted(self.rows("SELECT expected, COUNT(*) FROM legal_prediction_cases GROUP BY expected")), [("dismissed", 2), ("granted", 2), ("partly", 2)])

    def test_selection_is_repeatable_and_keeps_references_only(self):
        stock()
        self.command("--cases", "6")
        self.command("--cases", "6")
        cases = "SELECT position, version_id, expected, simple FROM legal_prediction_cases WHERE set_id = "
        self.assertEqual(self.rows(cases + "1"), self.rows(cases + "2"))
        self.assertNotIn("Kläger", str([self.rows(f"SELECT * FROM {name}") for name in ("legal_prediction_sets", "legal_prediction_cases", "legal_prediction_provisions")]))

    def test_provisions_do_not_reveal_the_outcome(self):
        for number, outcome in enumerate(("granted", "partly", "dismissed", "granted", "partly", "dismissed"), 1):
            store(number, outcome, reasons=f"GEHEIM nach § {1 if number == 1 else 28} VVG{'' if outcome == 'dismissed' else ' und § 288 BGB'}.")
        self.command("--cases", "6")
        self.command()
        shown = [[item["name"] for item in data(body)["vorschriften"]] for body in self.model.requests]
        self.assertEqual(shown, [["§ 1 VVG", "§ 28 VVG"]] * 6)
        self.assertEqual(self.rows("SELECT SUM(cited) FROM legal_prediction_provisions"), [(6,)])

    def test_one_series_does_not_fill_the_set(self):
        candidate = lambda number, code, key: (number, str(number), code, prediction_repository.Counter({("vvg", key): 1}), "")
        candidates = [candidate(number, code, "p28" if number < 30 else f"p{number}") for number, code in enumerate(list(prediction.OUTCOMES) * 20)]
        chosen = prediction_repository._balanced(candidates, 30)
        self.assertEqual((len(chosen), sum(("vvg", "p28") in item[3] for item in chosen)), (30, 3))

    def test_missing_basis_is_explained(self):
        self.assertEqual(self.command(), (1, ["Zu diesen Regeln gibt es noch keine Fallsammlung."]))
        store(1)
        self.assertEqual(self.command("--cases", "3"), (1, ["Der Bestand enthält nicht zu jedem Ausgang ein geeignetes Urteil."]))
        self.assertEqual(self.command("--cases", "2")[0], 1)
        with patch.dict("os.environ", {"KIV_MODEL_URL": ""}):
            self.assertIn("kein Modellserver", self.command()[1][0])
        with patch("sys.stderr"):
            self.assertRaises(SystemExit, legal_prediction.main, ["--knowledge", "gestern"])


class RunTests(PredictionCase):
    def setUp(self):
        super().setUp()
        stock()
        self.command("--cases", "6")

    def test_hidden_parts_never_reach_the_model(self):
        self.assertEqual(self.command()[0], 0)
        self.model.reply = guess(chosen=())
        self.assertEqual(self.command("--without-law")[0], 0)
        self.model.reply = lambda body: {}
        self.command("--knowledge", "2025-01-01")  # auch nicht mit der Rückfrage
        self.assertEqual(len(self.model.requests), 24)
        for body in self.model.requests:
            sent = json.dumps(body, ensure_ascii=False)
            for hidden in HIDDEN:
                self.assertNotIn(hidden, sent)
            self.assertNotRegex(sent, r"\d\s+O\s+7/25")
            self.assertIn("[Aktenzeichen]", sent)
            self.assertIn("Fall ", data(body)["sachverhalt"])
        self.assertEqual({"vorschriften" in data(body) for body in self.model.requests[6:12]}, {False})

    def test_result_stands_next_to_the_baselines(self):
        status, said = self.command("--knowledge", "2025-03-31")
        self.assertIn("33% richtig", said[-3])
        self.assertRegex(said[-3], "häufigster Ausgang 33%, Wortzähler")
        self.assertIn("nicht belegbar", said[-1])
        run, = self.send("agent")[1]["predictions"]
        self.assertEqual((run["model"], run["state"], run["knowledge"], run["figures"]["after"]["cases"], run["figures"]["before"]["cases"]), (LABEL, "not_better", "2025-03-31", 4, 2))
        details = self.send(f"predictions/{run['id']}")[1]
        self.assertEqual((len(details["cases"]), sum(item["correct"] for item in details["cases"]), details["cases"][0]["cited"]), (6, 2, ["§ 28 VVG"]))
        self.assertEqual([self.send(f"predictions/{number}")[0] for number in ("99", "x")], [404, 404])
        self.assertEqual(measurement_store.releases("legal-review", case_sets.basis("legal-review")), {})  # Eine Vorhersage gibt kein Modell frei

    def test_interrupted_run_continues(self):
        def reply(body):
            if len(self.model.requests) == 3:
                self.model.status = 503
            return guess()(body)
        self.model.reply = reply
        status, said = self.command()
        self.assertEqual((status, "setzt den Lauf fort" in said[-1]), (1, True))
        run, = legal_store.prediction_runs()
        self.assertEqual((run["state"], run["answered"], run["figures"]), ("open", 3, None))
        self.model.status = 200
        self.command()
        self.assertEqual([(run["state"], run["answered"]) for run in legal_store.prediction_runs()], [("not_better", 6)])
        self.command()
        self.assertEqual(len(legal_store.prediction_runs()), 2)

    def test_unusable_answer_is_asked_once_more_and_counts_as_wrong(self):
        self.model.reply = lambda body: guess()(body) if len(body["messages"]) > 2 else {}
        self.command()
        self.assertEqual(self.rows("SELECT DISTINCT attempts, detail, prompt_tokens FROM legal_prediction_answers"), [(2, "", 200)])
        self.model.reply = lambda body: "kein JSON"
        self.command()
        figures = legal_store.prediction_runs()[0]["figures"]
        self.assertEqual((figures["usable"], figures["correct"]), (0.0, 0.0))

    def test_only_one_process(self):
        with legal_prediction.alone(legal_prediction.LOCK) as free:
            self.assertTrue(free)
            self.assertEqual(self.command(), (1, ["Es läuft schon eine Vorhersage."]))

    def test_withdrawn_judgment_takes_the_reasoning_along(self):
        self.command()
        for table in ("legal_prediction_sets", "legal_prediction_cases", "legal_prediction_provisions", "legal_prediction_runs", "legal_prediction_answers", "legal_prediction_reasonings", "legal_prediction_results"):
            with closing(sqlite3.connect(legal_path())) as db:
                self.assertRaises(sqlite3.IntegrityError, db.execute, f"DELETE FROM {table}")
                self.assertRaises(sqlite3.IntegrityError, db.execute, f"UPDATE {table} SET rowid = rowid" if table in ("legal_prediction_sets", "legal_prediction_runs", "legal_prediction_results") else
                                  f"UPDATE {table} SET position = position")
        legal_store.withdraw_decision("nrw-lgs-koeln-1", clock.utc_now())
        self.assertEqual(self.rows("SELECT COUNT(*) FROM legal_prediction_reasonings"), [(5,)])
        cases = legal_store.prediction_details(1)["cases"]
        self.assertEqual((len(cases), [item["reasoning"] for item in cases if item["decision"].endswith("-1")]), (6, [""]))
        self.command()
        self.assertEqual((legal_store.prediction_runs()[0]["figures"]["cases"], legal_store.prediction_runs()[0]["figures"]["missing"]), (5, 1))


if __name__ == "__main__":
    unittest.main()
