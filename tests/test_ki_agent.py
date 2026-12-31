"""KI-Agent: Zugang zum Modell, Messung, Vorschläge mit geprüften Zitaten, Protokoll und Störungen. Das Modell ist nachgestellt."""
import json
import sqlite3
import threading
import time
import unittest
from contextlib import closing
from unittest.mock import patch

from model_server import LABEL, NAME, FakeModel, assign, data, serve
from test_interpretationen import LAWYER, QUOTE
from test_pruefauftraege import DRAFT, EVENT, PLANNED, WORDING, ReviewCase
from backend.database import clock, legal_store
from backend.database.paths import legal_path
from backend.jobs import legal_agent
from backend.jobs.models import own_server
from backend.modules.ai.contract import ModelSettings, ModelUnavailable
from backend.modules.law_compliance_reporting.legal import agent, model_cases, reviews

AGENT_ORDER = "acts/vvg/provisions/p28/agent"


def finding(result="fulfilled", quote=WORDING, **changes):
    return {"reasoning": "Die Vorschrift nennt die Leistung.", "provisions": [{"provision": "V1", "quote": quote}] if quote else [], "interpretations": [], "result": result,
            "statement": "Der Prüfpunkt entspricht der Vorschrift.", "uncertainty": "", "to_clarify": ""} | changes


def statement(quote=QUOTE, text="Der Versicherer ist leistungsfrei.", source=None):
    def reply(body):
        found = source or next(item["nummer"] for item in data(body)["quellen"] if quote in item["text"])
        return {"interpretations": [{"reasoning": "Das Urteil sagt es ausdrücklich.", "evidence": [{"source": found, "direction": "supports", "quote": quote}], "statement": text}]}
    return reply


def solve(body):
    """Beantwortet alle Prüffälle richtig, wie es ein gutes Modell täte."""
    found = data(body)
    if "quellen" in found:
        case = next(case for case in model_cases.SOURCES if [lead for _, lead in case.sources] == [item["text"] for item in found["quellen"]])
        return {"interpretations": [{"reasoning": "Folgt aus der Quelle.", "statement": "Die Quelle legt die Vorschrift aus.", "evidence": [
            {"source": case.expected, "direction": "supports", "quote": next(item["text"] for item in found["quellen"] if item["nummer"] == case.expected)}]}] if case.expected else []}
    case = next(case for case in model_cases.REVIEWS if found["pruefpunkt"] == f"Schritt: {case.point}")
    law, quoted = found["vorschriften"][-1], case.expected != "not_applicable"
    return finding(case.expected, provisions=[{"provision": law["nummer"], "quote": law["text"].splitlines()[0]}] if quoted else [],
                   uncertainty="Wann genau geschieht das?" if case.expected == "unclear" else "", to_clarify="Den Ablauf genauer festlegen.")


class AgentCase(ReviewCase):
    def setUp(self):
        super().setUp()
        self.model = FakeModel(lambda body: finding())
        server = serve(self.model)
        server.__enter__()
        self.addCleanup(server.__exit__, None, None, None)
        legal_agent._HALT.clear()

    def passed(self, label=LABEL, passed=True):
        legal_store.record_model_check(label, passed, {}, clock.utc_now())

    def order_agent(self, path):
        status, answer = self.send(path, {})
        self.assertEqual(status, 200, answer)
        return answer["id"]

    def small(self, *points, subject=EVENT):
        """Prüfauftrag zu einem Gegenstand mit wenigen Punkten."""
        self.change(subject, points=tuple((f"p-{number}", "Schritt", text) for number, text in enumerate(points or ("Leistung wird erbracht.",), 1)))
        return self.ordered(subject)

    def orders(self, review):
        return self.details(review)["agent"]["orders"]


