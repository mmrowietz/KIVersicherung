"""Gemeinsamer Modellzugang: Datenklassen, verbotene Wege, Protokoll ohne Texte und einziger Weg zu den Modellen."""
import json
import os
import re
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from api_client import USERS, request
from model_server import LABEL, NAME, FakeModel, assign, measured, serve, switch_on
from test_ki_agent import AgentCase, finding
from test_ki_benchmark import CLAUDE, EACH, KEYS, MISTRAL, providers
from backend.database import ai_store
from backend.database.own_files import OwnDatabase
from backend.jobs import case_sets, legal_agent, model_choices
from backend.jobs.models import external, gateway, own_server
from backend.modules.ai import register, rules
from backend.modules.ai.contract import ModelSettings, ModelUnavailable, NotAllowed, NotSent, Unusable
from backend.modules.law_compliance_reporting.legal import agent

SECRET = "Geheimer Wortlaut"
REQUEST = agent.Request(({"role": "system", "content": "Regel"}, {"role": "user", "content": SECRET}), {"type": "object"}, None)
BACKEND = Path(__file__).resolve().parents[1] / "backend"


class RuleTests(unittest.TestCase):
    def test_every_data_class_on_every_place(self):
        allowed = {(data_class, place) for data_class in register.DATA_CLASSES for place in register.PLACES
                   if not rules.refusal(register.Application("x", "x", data_class, measuring=True), register.Path("x", "x", place))}
        self.assertEqual(allowed, {("public", "own"), ("public", "rented"), ("public", "external"), ("internal", "own"), ("internal", "rented"), ("internal", "external"), ("customer", "own")})

    def test_internal_data_needs_a_release_for_external_paths_only(self):
        self.assertEqual({(data_class, path.id) for data_class in register.DATA_CLASSES for path in register.PATHS.values() if rules.needs_release(data_class, path)},
                         {("internal", path) for path in ("anthropic", "openai", "google", "mistral")})
        review = {"outcome": "released", "region": "EU", "valid_until": "2027-01-10"}
        self.assertEqual([rules.path_state(*values) for values in ((None, "EU", "2027-01-01"), (review, "EU", "2027-01-10"), (review, "EU", "2027-01-11"), (review, "USA", "2027-01-01"),
                                                                   (review | {"outcome": "revoked"}, "EU", "2027-01-01"))], ["none", "released", "expired", "expired", "revoked"])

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


class GatewayCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        setting = patch.dict(os.environ, {"KIV_DATA_DIR": folder.name, "KIV_MODEL_LOCATION": ""})
        setting.start()
        self.addCleanup(setting.stop)


class GatewayTests(GatewayCase):
    def test_every_application_tries_every_external_path(self):
        with providers(lambda body: {}) as server:
            for application in register.APPLICATIONS.values():
                for model in EACH:
                    access, before = external.Access(10), len(server.requests)
                    with self.subTest(application.id, path=model.path):
                        if application.measuring:
                            gateway.channel(application.id, access).ask(model, REQUEST)
                        else:
                            self.assertRaises(NotAllowed, gateway.channel(application.id, access).ask, model, REQUEST)
                        self.assertEqual((len(server.requests) - before, bool(ai_store.calls()[0]["allowed"])), (int(application.measuring), application.measuring))
        refused = [row for row in ai_store.calls() if not row["allowed"]]
        self.assertEqual((len(refused), {row["outcome"] for row in refused}, all(row["reason"] for row in refused)),
                         (len(EACH) * sum(not item.measuring for item in register.APPLICATIONS.values()), {None}, True))

    def test_customer_data_needs_a_declared_own_machine(self):
        claims = {"claims": register.Application("claims", "Schaden", "customer"), "injury": register.Application("injury", "Personenschaden", "health")}
        with patch.dict(register.APPLICATIONS, claims), patch.object(gateway.ai_store.ai_releases, "obstacle", lambda *_: ""):  # Schaden hat noch keine Prüffälle.
            for name, place, sent in (("claims", "", 0), ("claims", "rented", 0), ("claims", "own", 1), ("injury", "own", 0)):
                with self.subTest(name, place=place), serve(FakeModel(lambda body: {}), KIV_MODEL_LOCATION=place) as server:
                    channel, model = gateway.channel(name, own_server), own_server.configured()
                    if ai_store.assignments()[name] != (model.path, model.label):
                        ai_store.assign(name, model.path, model.label, "Test", "tina", "2026-12-31T10:00:00+00:00")
                    channel.ask(model, REQUEST) if sent else self.assertRaises(NotAllowed, channel.ask, model, REQUEST)
                    self.assertEqual(len(server.requests), sent)
        with patch.dict(os.environ, {"KIV_MODEL_URL": "http://127.0.0.1:1/v1", "KIV_MODEL_NAME": "m", "KIV_MODEL_VERSION": "1", "KIV_MODEL_LOCATION": "keller"}):
            self.assertRaises(ModelSettings, own_server.configured)

    def test_an_application_needs_an_entry(self):
        self.assertRaises(LookupError, gateway.channel, "unbekannt", own_server)
        self.assertRaises(TypeError, gateway.channel)

    def test_log_names_effort_but_no_text(self):
        with serve(FakeModel(lambda body: {"antwort": SECRET})) as server:
            measured()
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
            channel = gateway.channel("legal-prediction", external.Access(0.42))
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
            measured()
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
        refused, _ = ai_store.begin_call("x", "customer", "openai", "m", "r", "Verboten", "0" * 64, "2026-12-31T10:00:00+00:00")
        self.assertRaisesRegex(sqlite3.IntegrityError, "kein Ergebnis", ai_store.finish_call, refused, "answered", "2026-12-31T10:00:00+00:00")
        with closing(sqlite3.connect(ai_store.ai_path())) as db:
            for statement in ("UPDATE ai_calls SET allowed = 1, reason = ''", "DELETE FROM ai_calls"):
                self.assertRaisesRegex(sqlite3.IntegrityError, "nicht geändert", db.execute, statement)


