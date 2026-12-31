"""Benchmark mit Frontier-Modellen: Anfragen an alle Anbieter, Kostengrenze, Störungen und Vergleich. Die Anbieter sind nachgestellt."""
import json
import threading
import unittest
from contextlib import contextmanager
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from model_server import switch_on
from test_ki_agent import AgentCase, solve
from test_urteilsvorhersage import PredictionCase, guess, stock
from backend.database import legal_store, measurement_store
from backend.jobs import ai_benchmark, case_sets, legal_prediction, measurements
from backend.jobs.models import external, official, own_server, transport
from backend.jobs.models.provider import Provider
from backend.modules.ai import requests
from backend.modules.ai.measurement import ATTEMPTS
from backend.modules.ai.contract import ModelSettings, ModelUnavailable, NotSent, Unusable
from backend.modules.law_compliance_reporting.legal import agent, benchmark, model_cases, prediction

KEYS = {"ANTHROPIC_API_KEY": "test-a", "ANTHROPIC_AUTH_TOKEN": "", "OPENAI_API_KEY": "test-o", "GEMINI_API_KEY": "test-g", "MISTRAL_API_KEY": "test-m"}
INSTALLED = all(item.installed for item in external.PROVIDERS.values())  # In der CI immer, siehe requirements-test.txt
CLAUDE, GPT, GEMINI, MISTRAL = EACH = [next(model for model in external.MODELS if model.provider == provider) for provider in ("anthropic", "openai", "google", "mistral")]


class Providers:
    """Alle Schnittstellen auf einem Server. ``reply`` erhält die Anfrage im Aufbau des eigenen Modellservers."""

    def __init__(self, reply):
        self.reply, self.requests, self.failures, self.change = reply, [], [], lambda answer: answer

    def answer(self, provider, body):
        name = body["model"]
        if provider == "anthropic":
            messages = [{"role": "system", "content": body["system"]}, *body["messages"]]
        elif provider == "openai":
            messages = [{"role": "system", "content": body["instructions"]}, *body["input"]]
        elif provider == "google":
            messages = [{"role": "system", "content": body["system_instruction"]}, *({"role": step["type"], "content": step["content"][0]["text"]} for step in body["input"])]
        else:
            messages = body["messages"]
        text = json.dumps(self.reply({"messages": messages}), ensure_ascii=False)
        return {
            "anthropic": {"model": name, "stop_reason": "end_turn", "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": text}], "usage": {"input_tokens": 1000, "output_tokens": 500}},
            "openai": {"model": name + "-2026-12-11", "status": "completed", "output": [{"type": "reasoning"}, {"type": "message", "content": [{"type": "output_text", "text": text}]}],
                       "usage": {"input_tokens": 1000, "output_tokens": 500}},
            "google": {"model": "models/" + name, "status": "completed", "steps": [{"type": "thought"}, {"type": "model_output", "content": [{"type": "text", "text": text}]}],
                       "usage": {"total_input_tokens": 1000, "total_output_tokens": 100, "total_thought_tokens": 400}},
            "mistral": {"model": name, "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": [
                {"type": "thinking", "thinking": [{"type": "text", "text": "Hm"}]}, {"type": "text", "text": text}]}}], "usage": {"prompt_tokens": 1000, "completion_tokens": 500}},
        }[provider]


def _plain(provider, body):
    """Ersetzt die Pakete der Anbieter, wo sie nicht installiert sind. Der Schlüssel zählt dann nicht mit."""
    return transport.exchange(provider.url, {}, body, 30)


@contextmanager
def without_packages():
    if INSTALLED:
        yield
        return
    with patch.object(Provider, "installed", True), patch.object(official, "exchange", _plain):
        yield