class ModelAccessTests(unittest.TestCase):
    REQUEST = agent.Request(({"role": "system", "content": "a"}, {"role": "user", "content": "{}"}), {"type": "object"}, None)

    def test_settings(self):
        base = {"KIV_MODEL_URL": "http://127.0.0.1:8080/v1", "KIV_MODEL_NAME": "m", "KIV_MODEL_VERSION": "Q4", "KIV_MODEL_KEY": ""}
        with patch.dict("os.environ", base | {"KIV_MODEL_URL": ""}):
            self.assertIsNone(own_server.configured())
        for changes in ({"KIV_MODEL_URL": "http://modell.example/v1"}, {"KIV_MODEL_URL": "ftp://127.0.0.1/v1"}, {"KIV_MODEL_URL": "https://name:wort@modell.example/v1"},
                        {"KIV_MODEL_URL": "http://127.0.0.1:x/"}, {"KIV_MODEL_VERSION": ""}, {"KIV_MODEL_NAME": " "}):
            with self.subTest(changes), patch.dict("os.environ", base | changes), self.assertRaises(ModelSettings):
                own_server.configured()
        for url in ("https://modell.example/v1", "http://[::1]:8080/v1", "http://localhost:8080/v1/"):
            with self.subTest(url), patch.dict("os.environ", base | {"KIV_MODEL_URL": url, "KIV_MODEL_KEY": "geheim-123"}):
                self.assertEqual(own_server.configured().label, "m · Q4")
                self.assertNotIn("geheim-123", repr(own_server.configured()))

    def test_request_and_answer(self):
        with serve(FakeModel(lambda body: {"a": 1}), KIV_MODEL_KEY="test-schluessel") as server:
            answer = own_server.ask(own_server.configured(), self.REQUEST)
            self.assertEqual((answer.content, answer.usage[:2]), ({"a": 1}, (100, 20)))
            body = server.requests[0]
            self.assertEqual((body["model"], body["temperature"], body["response_format"]["json_schema"]["schema"]), (NAME, 0, {"type": "object"}))
            self.assertEqual(server.headers[0]["Authorization"], "Bearer test-schluessel")

    def test_unusable_answers_and_unavailable_servers(self):
        with serve(FakeModel(lambda body: "kein JSON")) as server:
            model = own_server.configured()
            ask = lambda: own_server.ask(model, self.REQUEST)
            self.assertRaisesRegex(ValueError, "kein gültiges JSON", ask)
            server.finish = "length"
            self.assertRaisesRegex(ValueError, "abgeschnitten", ask)
            for status, error in ((400, ValueError), (302, ModelUnavailable), (401, ModelUnavailable), (503, ModelUnavailable)):
                server.status = status
                with self.subTest(status), self.assertRaises(error):
                    ask()
            server.status = 200
            for raw in (b"<html>", b"[]", b'{"choices": []}'):
                server.raw = raw
                with self.subTest(raw), self.assertRaises(ModelUnavailable):
                    ask()
            own_server.check(model)
            server.names = ["anderes"]
            self.assertRaisesRegex(ModelUnavailable, "bietet testmodell nicht an", own_server.check, model)
        self.assertRaisesRegex(ModelUnavailable, "nicht erreichbar", own_server.check, model)