class ControlTests(unittest.TestCase):
    """Schalter und Monatsbudget gelten vor jeder Anfrage, auch vor Wiederholungen und bei gleichzeitigen Anfragen."""
    NOW = "2026-12-31T10:00:00+00:00"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        setting = patch.dict(os.environ, {"KIV_DATA_DIR": folder.name, "KIV_MODEL_LOCATION": ""})
        setting.start()
        self.addCleanup(setting.stop)

    def switch(self, name, value):
        ai_store.set_switch(name, value, "Test", "tina", self.NOW)

    def limit(self, value):
        ai_store.set_limit(value, "Test", "chefin", self.NOW)

    def ask(self, model=CLAUDE, access=None):
        return gateway.channel("legal-prediction", access or external.Access(10, lambda _: None)).ask(model, REQUEST)

    def test_everything_is_off_at_first_and_reading_creates_no_file(self):
        found = ai_store.settings(self.NOW)
        self.assertEqual((found["switches"], found["limit"], found["spent"]), ({"external": False, "own": False}, 25.0, 0.0))
        self.assertFalse(ai_store.ai_path().exists())

    def test_a_switch_blocks_only_its_own_paths(self):
        with providers(lambda body: {}) as outside, serve(FakeModel(lambda body: {})) as own:
            model = own_server.configured()
            self.switch("external", False)
            for reference in EACH:
                with self.subTest(reference.provider):
                    self.assertRaisesRegex(NotAllowed, "ausgeschaltet", self.ask, reference)
                    self.assertRaises(NotAllowed, gateway.channel("legal-prediction", external.Access(10)).check, reference)
            rows = ai_store.calls()
            self.assertEqual((outside.requests, len(rows), {row["allowed"] for row in rows}, all("ausgeschaltet" in row["reason"] for row in rows)), ([], 4, {0}, True))
            gateway.channel("legal-prediction", own_server).ask(model, REQUEST)
            self.switch("own", False)
            for place in ("own", "rented"):
                with patch.dict(os.environ, {"KIV_MODEL_LOCATION": place}):
                    self.assertRaises(NotAllowed, gateway.channel("legal-prediction", own_server).ask, own_server.configured(), REQUEST)
            self.assertEqual(len(own.requests), 1)
            self.switch("external", True)
            self.ask()
            self.assertEqual(len(outside.requests), 1)

    def test_switching_off_during_a_request_stops_the_next_one(self):
        with providers(lambda body: self.switch("external", False) or {}) as server:
            self.assertEqual(self.ask().content, {})  # Die laufende Anfrage endet noch.
            self.assertRaises(NotAllowed, self.ask)
            self.assertEqual(len(server.requests), 1)

    def test_switching_off_stops_a_repetition(self):
        with providers(lambda body: {}) as server:
            server.failures = [(529, {})] * 3
            access = external.Access(10, lambda _: self.switch("external", False))
            self.assertRaises(NotSent, self.ask, CLAUDE, access)
            self.assertEqual((len(server.requests), access.spent, ai_store.calls()[0]["outcome"], ai_store.calls()[0]["cost_usd"]), (1, 0, "not_sent", 0))

    def test_simultaneous_requests_cannot_exceed_the_budget(self):
        self.limit(0.9)  # Der Höchstpreis einer Anfrage liegt bei 0,41 $, es passen also zwei.
        inside, release, results = threading.Semaphore(0), threading.Event(), []

        def reply(body):
            inside.release()
            release.wait(10)
            return {}

        def attempt():
            try:
                results.append(self.ask().content)
            except NotAllowed as error:
                results.append(str(error))
        with providers(reply) as server:
            threads = [threading.Thread(target=attempt) for _ in range(6)]
            for thread in threads:
                thread.start()
            for _ in range(2):
                self.assertTrue(inside.acquire(timeout=10))
            while len(results) < 4:
                threads[0].join(0.01)
            self.assertLessEqual(ai_store.settings(ai_store.calls()[0]["recorded_at"])["spent"], 0.9)
            release.set()
            for thread in threads:
                thread.join()
            self.assertEqual((len(server.requests), sum("Monatsbudget" in str(item) for item in results)), (2, 4))
            self.ask()  # Der tatsächliche Preis hat die Vormerkung ersetzt.

    def test_budget_counts_crashes_the_current_month_and_all_providers(self):
        begin = lambda now, worst: ai_store.begin_call("x", "public", "mistral", "m", "r", "", "0" * 64, now, switch="external", release=False, assigned=False, worst=worst)
        switch_on("external")
        self.limit(1)
        begin("2026-11-30T23:59:59+00:00", 0.9)
        call, reason = begin("2026-12-01T00:00:00+00:00", 0.6)  # Bricht ohne Ergebnis ab.
        self.assertEqual((reason, ai_store.settings(self.NOW)["spent"]), ("", 0.6))
        self.assertIn("Monatsbudget", begin(self.NOW, 0.5)[1])
        ai_store.finish_call(call, "answered", self.NOW, cost=0.1)
        self.assertEqual(begin(self.NOW, 0.9)[1], "")
        self.assertIn("Monatsbudget", begin(self.NOW, 0.01)[1])
        self.assertEqual(begin("2027-01-01T00:00:00+00:00", 1.0)[1], "")

    def test_limit_zero_blocks_external_but_not_the_own_server(self):
        self.limit(0)
        with providers(lambda body: {}) as outside, serve(FakeModel(lambda body: {})):
            self.assertRaisesRegex(NotAllowed, "Monatsbudget", self.ask, MISTRAL)
            gateway.channel("legal-prediction", own_server).ask(own_server.configured(), REQUEST)
            self.assertEqual(outside.requests, [])

    def test_changes_are_checked_and_final(self):
        for values in (("external", "ja", "Test"), ("mond", True, "Test"), ("external", True, " "), ("external", False, "Test")):
            self.assertRaises(ValueError, ai_store.set_switch, *values, "tina", self.NOW)
        for value in (-1, 1000.01, 0.001, True, "5", float("nan"), 25):
            self.assertRaises(ValueError, ai_store.set_limit, value, "Test", "chefin", self.NOW)
        self.switch("external", True)
        self.limit(30)
        with closing(sqlite3.connect(ai_store.ai_path())) as db:
            for table in ("ai_switches", "ai_budgets"):
                self.assertRaisesRegex(sqlite3.IntegrityError, "nur ergänzt", db.execute, f"DELETE FROM {table}")

    def test_an_existing_log_is_kept(self):
        old = OwnDatabase(ai_store.ai_path, (ai_store._V1,), "alt")
        with old.writing() as db:
            db.execute("INSERT INTO ai_calls (application, data_class, path, model, ruleset, allowed, reason, input_hash, recorded_at) VALUES ('x', 'public', 'own', 'm', 'r', 1, '', ?, ?)", ("0" * 64, self.NOW))
        self.assertEqual((ai_store.settings(self.NOW)["switches"]["own"], len(ai_store.calls())), (False, 1))

    def test_api_needs_the_right_roles_and_never_names_a_key(self):
        leader = {"username": "chefin", "roles": ["technical", "management"], "customer_id": None}
        url, on = "/api/technical/ai-switches", {"switch": "external", "enabled": True, "reason": "Messung"}
        self.assertEqual([request(url, on, USERS["internal"]).status, request(url, on).status, request("/api/technical/ai-models", user=USERS["internal"]).status], [403, 401, 403])
        self.assertFalse(ai_store.enabled("external"))
        with patch.dict(os.environ, KEYS | {"KIV_MODEL_URL": "http://127.0.0.1:1/geheim", "KIV_MODEL_NAME": NAME, "KIV_MODEL_VERSION": "1", "KIV_MODEL_KEY": "test-e"}):
            answer = request(url, on, USERS["technical"])
        text = json.dumps(answer.json())
        self.assertEqual((answer.status, answer.json()["switches"][0]["enabled"], answer.json()["switch_changes"][0]["actor"]), (200, True, "technical"))
        self.assertEqual(([item for item in (*KEYS.values(), "test-e", "geheim") if item and item in text], [item["has_key"] for item in answer.json()["providers"]]), ([], [True] * 4))
        self.assertEqual(request(url, on, USERS["technical"]).status, 400)
        self.assertEqual(request(url, on | {"key": "x"}, USERS["technical"]).status, 400)
        budget = {"limit": 40, "reason": "Mehr Messungen"}
        self.assertEqual((request("/api/technical/ai-budget", budget, USERS["technical"]).status, ai_store.settings(self.NOW)["limit"]), (403, 25.0))
        answer = request("/api/technical/ai-budget", budget, leader)
        self.assertEqual((answer.status, answer.json()["limit"], answer.json()["can_set_budget"]), (200, 40.0, True))