@contextmanager
def providers(reply=solve):
    state = Providers(reply)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state.requests.append((self.path, dict(self.headers), body))
            status, found = state.failures.pop(0) if state.failures else (200, None)
            content = json.dumps(state.change(state.answer(self.path.split("/")[1], body)) if found is None else found).encode()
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
    local = {name: replace(item, url=f"http://127.0.0.1:{server.server_port}/{name}") for name, item in external.PROVIDERS.items()}
    try:
        with patch.dict(external.PROVIDERS, local), patch.dict("os.environ", KEYS), without_packages():
            switch_on("external")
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
    REQUEST = requests.Request(({"role": "system", "content": "Regel"}, {"role": "user", "content": "{}"}), requests.object_schema(items=agent._choices(("a",), 3), empty=agent._choices((), 0)), None)

    def access(self, limit=10):
        self.waits = []
        return external.Access(limit, self.waits.append)

    def test_requests_follow_every_interface(self):
        with providers(lambda body: {"a": 1}) as server:
            access = self.access()
            for model in EACH:
                with self.subTest(model.name):
                    self.assertEqual((access.ask(model, self.REQUEST).content, access.ask(model, self.REQUEST).usage[:2]), ({"a": 1}, (1000, 500)))
            claude, gpt, gemini, mistral = (server.requests[number][2] for number in (0, 2, 4, 6))
        self.assertEqual((claude["system"], claude["messages"], claude["output_config"]["effort"]), ("Regel", [{"role": "user", "content": "{}"}], "high"))
        self.assertNotIn("maxItems", json.dumps(claude))
        self.assertEqual([item["description"] for item in claude["output_config"]["format"]["schema"]["properties"].values()], ["Höchstens 3 Einträge.", "Bleibt leer."])
        self.assertEqual((gpt["store"], gpt["text"]["format"]["strict"], gpt["text"]["format"]["schema"]), (False, True, self.REQUEST.schema))
        self.assertEqual((gemini["store"], gemini["generation_config"], gemini["response_format"]["schema"]), (False, {"max_output_tokens": 20_000, "thinking_level": "high"}, self.REQUEST.schema))
        self.assertEqual((mistral["reasoning_effort"], mistral["response_format"]["json_schema"]["schema"]), ("high", self.REQUEST.schema))
        self.assertFalse({"temperature", "seed", "tools", "fallbacks"} & (claude.keys() | gpt.keys() | gemini.keys() | mistral.keys()))
        self.assertAlmostEqual(access.spent, 2 * sum(benchmark.cost(model.prices, 1000, 500) for model in EACH))

    def test_every_model_is_reachable(self):
        self.assertEqual({name: sum(model.provider == name for model in external.MODELS) for name in external.PROVIDERS}, dict.fromkeys(external.PROVIDERS, 2))
        with providers(lambda body: {}) as server:
            for model in external.MODELS:
                self.access().ask(model, self.REQUEST)
            self.assertEqual("reasoning_effort" in server.requests[-1][2], bool(external.MODELS[-1].effort))

    def test_a_second_try_repeats_the_conversation(self):
        roles = []
        with providers(lambda body: roles.append([item["role"] for item in body["messages"]]) or {}):
            for model in EACH:
                self.access().ask(model, self.REQUEST.again({"a": 2}, ["falsch"]))
        self.assertEqual(roles, [["system", "user", "assistant", "user"]] * 2 + [["system", "user_input", "model_output", "user_input"]] + [["system", "user", "assistant", "user"]])

    @unittest.skipUnless(INSTALLED, "Pakete der Anbieter fehlen")
    def test_official_packages_send_key_and_agreed_headers_only(self):
        with providers(lambda body: {}) as server:
            for model in EACH:
                self.access().ask(model, self.REQUEST)
            found = [(path, {name.lower(): value for name, value in headers.items()}) for path, headers, _ in server.requests]
            with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "", "ANTHROPIC_AUTH_TOKEN": "kurz", "ANTHROPIC_BASE_URL": "http://127.0.0.1:1", "OPENAI_BASE_URL": "http://127.0.0.1:1", "HTTPS_PROXY": "http://127.0.0.1:1", "HTTP_PROXY": "http://127.0.0.1:1"}):
                for model in EACH:
                    self.access().ask(model, self.REQUEST)
            token = {name.lower(): value for name, value in server.requests[4][1].items()}
        self.assertEqual([path for path, _ in found], ["/anthropic/v1/messages", "/openai/responses", "/google/v1beta/interactions", "/mistral/v1/chat/completions"])
        self.assertEqual([found[0][1]["authorization"], found[0][1]["anthropic-version"], found[1][1]["authorization"], found[2][1]["x-goog-api-key"], found[3][1]["authorization"]],
                         ["Bearer test-a", "2026-10-21", "Bearer test-o", "test-g", "Bearer test-m"])
        self.assertEqual(token["authorization"], "Bearer kurz")

    @unittest.skipUnless(INSTALLED, "Pakete der Anbieter fehlen")
    def test_redirects_are_not_followed(self):
        with providers(lambda body: {}) as server:
            for model in EACH:
                server.failures, before = [(302, {})], len(server.requests)
                with self.subTest(model.name):
                    self.assertRaisesRegex(ModelUnavailable, "Status 302", self.access().ask, model, self.REQUEST)
                    self.assertEqual(len(server.requests), before + 1)

    def test_missing_access_and_missing_package(self):
        with patch.dict("os.environ", dict.fromkeys(KEYS, "")):
            for model, name in zip(EACH, ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "MISTRAL_API_KEY"), strict=True):
                self.assertRaisesRegex(ModelSettings, name, self.access().check, model)
        with patch.dict("os.environ", KEYS), patch.object(Provider, "installed", False):
            access = self.access()
            self.assertRaisesRegex(ModelSettings, "requirements-ai.txt", access.check, MISTRAL)
            self.assertRaises(NotSent, access.ask, MISTRAL, self.REQUEST)
            self.assertEqual(access.spent, 0)
        broken = replace(external.PROVIDERS["mistral"], package="gibt_es_nicht")
        self.assertRaisesRegex(NotSent, "gibt_es_nicht", official.exchange, broken, {})

    def test_unusable_answers_cost_money_and_name_the_reason(self):
        cut = {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}
        refused = {"output": [{"type": "message", "content": [{"type": "refusal", "refusal": "Nein"}]}]}
        ended = lambda reason: {"choices": [{"index": 0, "finish_reason": reason, "message": {"role": "assistant", "content": "{"}}]}
        for model, change, text in ((CLAUDE, {"stop_reason": "max_tokens"}, "abgeschnitten"), (CLAUDE, {"stop_reason": "refusal"}, "verweigert"), (CLAUDE, {"stop_reason": "schema_enforcement_failed"}, "Schema"),
                                    (CLAUDE, {"content": [{"type": "text", "text": "{"}]}, "gültiges JSON"), (GPT, cut, "abgeschnitten"), (GPT, refused, "verweigert"),
                                    (GEMINI, {"status": "incomplete"}, "abgeschnitten"), (GEMINI, {"status": "failed"}, "verweigert"), (GEMINI, {"steps": []}, "gültiges JSON"),
                                    (MISTRAL, ended("length"), "abgeschnitten"), (MISTRAL, ended("error"), "unerwartet"), (MISTRAL, ended("stop"), "gültiges JSON")):
            with self.subTest(text, model=model.name), providers(lambda body: {}) as server:
                server.change, access = lambda answer: answer | change, self.access()
                with self.assertRaisesRegex(Unusable, text) as caught:
                    access.ask(model, self.REQUEST)
                self.assertEqual((caught.exception.usage[:2], access.spent > 0), ((1000, 500), True))

    def test_every_provider_fails_in_the_same_way(self):
        busy, denied = (529, {"error": {"type": "overloaded_error", "message": "test-a"}}), (401, {"error": {"code": "invalid_api_key", "message": "test-a test-o test-g test-m"}})
        with providers(lambda body: {}) as server:
            for model in EACH:
                with self.subTest(model.name):
                    access, before = self.access(), len(server.requests)
                    server.failures = [busy, (429, {})]
                    access.ask(model, self.REQUEST)
                    self.assertEqual((len(server.requests) - before, self.waits[0]), (3, 7))
                    server.failures = [denied]
                    with self.assertRaisesRegex(ModelUnavailable, "Status 401") as caught:
                        access.ask(model, self.REQUEST)
                    self.assertNotIn("test-", str(caught.exception))
                    paid = benchmark.cost(model.prices, 1000, 500)
                    self.assertAlmostEqual(access.spent, paid)
                    for answer, price in (({"model": "anderes-modell"}, paid), ({"usage": {}}, access.worst(model, self.REQUEST))):
                        server.change, before = lambda found: found | answer, access.spent
                        self.assertRaises(ModelUnavailable, access.ask, model, self.REQUEST)
                        self.assertAlmostEqual(access.spent - before, price)
                    server.change = lambda found: ["?"]
                    self.assertRaisesRegex(ModelUnavailable, "unbekannten Aufbau", access.ask, model, self.REQUEST)
                    server.change = lambda found: found

    def test_failures_of_the_provider_are_not_failures_of_the_model(self):
        with providers(lambda body: {}) as server:
            access, busy = self.access(), (529, {"error": {"type": "overloaded_error"}})
            server.failures = [busy, (429, {})]
            access.ask(CLAUDE, self.REQUEST)
            self.assertEqual((len(server.requests), self.waits[0]), (3, 7))
            server.failures = [busy] * 9
            self.assertRaisesRegex(ModelUnavailable, r"Anthropic antwortet mit Status 529 \(overloaded_error\)", access.ask, CLAUDE, self.REQUEST)
            server.failures, before = [(401, {"error": {"code": "invalid_api_key", "message": "Incorrect key test-o"}})], len(server.requests)
            with self.assertRaises(ModelUnavailable) as caught:
                access.ask(GPT, self.REQUEST)
            self.assertEqual((len(server.requests) - before, "test-o" in str(caught.exception), "invalid_api_key" in str(caught.exception)), (1, False, True))
            self.assertAlmostEqual(access.spent, benchmark.cost(CLAUDE.prices, 1000, 500))
            for change in ({"model": "claude-haiku-5-5"}, {"model": None}, {"usage": {}}, {"content": None}):
                server.change = lambda answer: answer | change
                with self.subTest(change), self.assertRaises(ModelUnavailable):
                    access.ask(CLAUDE, self.REQUEST)

    def test_limit_covers_the_worst_case(self):
        with providers(lambda body: {}) as server:
            access = self.access(0.42)
            access.ask(CLAUDE, self.REQUEST)
            self.assertRaisesRegex(external.BudgetReached, "Kostengrenze: 0.01 von 0.42", access.ask, CLAUDE, self.REQUEST)
            self.assertEqual(len(server.requests), 1)
        access = self.access()
        with patch.dict("os.environ", KEYS), patch.object(Provider, "installed", True), patch.object(official, "exchange", side_effect=ModelUnavailable("Zeit abgelaufen")):
            self.assertRaises(ModelUnavailable, access.ask, CLAUDE, self.REQUEST)
        self.assertGreater(access.spent, 0.4)  # Eine Anfrage ohne Antwort kann berechnet sein.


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
        for application in case_sets.AREAS:
            measurements.measure(application, own_server.configured(), actor="tina")
        with providers() as server:
            status, said = command("--max-cost", "50", "--models", f"{CLAUDE.name},{GPT.name}")
        self.assertEqual((status, len(server.requests)), (0, 32), said)
        self.assertNotIn("test-a", said)
        rows = measurements.rankings()["legal-review"]
        self.assertEqual([(row["kind"], row["yardstick"], row["correct"] == 1) for row in rows], [("reference", True, True), ("reference", False, True), ("candidate", False, False)])
        self.assertEqual((rows[0]["cost_usd"], rows[2]["cost_usd"], rows[2]["gap"]["better"], rows[2]["gap"]["worse"] > 5, rows[2]["gap"]["clear"]), (0.182, None, 0, True, True))
        self.assertEqual({state["id"] for state in measurement_store.releases("legal-review", case_sets.basis("legal-review")).values()}, {"none"})
        with patch.object(model_cases, "VERSION", "x"):
            self.assertEqual(measurements.rankings(), dict.fromkeys(case_sets.APPLICATIONS, []))

    def test_a_constant_answer_scores_badly(self):
        with providers(lambda body: {}) as server:
            command("--max-cost", "50", "--models", GPT.name)
            self.assertEqual(len(server.requests), 16 * ATTEMPTS)
        self.assertEqual(measurements.rankings()["legal-review"][0]["correct"], 0)

    def test_a_reached_limit_interrupts_and_the_next_command_goes_on(self):
        with providers() as server:
            status, said = command("--max-cost", "0.5", "--models", CLAUDE.name)
            self.assertEqual((status, "Kostengrenze" in said, "Verbraucht" in said, measurements.rankings()["legal-review"]), (1, True, True, []))
            before = len(server.requests)
            self.assertEqual((command("--max-cost", "50", "--models", CLAUDE.name)[0], len(server.requests), before > 0), (0, 16, True))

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
        rows = legal_store.prediction_ranking()
        self.assertEqual([(row["kind"], row["cases"], row["gap"] and row["gap"]["cases"]) for row in rows], [("reference", 6, None), ("candidate", 6, 6)] if rows[0]["yardstick"] else
                         [("candidate", 6, 6), ("reference", 6, None)])
        reference = next(row for row in rows if row["kind"] == "reference")
        self.assertEqual((reference["cost_usd"], reference["after"]["cases"]), (benchmark.cost(CLAUDE.prices, 6000, 3000), 0))
        self.assertEqual(legal_store.prediction_runs()[0]["kind"], "reference")
        with patch.object(prediction, "RULESET", "neu"):
            self.assertEqual(legal_store.prediction_ranking(), [])


del AgentCase, PredictionCase

if __name__ == "__main__":
    unittest.main()