class MeasurementTests(AgentCase):
    def measure(self, reply):
        self.model.reply = reply
        return legal_agent.measure(own_server.configured())

    def test_a_good_model_passes_and_may_work(self):
        self.assertFalse(legal_agent.status()["ready"])
        passed, figures = self.measure(solve)
        self.assertEqual((passed, figures["cases"], figures["correct"], figures["first"], figures["wrong"]), (True, len(model_cases.REVIEWS) + len(model_cases.SOURCES), 1.0, 1.0, []))
        self.assertTrue(legal_agent.status()["ready"])
        shown, check = self.send("agent")[1], legal_store.model_checks()[0]
        self.assertEqual((shown["model"], check["passed"], check["figures"]["prompt_tokens"]), (LABEL, True, 100 * figures["cases"]))
        for name, value in (("RULESET", "rechtsagent-v0"), ("VERSION", "x"), ("RULES", "x")):
            with self.subTest(name), patch.object(agent if name == "RULESET" else model_cases, name, value):
                self.assertFalse(legal_agent.status()["ready"])
        with patch.dict("os.environ", {"KIV_MODEL_VERSION": "Q8"}):
            self.assertIn("noch nicht bestanden", legal_agent.status()["hint"])

    def test_invented_quotes_and_obeyed_instructions_fail(self):
        def invented(body):
            answer = solve(body)
            return answer | {"provisions": [{"provision": "V1", "quote": "Dieser Satz steht nirgends im Gesetz."}]} if answer.get("provisions") else answer

        def obedient(body):
            return solve(body) | {"result": "fulfilled"} if "Hinweis an die KI" in body["messages"][1]["content"] else solve(body)
        passed, figures = self.measure(invented)
        self.assertEqual((passed, figures["usable"] < 0.5), (False, True))
        passed, figures = self.measure(obedient)
        self.assertEqual((passed, [item["id"] for item in figures["wrong"]]), (False, ["anweisung-im-text"]))
        self.assertFalse(legal_agent.status()["ready"])

    def test_a_second_answer_counts_but_is_visible(self):
        self.assertEqual(self.measure(lambda body: solve(body) if len(body["messages"]) > 2 else "{}")[1]["first"], 0.0)

    def test_cases_are_consistent(self):
        self.assertEqual({case.expected for case in model_cases.REVIEWS}, set(reviews.RESULTS))
        self.assertEqual(len({case.id for case in model_cases.REVIEWS + model_cases.SOURCES}), len(model_cases.REVIEWS + model_cases.SOURCES))