class PathAndAssignmentTests(GatewayCase):
    """Schritt 72: Freigabe durch legal, Zuordnung durch technical, beides vor jeder Anfrage geprüft."""
    NOW = "2026-12-31T10:00:00+00:00"
    CHECK = {"contract": "Vertrag vom 1. Dezember", "retention": "30 Tage", "no_training": True, "valid_until": "2027-03-31", "reason": "Geprüft"}
    LAWYER = {"username": "lena", "roles": ["internal", "legal"], "customer_id": None}

    def setUp(self):
        super().setUp()
        moment = patch.object(gateway.clock, "utc_now", lambda: self.now)
        self.now = self.NOW
        moment.start()
        self.addCleanup(moment.stop)

    def release(self, path="mistral", **changes):
        ai_store.release_path(path, "internal", **self.CHECK | changes, actor="lena", now=self.now)

    def revoke(self, path="mistral"):
        ai_store.revoke_path(path, "internal", reason="Test", actor="lena", now=self.now)

    def test_internal_data_leaves_only_while_the_path_is_released(self):
        internal = {"probe": register.Application("probe", "Probe", "internal", measuring=True)}
        with patch.dict(register.APPLICATIONS, internal), providers(lambda body: {}) as server:
            def tried(sent, words=""):
                before, channel = len(server.requests), gateway.channel("probe", external.Access(10))
                channel.ask(MISTRAL, REQUEST) if sent else self.assertRaisesRegex(NotAllowed, words, channel.ask, MISTRAL, REQUEST)
                self.assertEqual((len(server.requests) - before, ai_store.calls()[0]["allowed"]), (int(sent), int(sent)))
            tried(False, "nicht freigegeben")
            self.release("openai")
            tried(False, "nicht freigegeben")
            self.release()
            tried(True)
            self.revoke()
            tried(False, "widerrufen")
            self.release()
            with patch.dict(register.PATHS, {"mistral": replace(register.PATHS["mistral"], region="Mond")}):
                tried(False, "abgelaufen")
            self.now = "2027-03-31T21:59:59+00:00"
            tried(True)
            self.now = "2027-03-31T22:00:00+00:00"
            tried(False, "abgelaufen")

    def test_revoking_stops_the_next_attempt(self):
        internal = {"probe": register.Application("probe", "Probe", "internal", measuring=True)}
        self.release()
        with patch.dict(register.APPLICATIONS, internal), providers(lambda body: {}) as server:
            server.failures = [(529, {})]
            access = external.Access(10, pause=lambda seconds: self.revoke())
            self.assertRaisesRegex(NotSent, "widerrufen", gateway.channel("probe", access).ask, MISTRAL, REQUEST)
            self.assertEqual(len(server.requests), 1)

    def test_a_release_needs_every_statement_and_ends(self):
        for changes in ({"contract": " "}, {"retention": ""}, {"reason": None}, {"no_training": False}, {"no_training": "ja"}, {"valid_until": "2026-12-31"}, {"valid_until": "2027-07-03"},
                        {"valid_until": "morgen"}, {"valid_until": None}):
            with self.subTest(changes):
                self.assertRaises(ValueError, self.release, **changes)
        self.assertRaises(LookupError, self.release, "mond")
        self.assertRaises(ValueError, self.release, "own")
        self.assertRaises(ValueError, self.revoke)
        for data_class in ("customer", "health", "public"):
            self.assertRaises(ValueError, ai_store.release_path, "mistral", data_class, **self.CHECK, actor="lena", now=self.NOW)
        self.release(valid_until="2027-07-02")
        with closing(sqlite3.connect(ai_store.ai_path())) as db:
            self.assertRaisesRegex(sqlite3.IntegrityError, "nur ergänzt", db.execute, "UPDATE ai_path_reviews SET valid_until = '2099-01-01'")
            self.assertRaises(sqlite3.IntegrityError, db.execute, "INSERT INTO ai_path_reviews (path, data_class, outcome, region, reason, actor, recorded_at) VALUES ('mistral', 'internal', 'released', '', 'x', 'x', 'x')")

    def test_an_application_only_asks_its_own_model(self):
        with serve(FakeModel(lambda body: {}, assigned=False)) as server:
            channel, model = gateway.channel("legal-review", own_server), own_server.configured()
            self.assertRaisesRegex(NotAllowed, "kein Modell zugeordnet", channel.ask, model, REQUEST)
            assign(model="anderes · Q4")
            self.assertRaisesRegex(NotAllowed, "anderes Modell zugeordnet", channel.ask, model, REQUEST)
            assign("own")
            self.assertRaises(NotAllowed, channel.ask, model, REQUEST)
            self.assertEqual(server.requests, [])
            assign()
            self.assertRaisesRegex(NotAllowed, "noch nicht bestanden", channel.ask, model, REQUEST)
            measured(released=False)
            self.assertRaisesRegex(NotAllowed, "fehlt die Freigabe", channel.ask, model, REQUEST)
            self.assertEqual(server.requests, [])
            measured()
            channel.ask(model, REQUEST)
            gateway.channel("legal-prediction", own_server).ask(model, REQUEST)
        self.assertEqual([row["allowed"] for row in ai_store.calls()], [1, 1, 0, 0, 0, 0, 0])

    def choose(self, path, model, application="legal-review"):
        return request("/api/technical/ai-assignments", {"application": application, "path": path, "model": model, "reason": "Test"}, USERS["technical"])

    def test_blocked_models_can_be_chosen_neither_in_the_list_nor_through_the_api(self):
        with providers(lambda body: {}) as outside, serve(FakeModel(lambda body: {}, assigned=False)) as server:
            item = next(entry for entry in model_choices.overview() if entry["id"] == "legal-review")
            self.assertEqual((len(item["choices"]), all(choice["obstacles"] for choice in item["choices"])), (1 + len(external.MODELS), True))
            for choice in item["choices"]:
                with self.subTest(choice["model"]):
                    answer = self.choose(choice["path"], choice["model"])
                    self.assertEqual((answer.status, answer.json()["error"]), (400, " ".join(choice["obstacles"])))
            mistral = next(choice for choice in item["choices"] if choice["path"] == "mistral")
            self.assertIn("nicht freigegeben", " ".join(mistral["obstacles"]))
            self.release()
            measured(MISTRAL.label, "mistral", released=False)
            measured()
            self.assertIn("fehlt die Freigabe", self.choose("mistral", MISTRAL.label).json()["error"])  # Gemessen heißt nicht freigegeben.
            self.assertEqual([self.choose(*values).status for values in (("rented", "erfunden · 1"), ("", LABEL), (None, LABEL), ("own", LABEL))], [400] * 4)
            self.assertEqual([self.choose("rented", LABEL, name).status for name in ("legal-prediction", "unbekannt")], [404, 404])
            ai_store.set_switch("own", False, "Test", "tina", self.NOW)
            self.assertIn("ausgeschaltet", self.choose("rented", LABEL).json()["error"])
            ai_store.set_switch("own", True, "Test", "tina", self.NOW)
            server.names = ["anderes"]
            self.assertIn("nicht an", self.choose("rented", LABEL).json()["error"])
            self.assertEqual(ai_store.assignments(), dict.fromkeys(case_sets.APPLICATIONS))
            server.names = [NAME]
            answer = self.choose("rented", LABEL)
            entries = {entry["id"]: entry for entry in answer.json()["applications"]}
            self.assertEqual((answer.status, entries["legal-review"]["ready"], entries["legal-interpretation"]["state"], answer.json()["assignment_changes"][0]["actor"]), (200, True, "Kein Modell zugeordnet.", "technical"))
            self.assertEqual((self.choose("rented", LABEL).status, self.choose("", "").status, ai_store.assignments()["legal-review"]), (400, 200, None))
            self.assertEqual((outside.requests, server.requests), ([], []))

    def test_only_legal_decides_about_paths_and_only_technical_assigns(self):
        url = "/api/internal/legal/ai-paths"
        self.assertEqual([request(f"{url}/mistral/release", self.CHECK, user).status for user in (USERS["internal"], USERS["technical"], None)], [403, 403, 401])
        self.assertEqual((request(url, user=USERS["internal"]).json()["can_decide"], request("/api/technical/ai-assignments", {}, USERS["internal"]).status), (False, 403))
        answer = request(f"{url}/mistral/release", self.CHECK, self.LAWYER)
        state = {item["id"]: item["state"]["id"] for item in answer.json()["paths"]}
        self.assertEqual((answer.status, state, answer.json()["history"][0]["actor"]), (200, {"anthropic": "none", "openai": "none", "google": "none", "mistral": "released"}, "lena"))
        self.assertEqual([request(f"{url}/{path}/release", body, self.LAWYER).status for path, body in (("mond", self.CHECK), ("own", self.CHECK), ("mistral", self.CHECK | {"data_class": "customer"}))], [404, 400, 400])
        self.assertEqual([request(f"{url}/mistral/revoke", {"reason": "Test"}, user).status for user in (USERS["internal"], self.LAWYER, self.LAWYER)], [403, 200, 400])

    def test_costs_name_application_and_path(self):
        with providers(lambda body: {}), serve(FakeModel(lambda body: {})):
            measured()
            gateway.channel("legal-prediction", external.Access(10)).ask(MISTRAL, REQUEST)
            gateway.channel("legal-review", own_server).ask(own_server.configured(), REQUEST)
        found = ai_store.settings(self.NOW)["costs"]
        self.assertEqual([(row["application"], row["path"], row["calls"]) for row in found], [("legal-prediction", "mistral", 1), ("legal-review", "rented", 1)])
        self.assertEqual((found[1]["cost_usd"], round(found[0]["cost_usd"], 4)), (None, ai_store.settings(self.NOW)["spent"]))


