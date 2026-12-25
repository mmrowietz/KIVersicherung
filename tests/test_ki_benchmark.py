"""Benchmark mit Frontier-Modellen: Anfragen an beide Anbieter, Kostengrenze, Störungen und Vergleich. Die Anbieter sind nachgestellt."""
import json
import threading
import unittest
from contextlib import contextmanager
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from test_ki_agent import AgentCase, solve
from test_urteilsvorhersage import PredictionCase, guess, stock
from backend.database import legal_store
from backend.jobs import ai_benchmark, legal_agent, legal_model, legal_prediction, reference_models
from backend.modules.law_compliance_reporting.legal import agent, benchmark, model_cases, prediction

KEYS = {"ANTHROPIC_API_KEY": "test-a", "ANTHROPIC_AUTH_TOKEN": "", "OPENAI_API_KEY": "test-o"}
CLAUDE, GPT = (next(model for model in reference_models.MODELS if model.provider == provider) for provider in ("anthropic", "openai"))


class Providers:
    """Beide Schnittstellen auf einem Server. ``reply`` erhält die Anfrage im Aufbau des eigenen Modellservers."""

    def __init__(self, reply):
        self.reply, self.requests, self.failures, self.change = reply, [], [], lambda answer: answer

    def answer(self, path, body):
        system, messages = (body["system"], body["messages"]) if path == "/anthropic" else (body["instructions"], body["input"])
        text = json.dumps(self.reply({"messages": [{"role": "system", "content": system}, *messages]}), ensure_ascii=False)
        if path == "/anthropic":
            return {"model": body["model"], "stop_reason": "end_turn", "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": text}], "usage": {"input_tokens": 1000, "output_tokens": 500}}
        return {"model": body["model"] + "-2026-12-11", "status": "completed", "output": [{"type": "reasoning"}, {"type": "message", "content": [{"type": "output_text", "text": text}]}],
                "usage": {"input_tokens": 1000, "output_tokens": 500}}


@contextmanager
def providers(reply=solve):
    state = Providers(reply)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state.requests.append((self.path, dict(self.headers), body))
            status, found = state.failures.pop(0) if state.failures else (200, None)
            content = json.dumps(state.change(state.answer(self.path, body)) if found is None else found).encode()
            self.send_response(status)
            self.send_header("Retry-After", "7")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    local = {name: replace(item, url=f"http://127.0.0.1:{server.server_port}/{name}") for name, item in reference_models.PROVIDERS.items()}
    try:
        with patch.dict(reference_models.PROVIDERS, local), patch.dict("os.environ", KEYS):
            yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def command(*arguments):
    said = []
    with patch("builtins.print", lambda text="", **_: said.append(str(text))):
        return ai_benchmark.main(list(arguments)), "\n".join(said)


class ComparisonTests(unittest.TestCase):
    def test_only_differing_cases_count(self):
        cases = range(20)
        good, bad, one = ({case: value(case) for case in cases} for value in (lambda _: True, lambda case: case >= 6, lambda case: case != 0))
        self.assertEqual(benchmark.pairs(bad, good), {"cases": 20, "better": 0, "worse": 6, "clear": True})
        self.assertEqual(benchmark.pairs(good, bad)["better"], 6)
        self.assertFalse(benchmark.pairs(one, good)["clear"])
        self.assertFalse(benchmark.pairs({case: case >= 5 for case in cases}, good)["clear"])  # 5 zu 0 kann Zufall sein (6 %)
        self.assertEqual(benchmark.pairs(good, good), {"cases": 20, "better": 0, "worse": 0, "clear": False})

    def test_newest_result_per_model_and_best_reference(self):
        entry = lambda model, kind, *right: {"model": model, "kind": kind, "correct": sum(right) / len(right), "answers": dict(enumerate(right))}
        rows = benchmark.ranking([entry("eigen", "candidate", True, True), entry("eigen", "candidate", False, False), entry("a", "reference", True, False), entry("b", "reference", False, False)])
        self.assertEqual([(row["model"], row["correct"], row["yardstick"]) for row in rows], [("eigen", 1.0, False), ("a", 0.5, True), ("b", 0.0, False)])
        self.assertEqual((rows[0]["gap"]["better"], rows[1]["gap"], "answers" in rows[0]), (1, None, False))
        self.assertIsNone(benchmark.ranking([entry("eigen", "candidate", True)])[0]["gap"])

    def test_cost(self):
        self.assertEqual(benchmark.cost((8.0, 40.0), 1_000_000, 100_000), 12.0)