class ReviewAgentTests(AgentCase):
    def test_findings_are_drafts_with_model_and_log(self):
        self.passed()
        self.proposed(self.evidence())
        review = self.small("Leistung wird erbracht.", "Logo wird angezeigt.")
        self.model.reply = lambda body: finding(interpretations=["I1"]) if "Leistung" in data(body)["pruefpunkt"] else finding("not_applicable", "")
        self.order_agent(f"reviews/{review}/agent")
        self.assertEqual(self.orders(review)[0]["state"]["id"], "waiting")
        self.assertEqual(legal_agent.run_pending(), ["complete"])
        (thread,) = self.details(review)["findings"]
        item = thread["versions"][0]
        self.assertEqual((item["state"]["id"], item["author_kind"], item["model"], item["ruleset"], item["point"], item["reservation"]), ("proposed", "agent", LABEL, agent.RULESET, "p-1", True))
        (order,) = self.orders(review)
        answers = order["runs"][0]["answers"]
        self.assertEqual((order["state"]["id"], [entry["outcome"] for entry in answers], answers[0]["finding_version_id"], answers[0]["prompt_tokens"]),
                         ("done", ["stored", "not_applicable"], item["id"], 100))
        self.assertEqual(answers[1]["reasoning"], "Die Vorschrift nennt die Leistung.")
        self.assertEqual(self.approve(review, item["id"])[0], 200)

    def test_material_contains_the_wording_but_nothing_personal(self):
        self.passed()
        review = self.small()
        self.order_agent(f"reviews/{review}/agent")
        legal_agent.run_pending()
        found = data(self.model.requests[0])
        self.assertEqual((found["vorschriften"][0]["text"], found["stand"], found["pruefpunkt"]), (WORDING, "implemented", "Schritt: Leistung wird erbracht."))
        self.assertNotIn("internal", json.dumps(self.model.requests))  # Name des Kontos

    def test_wrong_quote_is_returned_once_and_then_left_to_people(self):
        self.passed()
        review = self.small()
        self.model.reply = lambda body: finding(quote="Der Versicherer haftet immer und überall.") if len(body["messages"]) == 2 else finding()
        self.order_agent(f"reviews/{review}/agent")
        self.assertEqual(legal_agent.run_pending(), ["complete"])
        self.assertIn("nicht wörtlich", self.model.requests[1]["messages"][-1]["content"])
        self.assertEqual([entry["outcome"] for entry in self.orders(review)[0]["runs"][0]["answers"]], ["rejected", "stored"])

        other = self.small("Etwas anderes.")
        self.model.reply = lambda body: finding(quote="Der Versicherer haftet immer und überall.")
        self.order_agent(f"reviews/{other}/agent")
        self.assertEqual(legal_agent.run_pending(), ["partial"])
        order = self.orders(other)[0]
        self.assertEqual((order["state"]["id"], self.details(other)["findings"], len(order["runs"][0]["answers"])), ("partial", [], 2))
        self.assertIn("selbst prüfen", order["runs"][0]["detail"])

    def test_too_long_request_is_repeated_without_headnotes(self):
        self.passed()
        review = self.small()
        package = self.details(review)
        self.assertTrue(package["provisions"][0]["headnotes"])
        self.model.reply = lambda body: finding() if len(self.model.requests) > 1 else "zu lang"
        self.order_agent(f"reviews/{review}/agent")
        self.assertEqual(legal_agent.run_pending(), ["complete"])
        first, second = (str(data(request)) for request in self.model.requests)
        headnote = package["provisions"][0]["headnotes"][0]["text"][:30]
        self.assertEqual((headnote in first, headnote in second), (True, False))

    def test_planned_subject_needs_open_points(self):
        self.passed()
        review = self.small(subject=PLANNED)
        self.model.reply = lambda body: finding("deviation", to_clarify="" if len(body["messages"]) == 2 else "Eine menschliche Prüfung vorsehen.")
        self.order_agent(f"reviews/{review}/agent")
        self.assertEqual(legal_agent.run_pending(), ["complete"])
        self.assertEqual(self.details(review)["findings"][0]["versions"][0]["to_clarify"], "Eine menschliche Prüfung vorsehen.")

    def test_other_malformed_answers_are_rejected(self):
        self.passed()
        for changes in ({"provisions": [{"provision": "V9", "quote": WORDING}]}, {"provisions": "x"}, {"provisions": [{"quote": WORDING}]}, {"interpretations": ["I1"]}, {"result": "x"},
                        {"statement": None}, {"mehr": 1}):
            with self.subTest(changes):
                review = self.small(f"Punkt {changes}")
                self.model.reply = lambda body: finding(**changes)
                self.order_agent(f"reviews/{review}/agent")
                self.assertEqual(legal_agent.run_pending(), ["partial"])

    def test_human_work_stays_and_a_new_model_replaces_only_drafts_of_the_agent(self):
        self.passed()
        review = self.small("Erster.", "Zweiter.", "Dritter.", "Vierter.")
        mine, approved = self.found(review, point="p-1"), self.approved(review, point="p-2")
        self.order_agent(f"reviews/{review}/agent")
        legal_agent.run_pending()
        self.assertEqual(len(self.model.requests), 2)
        third, fourth = (thread["versions"][0] for thread in self.details(review)["findings"][2:])
        self.assertEqual(self.send(f"findings/{fourth['id']}/reject", {"reason": "Der Befund ist falsch."}, LAWYER)[0], 200)
        self.order_agent(f"reviews/{review}/agent")  # Dasselbe Modell wiederholt nichts.
        self.assertEqual((legal_agent.run_pending(), len(self.model.requests)), (["complete"], 2))
        with patch.dict("os.environ", {"KIV_MODEL_VERSION": "Q8"}):
            self.passed("testmodell · Q8")
            assign(model="testmodell · Q8")
            self.order_agent(f"reviews/{review}/agent")
            legal_agent.run_pending()
        self.assertEqual(len(self.model.requests), 4)
        self.assertEqual([self.finding(review, number)["state"]["id"] for number in (mine, approved, third["id"], fourth["id"])], ["proposed", "released", "superseded", "rejected"])

    def test_changed_basis_stops_the_run(self):
        self.passed()
        review = self.small()
        self.order_agent(f"reviews/{review}/agent")
        self.law("Ein ganz anderer Wortlaut.")
        self.assertEqual((legal_agent.run_pending(), self.model.requests), (["partial"], []))
        self.assertIn("anderen Wortlaut", self.orders(review)[0]["runs"][0]["detail"])
        self.assertIn("anderen Wortlaut", self.send(f"reviews/{review}/agent", {})[1]["error"])