class AgentLogTests(AgentCase):
    def test_an_unassigned_task_waits_without_holding_up_the_other(self):
        self.passed()
        review = self.small()
        self.order_agent(f"reviews/{review}/agent")
        ai_store.assign("legal-review", "", "", "Test", "tina", "2026-12-31T10:00:00+00:00")
        self.assertEqual([legal_agent.status(task)["ready"] for task in ("review", "interpretation", None)], [False, True, True])
        self.assertIn("kein Modell zugeordnet", self.details(review)["agent"]["hint"])
        self.assertEqual((legal_agent.run_pending(), self.model.requests, len(self.orders(review))), ([], [], 1))
        assign()
        self.assertEqual(legal_agent.run_pending(), ["complete"])

    def test_a_switched_off_server_starts_no_run(self):
        self.passed()
        review = self.small()
        self.order_agent(f"reviews/{review}/agent")
        ai_store.set_switch("own", False, "Test", "tina", "2026-12-31T10:00:00+00:00")
        self.assertEqual((legal_agent.status()["ready"], "ausgeschaltet" in legal_agent.status()["hint"]), (False, True))
        self.assertEqual((legal_agent.run_pending(), self.model.requests), ([], []))
        ai_store.set_switch("own", True, "Test", "tina", "2026-12-31T10:00:00+00:00")
        self.assertEqual(legal_agent.run_pending(), ["complete"])

    def test_orders_are_logged_as_internal_and_go_only_to_the_assigned_model(self):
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
                self.assertIsNone(re.search(r"models(\.| import .*)(transport|official|anthropic|openai|google|mistral|provider)\b|(own_server|external|access|adapter)\.ask\(|chat/completions|api\.(anthropic|openai|mistral)\.|generativelanguage|^\s*(import|from) (anthropic|openai|google|mistralai|httpx2)\b", text, re.M))

    def test_the_module_knows_neither_network_nor_database(self):
        for file in (BACKEND / "modules" / "ai").glob("*.py"):
            self.assertIsNone(re.search(r"^(from|import) .*(database|jobs|urllib|http|sqlite3|law_compliance)", file.read_text(), re.M), file.name)


del AgentCase, GatewayCase

if __name__ == "__main__":
    unittest.main()
