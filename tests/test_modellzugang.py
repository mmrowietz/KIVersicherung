"""Gemeinsamer Modellzugang: Datenklassen, verbotene Wege, Protokoll ohne Texte und einziger Weg zu den Modellen."""
import json
import os
import re
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from model_server import LABEL, NAME, FakeModel, serve
from test_ki_agent import AgentCase, finding
from test_ki_benchmark import CLAUDE, GPT, providers
from backend.database import ai_store
from backend.jobs import legal_agent
from backend.jobs.models import external, gateway, own_server
from backend.modules.ai import register, rules
from backend.modules.ai.contract import ModelSettings, ModelUnavailable, NotAllowed, Unusable
from backend.modules.law_compliance_reporting.legal import agent

SECRET = "Geheimer Wortlaut"
REQUEST = agent.Request(({"role": "system", "content": "Regel"}, {"role": "user", "content": SECRET}), {"type": "object"}, None)
BACKEND = Path(__file__).resolve().parents[1] / "backend"


class RuleTests(unittest.TestCase):
    def test_every_data_class_on_every_place(self):
        allowed = {(data_class, place) for data_class in register.DATA_CLASSES for place in register.PLACES
                   if not rules.refusal(register.Application("x", "x", data_class, measuring=True), register.Path("x", "x", place))}
        self.assertEqual(allowed, {("public", "own"), ("public", "rented"), ("public", "external"), ("internal", "own"), ("internal", "rented"), ("customer", "own")})

    def test_unknown_is_refused(self):
        known = register.APPLICATIONS["legal-review"]
        self.assertTrue(rules.refusal(known, None))
        self.assertTrue(rules.refusal(known, register.Path("x", "x", "mond")))
        self.assertTrue(rules.refusal(register.Application("x", "x", ""), register.PATHS["own"]))

    def test_register_is_complete(self):
        for item in register.APPLICATIONS.values():
            self.assertIn(item.data_class, register.DATA_CLASSES)
        self.assertEqual({item.place for item in register.PATHS.values()}, set(register.PLACES))
        self.assertLessEqual({model.path for model in external.MODELS} | set(own_server.PLACES), set(register.PATHS))
        self.assertLessEqual(set(legal_agent.APPLICATIONS.values()), set(register.APPLICATIONS))


class GatewayTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        setting = patch.dict(os.environ, {"KIV_DATA_DIR": folder.name, "KIV_MODEL_LOCATION": ""})
        setting.start()
        self.addCleanup(setting.stop)

    def test_every_application_tries_every_external_path(self):
        with providers(lambda body: {}) as server:
            for application in register.APPLICATIONS.values():
                for model in (CLAUDE, GPT):
                    access, before = external.Access(10), len(server.requests)
                    with self.subTest(application.id, path=model.path):
                        if application.measuring:
                            gateway.channel(application.id, access).ask(model, REQUEST)
                        else:
                            self.assertRaises(NotAllowed, gateway.channel(application.id, access).ask, model, REQUEST)
                        self.assertEqual((len(server.requests) - before, bool(ai_store.calls()[0]["allowed"])), (int(application.measuring), application.measuring))
        refused = [row for row in ai_store.calls() if not row["allowed"]]
        self.assertEqual((len(refused), {row["outcome"] for row in refused}, all(row["reason"] for row in refused)), (4, {None}, True))

    def test_customer_data_needs_a_declared_own_machine(self):
        claims = {"claims": register.Application("claims", "Schaden", "customer"), "injury": register.Application("injury", "Personenschaden", "health")}
        with patch.dict(register.APPLICATIONS, claims):
            for name, place, sent in (("claims", "", 0), ("claims", "rented", 0), ("claims", "own", 1), ("injury", "own", 0)):
                with self.subTest(name, place=place), serve(FakeModel(lambda body: {}), KIV_MODEL_LOCATION=place) as server:
                    channel, model = gateway.channel(name, own_server), own_server.configured()
                    channel.ask(model, REQUEST) if sent else self.assertRaises(NotAllowed, channel.ask, model, REQUEST)
                    self.assertEqual(len(server.requests), sent)
        with patch.dict(os.environ, {"KIV_MODEL_URL": "http://127.0.0.1:1/v1", "KIV_MODEL_NAME": "m", "KIV_MODEL_VERSION": "1", "KIV_MODEL_LOCATION": "keller"}):
            self.assertRaises(ModelSettings, own_server.configured)

    def test_an_application_needs_an_entry(self):
        self.assertRaises(LookupError, gateway.channel, "unbekannt", own_server)
        self.assertRaises(TypeError, gateway.channel)

    def test_log_names_effort_but_no_text(self):
        with serve(FakeModel(lambda body: {"antwort": SECRET})) as server:
            channel, model = gateway.channel("legal-review", own_server), own_server.configured()
            channel.ask(model, REQUEST)
            server.finish = "length"
            self.assertRaises(Unusable, channel.ask, model, REQUEST)
            server.status = 503
            self.assertRaises(ModelUnavailable, channel.ask, model, REQUEST)
        rows = ai_store.calls()
        self.assertEqual([(row["outcome"], row["prompt_tokens"], row["cost_usd"]) for row in rows], [("unavailable", 0, None), ("unusable", 100, None), ("answered", 100, None)])
        self.assertEqual((rows[0]["model"], rows[0]["data_class"], rows[0]["path"], rows[0]["ruleset"], len({row["input_hash"] for row in rows})), (LABEL, "internal", "rented", rules.RULESET, 1))
        self.assertNotIn(SECRET.encode(), ai_store.ai_path().read_bytes())

    def test_external_calls_name_costs_and_the_served_model(self):
        with providers(lambda body: {}) as server:
            channel = gateway.channel("legal-prediction", external.Access(0.84))
            channel.ask(CLAUDE, REQUEST)
            self.assertRaises(external.BudgetReached, channel.ask, CLAUDE, REQUEST)
            server.change = lambda answer: answer | {"model": "claude-haiku-5-5"}
            self.assertRaises(ModelUnavailable, gateway.channel("legal-prediction", external.Access(10)).ask, CLAUDE, REQUEST)
        rows = ai_store.calls()
        paid = external.cost(CLAUDE.prices, 1000, 500)
        self.assertEqual([(row["outcome"], row["cost_usd"]) for row in rows], [("unavailable", paid), ("not_sent", 0), ("answered", paid)])
        self.assertEqual((rows[2]["served_model"], rows[2]["path"]), (CLAUDE.name, "anthropic"))
        self.assertNotIn(b"test-a", ai_store.ai_path().read_bytes())

    def test_without_a_log_entry_nothing_is_sent(self):
        with serve(FakeModel(lambda body: {})) as server, patch.object(ai_store, "begin_call", side_effect=sqlite3.OperationalError("voll")):
            self.assertRaises(sqlite3.OperationalError, gateway.channel("legal-review", own_server).ask, own_server.configured(), REQUEST)
            self.assertEqual(server.requests, [])

    def test_simultaneous_calls_are_all_logged(self):
        with serve(FakeModel(lambda body: {})):
            channel, model = gateway.channel("legal-review", own_server), own_server.configured()
            threads = [threading.Thread(target=channel.ask, args=(model, REQUEST)) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual([row["outcome"] for row in ai_store.calls()], ["answered"] * 8)

    def test_entries_are_final(self):
        self.assertEqual(ai_store.calls(), [])
        self.assertFalse(ai_store.ai_path().exists())  # Lesen legt keine Datei an.
        refused = ai_store.begin_call("x", "customer", "openai", "m", "r", "Verboten", "0" * 64, "2026-12-31T10:00:00+00:00")
        self.assertRaisesRegex(sqlite3.IntegrityError, "kein Ergebnis", ai_store.finish_call, refused, "answered", "2026-12-31T10:00:00+00:00")
        with closing(sqlite3.connect(ai_store.ai_path())) as db:
            for statement in ("UPDATE ai_calls SET allowed = 1, reason = ''", "DELETE FROM ai_calls"):
                self.assertRaisesRegex(sqlite3.IntegrityError, "nicht geändert", db.execute, statement)


class AgentLogTests(AgentCase):
    def test_orders_are_logged_as_internal_and_never_leave(self):
        self.passed()
        review = self.small()
        self.order_agent(f"reviews/{review}/agent")
        self.assertEqual(legal_agent.run_pending(), ["complete"])
        row = ai_store.calls()[0]
        self.assertEqual((row["application"], row["data_class"], row["outcome"]), ("legal-review", "internal", "answered"))
        work = legal_agent._Work(legal_agent.legal_store.next_agent_order() or {"id": 1, "task": "review"}, CLAUDE)
        with providers() as server:
            self.assertRaises(NotAllowed, work.channel.ask, CLAUDE, REQUEST)
            self.assertEqual(server.requests, [])


class ArchitectureTests(unittest.TestCase):
    def test_only_the_gateway_reaches_the_adapters(self):
        inside = BACKEND / "jobs" / "models"
        for file in BACKEND.rglob("*.py"):
            if inside in file.parents:
                continue
            with self.subTest(file.relative_to(BACKEND)):
                text = file.read_text()
                self.assertIsNone(re.search(r"models(\.| import .*)(transport|anthropic|openai|provider)\b|(own_server|external|access|adapter)\.ask\(|chat/completions|api\.(anthropic|openai)\.com", text))

    def test_the_module_knows_neither_network_nor_database(self):
        for file in (BACKEND / "modules" / "ai").glob("*.py"):
            self.assertIsNone(re.search(r"^(from|import) .*(database|jobs|urllib|http|sqlite3|law_compliance)", file.read_text(), re.M), file.name)


del AgentCase

if __name__ == "__main__":
    unittest.main()