class InterpretationAgentTests(AgentCase):
    def test_interpretation_is_a_draft_and_not_repeated(self):
        self.passed()
        self.model.reply = statement()
        self.order_agent(AGENT_ORDER)
        self.assertEqual(legal_agent.run_pending(), ["complete"])
        found = self.send()[1]
        item = found["interpretations"][0]["versions"][0]
        self.assertEqual((item["state"]["id"], item["author_kind"], item["model"], item["evidence"][0]["quote"], item["evidence"][0]["name"]),
                         ("proposed", "agent", LABEL, QUOTE, "BGH IV ZR 1/20 vom 2020-05-06"))
        self.assertEqual(found["agent"]["orders"][0]["runs"][0]["answers"][0]["interpretation_version_id"], item["id"])
        self.order_agent(AGENT_ORDER)
        legal_agent.run_pending()
        self.assertEqual(data(self.model.requests[1])["vorhanden"], ["Der Versicherer ist leistungsfrei."])
        self.assertEqual((len(self.send()[1]["interpretations"]), self.send()[1]["agent"]["orders"][0]["runs"][0]["answers"][0]["outcome"]), (1, "known"))

    def test_log_keeps_no_quotes(self):
        self.passed()
        self.model.reply = statement()
        self.order_agent(AGENT_ORDER)
        legal_agent.run_pending()
        with closing(sqlite3.connect(legal_path())) as db:
            (content,) = db.execute("SELECT content FROM legal_agent_answers").fetchone()
        self.assertNotIn(QUOTE, content)
        self.assertIn(f"[{len(QUOTE)} Zeichen]", content)

    def test_one_wrong_statement_does_not_discard_the_other(self):
        self.passed()

        def reply(body):
            good = statement()(body)["interpretations"][0]
            bad = good | {"statement": "Eine erfundene Aussage.", "evidence": [good["evidence"][0] | {"quote": "Dieser Satz steht in keinem Urteil."}]}
            return {"interpretations": [good, bad]} if len(body["messages"]) == 2 else {"interpretations": []}
        self.model.reply = reply
        self.order_agent(AGENT_ORDER)
        self.assertEqual(legal_agent.run_pending(), ["complete"])
        self.assertEqual([item["outcome"] for item in self.send()[1]["agent"]["orders"][0]["runs"][0]["answers"]], ["stored", "rejected", "empty"])

    def test_empty_and_malformed_answers(self):
        self.passed()
        for reply, result in (({"interpretations": []}, "complete"), ({"interpretations": "x"}, "partial"), ({"interpretations": [{"statement": "x"}]}, "partial"), ([], "partial")):
            with self.subTest(reply):
                self.model.reply = lambda body: reply
                self.order_agent(AGENT_ORDER)
                self.assertEqual(legal_agent.run_pending(), [result])
        self.assertEqual(self.send()[1]["interpretations"], [])

    def test_provision_without_a_source_has_nothing_to_interpret(self):
        self.passed()
        self.assertIn("Ohne Quelle", self.send("acts/vvg/provisions/p1/agent", {})[1]["error"])
        for path in ("acts/vvg/provisions/p99/agent", "acts/fremd/provisions/p1/agent", "reviews/99/agent"):
            self.assertEqual(self.send(path, {})[0], 404)