class AccessTests(unittest.TestCase):
    REQUEST = agent.Request(({"role": "system", "content": "Regel"}, {"role": "user", "content": "{}"}), agent._object(items=agent._choices(("a",), 3), empty=agent._choices((), 0)), None)

    def access(self, limit=10):
        self.waits = []
        return reference_models.Access(limit, self.waits.append)

    def test_requests_follow_both_interfaces(self):
        with providers(lambda body: {"a": 1}) as server:
            access = self.access()
            for model in (CLAUDE, GPT):
                self.assertEqual((access.ask(model, self.REQUEST).content, access.ask(model, self.REQUEST).usage[:2]), ({"a": 1}, (1000, 500)))
            (_, headers, claude), (_, other, gpt) = server.requests[0], server.requests[2]
        self.assertEqual((headers["X-Api-Key"], headers["Anthropic-Version"], claude["system"], claude["messages"]), ("test-a", "2026-10-21", "Regel", [{"role": "user", "content": "{}"}]))
        self.assertNotIn("maxItems", json.dumps(claude))
        self.assertEqual([item["description"] for item in claude["output_config"]["format"]["schema"]["properties"].values()], ["Höchstens 3 Einträge.", "Bleibt leer."])
        self.assertEqual((other["Authorization"], gpt["store"], gpt["text"]["format"]["strict"], gpt["text"]["format"]["schema"]), ("Bearer test-o", False, True, self.REQUEST.schema))
        self.assertFalse({"temperature", "seed", "tools", "fallbacks"} & (claude.keys() | gpt.keys()))
        self.assertAlmostEqual(access.spent, 2 * sum(benchmark.cost(model.prices, 1000, 500) for model in (CLAUDE, GPT)))

    def test_token_instead_of_key_and_missing_access(self):
        with providers(lambda body: {}) as server, patch.dict("os.environ", {"ANTHROPIC_API_KEY": "", "ANTHROPIC_AUTH_TOKEN": "kurz"}):
            self.access().ask(CLAUDE, self.REQUEST)
            self.assertEqual((server.requests[0][1]["Authorization"], "X-Api-Key" in server.requests[0][1]), ("Bearer kurz", False))
        with patch.dict("os.environ", dict.fromkeys(KEYS, "")):
            self.assertRaisesRegex(legal_model.ModelSettings, "OPENAI_API_KEY", self.access().check, GPT)

    def test_unusable_answers_cost_money_and_name_the_reason(self):
        cut = {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}
        refused = {"output": [{"type": "message", "content": [{"type": "refusal", "refusal": "Nein"}]}]}
        for model, change, text in ((CLAUDE, {"stop_reason": "max_tokens"}, "abgeschnitten"), (CLAUDE, {"stop_reason": "refusal"}, "verweigert"), (CLAUDE, {"stop_reason": "schema_enforcement_failed"}, "Schema"),
                                    (CLAUDE, {"content": [{"type": "text", "text": "{"}]}, "gültiges JSON"), (GPT, cut, "abgeschnitten"), (GPT, refused, "verweigert")):
            with self.subTest(text, model=model.name), providers(lambda body: {}) as server:
                server.change, access = lambda answer: answer | change, self.access()
                with self.assertRaisesRegex(legal_model.Unusable, text) as caught:
                    access.ask(model, self.REQUEST)
                self.assertEqual((caught.exception.usage[:2], access.spent > 0), ((1000, 500), True))

    def test_failures_of_the_provider_are_not_failures_of_the_model(self):
        with providers(lambda body: {}) as server:
            access, busy = self.access(), (529, {"error": {"type": "overloaded_error"}})
            server.failures = [busy, (429, {})]
            access.ask(CLAUDE, self.REQUEST)
            self.assertEqual((len(server.requests), self.waits[0]), (3, 7))
            server.failures = [busy] * 9
            self.assertRaisesRegex(legal_model.ModelUnavailable, r"Anthropic antwortet mit Status 529 \(overloaded_error\)", access.ask, CLAUDE, self.REQUEST)
            server.failures, before = [(401, {"error": {"code": "invalid_api_key", "message": "Incorrect key test-o"}})], len(server.requests)
            with self.assertRaises(legal_model.ModelUnavailable) as caught:
                access.ask(GPT, self.REQUEST)
            self.assertEqual((len(server.requests) - before, "test-o" in str(caught.exception), "invalid_api_key" in str(caught.exception)), (1, False, True))
            self.assertAlmostEqual(access.spent, benchmark.cost(CLAUDE.prices, 1000, 500))
            for change in ({"model": "claude-haiku-5-5"}, {"model": None}, {"usage": {}}, {"content": None}):
                server.change = lambda answer: answer | change
                with self.subTest(change), self.assertRaises(legal_model.ModelUnavailable):
                    access.ask(CLAUDE, self.REQUEST)

    def test_limit_covers_the_worst_case(self):
        with providers(lambda body: {}) as server:
            access = self.access(0.84)
            access.ask(CLAUDE, self.REQUEST)
            self.assertRaisesRegex(reference_models.BudgetReached, "Kostengrenze: 0.03 von 0.84", access.ask, CLAUDE, self.REQUEST)
            self.assertEqual(len(server.requests), 1)
        access = self.access()
        with patch.dict("os.environ", KEYS), patch.object(legal_model, "exchange", side_effect=legal_model.ModelUnavailable("Zeit abgelaufen")):
            self.assertRaises(legal_model.ModelUnavailable, access.ask, CLAUDE, self.REQUEST)
        self.assertGreater(access.spent, 0.8)  # Eine Anfrage ohne Antwort kann berechnet sein.