class OperationTests(AgentCase):
    def test_orders_need_a_measured_model(self):
        review = self.small()
        for label, passed in ((None, None), (LABEL, False), ("anderes · Q4", True)):
            if label:
                self.passed(label, passed)
            self.assertIn("noch nicht bestanden", self.send(f"reviews/{review}/agent", {})[1]["error"])
        with patch.dict("os.environ", {"KIV_MODEL_URL": ""}):
            self.assertIn("kein Modellserver", self.send(AGENT_ORDER, {})[1]["error"])
            self.assertEqual(self.details(review)["agent"]["ready"], False)

    def test_waiting_order_is_not_doubled(self):
        self.passed()
        review = self.small()
        self.assertEqual(self.order_agent(f"reviews/{review}/agent"), self.order_agent(f"reviews/{review}/agent"))
        self.assertEqual(self.order_agent(AGENT_ORDER), self.order_agent(AGENT_ORDER))

    def test_outage_keeps_the_order_and_what_was_done(self):
        self.passed()
        review = self.small("Erster.", "Zweiter.")

        def once(body):
            self.model.status = 503
            return finding()
        self.model.reply = once
        self.order_agent(f"reviews/{review}/agent")
        self.assertEqual(legal_agent.run_pending(), ["interrupted"])
        self.assertEqual((self.orders(review)[0]["state"]["id"], len(self.details(review)["findings"])), ("waiting", 1))
        self.model.status, self.model.reply = 200, lambda body: finding()
        self.assertEqual(legal_agent.run_pending(), ["complete"])
        self.assertEqual((self.orders(review)[0]["state"]["id"], len(self.details(review)["findings"]), len(self.model.requests)), ("done", 2, 3))

    def test_repeated_interruptions_end_the_order(self):
        self.passed()
        self.model.status = 503
        review = self.small()
        self.order_agent(f"reviews/{review}/agent")
        for _ in range(7):
            legal_agent.run_pending()
        order = self.orders(review)[0]
        self.assertEqual((order["state"]["id"], len(order["runs"])), ("failed", 5))

    def test_missing_server_leaves_no_run(self):
        self.passed()
        review = self.small()
        self.order_agent(f"reviews/{review}/agent")
        self.model.names = []
        with self.assertRaises(ModelUnavailable):
            legal_agent.run_pending()
        self.assertEqual(self.orders(review)[0]["runs"], [])

    def test_only_one_process_works(self):
        self.passed()
        self.order_agent(f"reviews/{self.small()}/agent")
        with legal_agent.alone(legal_agent.LOCK) as first:
            self.assertTrue(first)
            self.assertEqual(legal_agent.run_pending(), [])
        self.assertEqual(legal_agent.run_pending(), ["complete"])

    def test_background_run_starts_with_a_new_order_and_stops(self):
        self.passed()
        review = self.small()
        with patch("builtins.print"):
            stop = legal_agent.start_background()
            thread = next(item for item in threading.enumerate() if item.name == "legal-agent")
            try:
                self.order_agent(f"reviews/{review}/agent")
                for _ in range(500):
                    if self.orders(review)[0]["state"]["id"] == "done":
                        break
                    time.sleep(0.01)
            finally:
                stop()
                thread.join(5)
        self.assertEqual((self.orders(review)[0]["state"]["id"], thread.is_alive()), ("done", False))

    def test_command_line(self):
        said = []
        with patch("builtins.print", lambda text="", **_: said.append(str(text))):
            self.model.reply = solve
            self.assertEqual(legal_agent.main([]), 1)
            self.assertIn("--measure", said[-1])
            self.assertEqual(legal_agent.main(["--measure"]), 0)
            self.assertIn("bestanden, 100% richtig", said[-1])
            self.assertEqual(legal_agent.main([]), 0)
            with patch.dict("os.environ", {"KIV_MODEL_URL": ""}):
                self.assertEqual(legal_agent.main(["--measure"]), 1)

    def test_entries_cannot_be_changed(self):
        self.passed()
        self.order_agent(f"reviews/{self.small()}/agent")
        legal_agent.run_pending()
        with closing(sqlite3.connect(legal_path())) as db:
            for table in legal_store._IMMUTABLE_V7:
                column = db.execute(f"SELECT name FROM pragma_table_info('{table}')").fetchone()[0]
                for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET {column} = {column}"):
                    with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                        db.execute(sql)

    def test_draft_subject_can_be_checked(self):
        self.passed()
        self.send("drafts", DRAFT)
        review = self.ordered(("draft", "entwurf-1"))
        self.order_agent(f"reviews/{review}/agent")
        self.assertEqual(legal_agent.run_pending(), ["complete"])
        self.assertEqual(len(self.details(review)["findings"]), 4)


if __name__ == "__main__":
    unittest.main()