class AgentBenchmarkTests(AgentCase):
    def test_nothing_is_sent_without_a_limit(self):
        with providers() as server:
            status, said = command("--task", "agent")
            self.assertEqual((status, server.requests, "Nichts gesendet" in said, "erfundene" in said), (0, [], True, True))
            with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
                self.assertIn("Zugang fehlt (OPENAI_API_KEY)", command()[1])
                self.assertEqual((command("--max-cost", "50")[0], server.requests), (1, []))  # Fehlt ein Zugang, beginnt auch das andere Modell nicht.

    def test_references_are_the_yardstick_but_never_released(self):
        self.model.reply = lambda body: solve(body) | {"result": "fulfilled"} if "pruefpunkt" in body["messages"][1]["content"] else solve(body)
        legal_agent.measure(legal_model.configured())
        with providers() as server:
            status, said = command("--max-cost", "50", "--models", f"{CLAUDE.name},{GPT.name}")
        self.assertEqual((status, len(server.requests)), (0, 32), said)
        self.assertNotIn("test-a", said)
        rows = self.send("agent")[1]["benchmarks"]["agent"]
        self.assertEqual([(row["kind"], row["yardstick"], row["correct"] == 1) for row in rows], [("reference", True, True), ("reference", False, True), ("candidate", False, False)])
        self.assertEqual((rows[0]["cost_usd"], rows[2]["cost_usd"], rows[2]["gap"]["better"], rows[2]["gap"]["worse"] > 5, rows[2]["gap"]["clear"]), (0.448, None, 0, True, True))
        for name, version in ((CLAUDE.label.split(" · ")[0], CLAUDE.label.split(" · ")[1]),):
            with patch.dict("os.environ", {"KIV_MODEL_NAME": name, "KIV_MODEL_VERSION": version}):
                self.assertFalse(legal_agent.status()["ready"])
        with patch.object(model_cases, "VERSION", "x"):
            self.assertEqual(legal_store.model_benchmarks()["agent"], [])

    def test_a_constant_answer_scores_badly(self):
        with providers(lambda body: {}) as server:
            command("--max-cost", "50", "--models", GPT.name)
            self.assertEqual(len(server.requests), 16 * model_cases.ATTEMPTS)
        self.assertEqual(legal_store.model_benchmarks()["agent"][0]["correct"], 0)

    def test_a_reached_limit_stores_no_half_result(self):
        with providers():
            status, said = command("--max-cost", "1", "--models", CLAUDE.name)
        self.assertEqual((status, "Kostengrenze" in said, "Verbraucht" in said, legal_store.model_checks()), (1, True, True, []))

    def test_arguments(self):
        with patch("sys.stderr"):
            for arguments in (("--max-cost", "0"), ("--max-cost", "nan"), ("--max-cost", "viel"), ("--models", "gpt-9"), ("--task", "schaden")):
                with self.subTest(arguments), self.assertRaises(SystemExit):
                    command(*arguments)


class PredictionBenchmarkTests(PredictionCase):
    def test_same_cases_resume_and_comparison(self):
        with providers(guess()) as server:
            self.assertEqual(command("--task", "prediction")[0], 1)
            stock()
            with patch("builtins.print"):
                legal_prediction.main(["--cases", "6"])
                legal_prediction.main([])
            self.assertIn("6 Fälle", command("--task", "prediction")[1])
            self.assertEqual((server.requests, self.rows("SELECT COUNT(*) FROM legal_prediction_runs")), ([], [(1,)]))
            server.failures = [(200, None)] * 2 + [(400, {"error": {"type": "invalid_request_error"}})]
            status, said = command("--task", "prediction", "--max-cost", "50", "--models", CLAUDE.name)
            self.assertEqual((status, "invalid_request_error" in said, len(server.requests)), (1, True, 3))
            status, said = command("--task", "prediction", "--max-cost", "50", "--models", CLAUDE.name)
            self.assertEqual((status, len(server.requests)), (0, 7), said)
            self.assertNotIn("GEHEIM", json.dumps([body for _, _, body in server.requests]))
        self.assertEqual(self.rows("SELECT kind, model, knowledge FROM legal_prediction_runs"), [("candidate", self.rows("SELECT model FROM legal_prediction_runs")[0][0], ""), ("reference", CLAUDE.label, CLAUDE.knowledge)])
        rows = legal_store.model_benchmarks()["prediction"]
        self.assertEqual([(row["kind"], row["cases"], row["gap"] and row["gap"]["cases"]) for row in rows], [("reference", 6, None), ("candidate", 6, 6)] if rows[0]["yardstick"] else
                         [("candidate", 6, 6), ("reference", 6, None)])
        reference = next(row for row in rows if row["kind"] == "reference")
        self.assertEqual((reference["cost_usd"], reference["after"]["cases"]), (benchmark.cost(CLAUDE.prices, 6000, 3000), 0))
        self.assertEqual(legal_store.prediction_runs()[0]["kind"], "reference")
        with patch.object(prediction, "RULESET", "neu"):
            self.assertEqual(legal_store.model_benchmarks()["prediction"], [])


del AgentCase, PredictionCase

if __name__ == "__main__":
    unittest.main()
