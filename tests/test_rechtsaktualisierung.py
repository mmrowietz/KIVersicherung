"""Tägliche Aktualisierung der Rechtsquellen: Nachholen, Unabhängigkeit der Quellen, Stand und Änderungsliste."""
import contextlib
import io
import os
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
from contextlib import closing
from email.message import Message
from unittest.mock import patch

import legal_samples as samples
from api_client import USERS, request
from backend.database import clock, legal_store
from backend.database.paths import legal_path
from backend.jobs import legal_daily, legal_decisions, legal_import, legal_pdf, legal_positions, legal_web, locks
from backend.jobs.legal_run import Run
from backend.modules.law_compliance_reporting.legal.register import ACTS
from backend.modules.law_compliance_reporting.legal.updates import FEEDS

IDD, VVG = ACTS["idd"], ACTS["vvg"]


def stamp(day, hour="10:00"):
    return f"{day}T{hour}:00.000000+00:00"


def article(text):
    return samples.european(("1", "Ziel", f"<p>{text}</p>"))


class UpdateCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(legal_web.HALT.clear)
        self.acts, self.courts, self.supervisors = samples.Web(), samples.Courts(), samples.Supervisors()
        for item in (patch.dict(os.environ, {"KIV_DATA_DIR": temp.name}), patch.object(legal_import, "fetch", self.acts), patch.object(legal_web, "RETRY_SECONDS", 0),
                     patch.object(legal_decisions, "fetch", self.courts), patch.object(legal_decisions, "PACES", {"ris": 10 ** 6, "eu": 10 ** 6}),
                     patch.object(legal_positions, "fetch", self.supervisors), patch.object(legal_import, "_PACE", legal_web.Pace(10 ** 6)),
                     patch.object(legal_positions, "LIMITS", {"bafin": (10 ** 6, 2, 0, 1), "eiopa": (10 ** 6, 1, 0, 1)}), patch.object(legal_pdf, "available", lambda: False)):
            item.start()
            self.addCleanup(item.stop)

    def at(self, now):
        return patch.object(clock, "utc_now", lambda: now)

    def log(self, feed, day, result="complete", hour="10:00", **values):
        legal_store.record_run(feed, started=stamp(day, hour), now=stamp(day, hour), result=result, **values)

    def state(self, feed, day, hour="12:00"):
        return next(item for item in legal_store.update_status(stamp(day, hour)) if item["id"] == feed)


class CatchUpTests(UpdateCase):
    def test_every_european_version_of_an_outage_is_stored(self):
        self.acts.european(IDD, {"2026-01-01": article("A"), "2025-01-01": article("Früher")})
        with self.at(stamp("2026-02-01")):
            legal_import.import_act(IDD)
        self.assertEqual(set(legal_store.stored_act_versions("idd").values()), {"2026-01-01"})  # Früheres gehört nicht zum Bestand
        self.acts.european(IDD, {"2025-01-01": article("Früher"), "2026-01-01": article("A"), "2026-03-01": article("B"), "2026-04-01": article("C"), "2026-05-01": article("D")})
        with self.at(stamp("2026-05-10")):
            self.assertEqual(legal_import.import_act(IDD), ["new"] * 3)
            details = legal_store.act_details("idd", "2026-05-10", "2026-03-15")
            self.assertEqual(legal_import.import_act(IDD), ["unchanged"])
        self.assertEqual(details["version"]["valid_from"], "2026-03-01")

    def test_failed_version_of_an_outage_is_repeated(self):
        self.acts.european(IDD, {"2026-01-01": article("A")})
        with self.at(stamp("2026-02-01")):
            legal_import.import_act(IDD)
        self.acts.european(IDD, {"2026-01-01": article("A"), "2026-03-01": b"kaputt", "2026-04-01": article("C")})
        with self.at(stamp("2026-05-10")):
            self.assertEqual(legal_import.import_act(IDD), ["failed", "new"])
        self.acts.european(IDD, {"2026-01-01": article("A"), "2026-03-01": article("B"), "2026-04-01": article("C")})
        with self.at(stamp("2026-05-11")):
            self.assertEqual(legal_import.import_act(IDD), ["new", "unchanged"])

    def test_decisions_are_asked_for_the_whole_outage(self):
        self.courts.federal = {"KORE1": samples.judgment()}
        with self.at(stamp("2026-12-01")):
            legal_daily.run_feeds(["ris"])
        self.courts.failing = {"changelog"}
        with self.at(stamp("2026-12-03")):
            self.assertEqual(legal_daily.run_feeds(["ris"])[0]["result"], "failed")
        self.courts.failing, self.courts.windows = set(), []
        self.courts.federal["KORE2"] = samples.judgment("KORE2")
        with self.at(stamp("2026-12-06")):
            result = legal_daily.run_feeds(["ris"])[0]
        self.assertEqual((result["result"], result["new"]), ("complete", 1))
        windows = sorted(self.courts.windows)
        self.assertEqual((windows[0][0], windows[-1][1]), ("2026-12-01T09:00:00Z", "2026-12-06T10:00:00Z"))
        self.assertTrue(all(before[1] == after[0] for before, after in zip(windows, windows[1:])))


class IsolationTests(UpdateCase):
    def test_a_broken_or_hanging_source_does_not_stop_the_others(self):
        release, done = threading.Event(), []
        self.addCleanup(release.set)

        def importer(feed):
            if feed == "gii":
                raise RuntimeError("Fehler im Programm")
            if feed == "eiopa":
                release.wait(10)
            run = Run(feed, 60, None, None)
            run.result = run.finish()
            return run

        def report(result):
            done.append(result["feed"])
            if len(done) == len(FEEDS) - 1:  # Erst wenn alle anderen fertig sind, antwortet die hängende Quelle.
                release.set()
        with patch.object(legal_daily, "IMPORTS", dict.fromkeys(FEEDS, importer)):
            results = {item["feed"]: item["result"] for item in legal_daily.run_feeds(list(FEEDS), report)}
        self.assertEqual((done[-1], results), ("eiopa", dict.fromkeys(FEEDS, "complete") | {"gii": "failed"}))
        self.assertIn("RuntimeError: Fehler im Programm", self.state("gii", clock.today())["last"]["detail"])

    def test_missing_adoption_table_does_not_stop_the_documents(self):
        del self.supervisors.pages[self.supervisors.BAFIN + self.supervisors.TABLE + ".html"]
        run = legal_positions.import_positions("bafin")
        self.assertEqual((run.result, run.counts["new"], run.open), ("partial", 1, 0))
        self.assertIn("Übernahmetabelle", run.errors[0])

    def test_one_failing_act_leaves_the_others_and_is_counted(self):
        self.acts.german(VVG, samples.german(("§ 1", "", "Text")))
        run = legal_import.import_acts("gii")
        self.assertEqual((run.result, run.counts["new"], run.open), ("partial", 1, run.found - 1))
        self.assertEqual(legal_store.update_status(clock.utc_now())[0]["last"]["open_documents"], run.found - 1)
        self.assertEqual(legal_import.import_acts("eu_acts").result, "failed")

    def test_short_disturbance_is_retried_and_long_one_ends_the_run(self):
        answers = [urllib.error.HTTPError("x", 504, "", Message(), None), TimeoutError(), "gut"]

        def fetch(url, **options):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        self.assertEqual(legal_web.patient(fetch, legal_web.Pace(10 ** 6), "x"), "gut")
        answers[:] = [legal_web.ForeignHost("fremd"), "gut"]
        with self.assertRaises(legal_web.ForeignHost):
            legal_web.patient(fetch, legal_web.Pace(10 ** 6), "x")
        calls = []

        def broken(url, **options):
            calls.append(url)
            raise TimeoutError
        run = Run("ris", 10 ** 6, broken, None, attempts=1)
        run.each(list(range(30)), lambda item: run.get(str(item)))
        self.assertEqual((len(calls), run.open, run.finish()), (10, 30, "partial"))
        self.assertIn("nicht erreichbar, 20 Dokumente bleiben offen", run.errors[-1])

    def test_stopping_the_server_ends_a_run_without_an_entry(self):
        self.courts.federal = {"KORE1": samples.judgment()}
        legal_web.HALT.set()
        self.assertEqual(legal_daily.run_feeds(["ris"]), [])
        self.assertIsNone(self.state("ris", clock.today())["last"])


class ScheduleTests(UpdateCase):
    def test_each_source_is_due_once_a_day_and_failures_are_repeated(self):
        self.assertEqual(legal_store.due_feeds(stamp("2026-12-10")), list(FEEDS))
        for feed in FEEDS:
            self.log(feed, "2026-12-10", "partial" if feed == "eiopa" else "complete")
        self.assertEqual(legal_store.due_feeds(stamp("2026-12-10", "20:00")), [])
        self.assertEqual(legal_store.due_feeds(stamp("2026-12-10", "23:30")), list(FEEDS))  # In Deutschland beginnt der nächste Tag.
        for feed in FEEDS:
            self.log(feed, "2026-12-11", "failed" if feed == "ris" else "complete")
        self.assertEqual(legal_store.due_feeds(stamp("2026-12-11", "10:30")), [])
        self.assertEqual(legal_store.due_feeds(stamp("2026-12-11", "11:00")), ["ris"])
        self.log("ris", "2026-12-11", "failed", "11:00")
        self.log("ris", "2026-12-11", "failed", "12:00")
        self.assertEqual(legal_store.due_feeds(stamp("2026-12-11", "18:00")), [])

    def test_automatic_update_can_be_switched_off(self):
        for value, started in (("0", False), ("1", True)):
            with patch.dict(os.environ, {"KIV_LEGAL_UPDATES": value}), patch.object(legal_daily.threading, "Thread") as thread, contextlib.redirect_stdout(io.StringIO()):
                stop = legal_daily.start_background()
                self.assertEqual((thread.called, legal_web.HALT.is_set()), (started, False))
                stop()
                self.assertTrue(legal_web.HALT.is_set())

    def test_command_line_reports_every_source(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(legal_daily.main(["bafin", "ris"]), 0)
            self.supervisors.pages.clear()
            self.assertEqual(legal_daily.main(["bafin"]), 1)
        self.assertIn("Positionen der BaFin: vollständig, 1 gefunden, 1 neu", output.getvalue())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            legal_daily.main(["fremd"])


class OrderTests(UpdateCase):
    """Abrufe aus der Webapp: Rolle, Protokoll und eine Sperre je Anbieter."""
    LEGAL = dict(USERS["internal"], username="lena", roles=["internal", "legal"])

    def setUp(self):
        super().setUp()
        self.release, self.calls = threading.Event(), []
        importers = patch.object(legal_daily, "IMPORTS", dict.fromkeys(FEEDS, self.importer))
        quiet = contextlib.redirect_stdout(io.StringIO())
        importers.start(), quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        self.addCleanup(importers.stop)
        self.addCleanup(self.finish)

    def importer(self, feed):
        self.calls.append(feed)
        self.release.wait(10)
        run = Run(feed, 60, None, None)
        run.counts["new"] = 2
        run.result = run.finish()
        return run

    def finish(self):
        self.release.set()
        self.until(lambda: not legal_daily.active())
        for thread in threading.enumerate():  # Nach den Abrufen folgen noch Auswertung und Gutachten.
            if thread.name.startswith("legal-order-"):
                thread.join(30)

    def until(self, reached):
        end = time.monotonic() + 10
        while not reached():
            self.assertLess(time.monotonic(), end, "Der Abruf endet nicht.")
            time.sleep(0.01)

    def start(self, *feeds, user=None):
        answer = request("/api/internal/legal/updates", {"feeds": list(feeds)}, user or self.LEGAL)
        return answer.status, answer.json()

    def overview(self):
        return request("/api/internal/legal/updates", user=self.LEGAL).json()

    def states(self, order=0):
        return {feed["id"]: feed["state"]["code"] for feed in self.overview()["orders"][order]["feeds"]}

    def test_order_runs_in_the_background_and_names_person_and_result(self):
        self.assertEqual(self.start("eu_acts", "eu", "ris")[0], 200)
        self.until(lambda: set(self.calls) == {"eu_acts", "ris"})
        self.assertEqual(self.states(), {"eu_acts": "running", "eu": "waiting", "ris": "running"})
        self.assertEqual({feed["id"]: feed["activity"] for feed in self.overview()["feeds"] if feed["activity"]}, self.states())
        self.finish()
        found = self.overview()
        self.assertEqual((found["orders"][0]["actor"], self.states()), ("lena", dict.fromkeys(("eu_acts", "eu", "ris"), "complete")))
        self.assertEqual({feed["added"] for feed in found["orders"][0]["feeds"]}, {2})
        self.assertTrue(next(feed for feed in found["feeds"] if feed["id"] == "ris")["ran_today"])

    def test_a_working_provider_accepts_no_second_run(self):
        self.start("eu_acts")
        for feeds in (("eu_acts",), ("eu",), ("ris", "eu")):  # ``eu`` hat denselben Anbieter.
            status, answer = self.start(*feeds)
            self.assertEqual(status, 400)
            self.assertIn("läuft schon ein Abruf", answer["error"])
        self.assertEqual(self.start("ris")[0], 200)  # Andere Anbieter laufen weiter.
        self.assertEqual([item["result"] for item in legal_daily.run_feeds(["eu"])], ["busy"])
        self.finish()
        self.assertEqual((sorted(self.calls), len(self.overview()["orders"])), (["eu_acts", "ris"], 2))

    def test_run_of_another_process_is_respected_and_noted(self):
        with locks.provider("nrw"):
            self.start("nrw")
            self.until(lambda: not legal_daily.active())
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(legal_decisions.main(["nrw"]), 1)
            self.assertIn("läuft schon ein Abruf", output.getvalue())
        self.assertEqual((self.states(), self.calls), ({"nrw": "busy"}, []))
        self.assertIn("nrw", legal_store.due_feeds(clock.utc_now()))

    def test_order_without_a_process_is_interrupted_and_stays_so(self):
        legal_store.order_runs(["gii", "bafin"], "lena", clock.utc_now())
        self.release.set()
        legal_daily.run_feeds(["gii"])
        self.assertEqual(self.states(), {"gii": "interrupted", "bafin": "interrupted"})
        with closing(sqlite3.connect(legal_path())) as db, self.assertRaises(sqlite3.DatabaseError):
            db.execute("DELETE FROM legal_run_orders")

    def test_only_the_legal_role_starts_known_sources(self):
        self.assertEqual(self.start("ris", user=USERS["internal"])[0], 403)
        self.assertFalse(request("/api/internal/legal/updates", user=USERS["internal"]).json()["can_start"])
        for feeds in ((), ("fremd",), ("ris", "ris"), (1,)):
            with self.subTest(feeds):
                self.assertEqual(self.start(*feeds)[0], 400)
        self.assertEqual((self.calls, self.overview()["orders"], legal_daily.active()), ([], [], {}))

    def test_start_works_without_the_automatic_update(self):
        self.release.set()
        with patch.dict(os.environ, {"KIV_LEGAL_UPDATES": "0"}):
            self.assertEqual(self.start("dsk")[0], 200)
            self.finish()
        self.assertEqual(self.states(), {"dsk": "complete"})


class RateTests(UpdateCase):
    """Abfrageraten je Quelle: Rolle, Obergrenze, Protokoll und Anwendung beim nächsten Lauf."""
    LEGAL = OrderTests.LEGAL

    def change(self, rates, user=None):
        answer = request("/api/internal/legal/fetch-rates", {"rates": rates}, user or self.LEGAL)
        return answer.status, answer.json()

    def overview(self):
        return request("/api/internal/legal/updates", user=self.LEGAL).json()

    def rates(self):
        return {feed["id"]: feed["rate"] for feed in self.overview()["feeds"]}

    def test_without_a_setting_the_defaults_apply(self):
        self.assertEqual(self.rates()["eiopa"], {"per_minute": 1, "default": 1, "max": 6})
        self.assertEqual({feed: rate["per_minute"] == rate["default"] for feed, rate in self.rates().items()}, dict.fromkeys(FEEDS, True))
        self.assertEqual((legal_store.fetch_rate("eiopa"), self.overview()["rate_changes"]), (None, []))

    def test_only_changed_values_are_appended_with_person(self):
        self.assertEqual(self.change({"eiopa": 3, "ris": 400}), (200, {"changed": ["eiopa"]}))
        self.assertEqual(self.change({"eiopa": 3}), (200, {"changed": []}))
        self.assertEqual(self.change({"eiopa": 1})[1], {"changed": ["eiopa"]})
        self.assertEqual([(item["feed"], item["per_minute"], item["actor"]) for item in self.overview()["rate_changes"]], [("eiopa", 1, "lena"), ("eiopa", 3, "lena")])
        with closing(sqlite3.connect(legal_path())) as db, self.assertRaises(sqlite3.DatabaseError):
            db.execute("DELETE FROM legal_fetch_rates")

    def test_only_the_legal_role_sets_values_within_the_limit(self):
        self.assertEqual(self.change({"eiopa": 3}, USERS["internal"])[0], 403)
        for rates in ({}, {"eiopa": 7}, {"eiopa": 0}, {"eiopa": 1.5}, {"eiopa": "2"}, {"eiopa": True}, {"fremd": 1}, [], {"eiopa": 2, "ris": 401}):
            with self.subTest(rates=rates):
                self.assertEqual(self.change(rates)[0], 400)
        self.assertEqual(self.overview()["rate_changes"], [])

    def test_next_run_uses_the_setting_for_every_kind_of_source(self):
        self.change({"gii": 30, "eu": 20, "eiopa": 4, "ris": 10})
        used = {}

        def record(run, *args, **kwargs):
            original(run, *args, **kwargs)
            used[run.source] = round(60 / run.pace._gap)
        original = Run.__init__
        with patch.object(Run, "__init__", record), patch.object(Run, "finish", lambda run, error=None: "complete"), \
                patch.object(legal_import, "import_act", lambda item: []), patch.dict(legal_decisions.IMPORTS, {"ris": lambda run: None, "eu": lambda run: None}), \
                patch.dict(legal_positions.IMPORTS, {"eiopa": lambda run: None}):
            legal_import.import_acts("gii")
            legal_decisions.import_decisions("ris")
            legal_decisions.import_decisions("eu")
            legal_positions.import_positions("eiopa")
        self.assertEqual(used, {"gii": 30, "ris": 10, "eu": 20, "eiopa": 4})

    def test_act_fetches_follow_the_setting(self):
        self.assertIs(legal_import._pace("gii"), legal_import._PACE)
        self.change({"gii": 30})
        self.assertEqual(round(60 / legal_import._pace("gii")._gap), 30)
        self.change({"gii": 12})
        self.assertEqual(round(60 / legal_import._pace("gii")._gap), 12)
        self.assertIs(legal_import._pace("eu_acts"), legal_import._PACE)


class StatusTests(UpdateCase):
    def test_state_names_failures_gaps_and_open_documents(self):
        self.assertEqual({item["state"]["code"] for item in legal_store.update_status(stamp("2026-12-10"))}, {"never"})
        self.log("ris", "2026-12-01")
        self.log("ris", "2026-12-02")
        self.log("ris", "2026-12-04", "failed", detail="HTTP Error 504")
        found = self.state("ris", "2026-12-04")
        self.assertEqual((found["state"]["code"], found["succeeded_at"], found["outages"]), ("failed", stamp("2026-12-02"), [{"since": "2026-12-02", "until": None}]))
        self.log("ris", "2026-12-05")
        found = self.state("ris", "2026-12-06")
        self.assertEqual((found["state"]["code"], found["outages"]), ("ok", [{"since": "2026-12-02", "until": "2026-12-05"}]))
        self.assertEqual(self.state("ris", "2026-12-07")["state"]["code"], "late")
        self.log("eiopa", "2026-12-05", "partial", found=9, open_documents=4)
        found = self.state("eiopa", "2026-12-05")
        self.assertEqual((found["state"]["code"], found["last"]["open_documents"], found["completed_at"]), ("partial", 4, None))

    def test_database_of_the_previous_version_keeps_its_runs(self):
        with patch.object(legal_store, "MIGRATIONS", legal_store.MIGRATIONS[:3]), legal_store.writing() as db:
            db.execute("INSERT INTO legal_runs (source, started_at, recorded_at, result, detail, found, added, changed, withdrawn, failed) "
                       "VALUES ('ris', ?, ?, 'complete', '', 5, 5, 0, 0, 0)", (stamp("2026-12-01"),) * 2)
        last = self.state("ris", "2026-12-01")["last"]
        self.assertEqual((last["found"], last["open_documents"]), (5, None))
        with closing(sqlite3.connect(legal_path())) as db, self.assertRaises(sqlite3.DatabaseError):
            db.execute("UPDATE legal_runs SET found = 6")


class ChangeTests(UpdateCase):
    def setUp(self):
        super().setUp()
        self.acts.german(VVG, samples.german(("§ 1", "", "Alt")))
        self.courts.federal = {"KORE1": samples.judgment()}
        with self.at(stamp("2026-12-01")):
            legal_import.import_act(VVG)
            legal_daily.run_feeds(["ris", "bafin"])
        self.acts.german(VVG, samples.german(("§ 1", "", "Neu")))
        self.courts.deleted = ["KORE1"]
        self.courts.federal = {}
        with self.at(stamp("2026-12-02", "23:30")):  # Am 3. Dezember um 0:30 Uhr in Deutschland
            legal_import.import_act(VVG)
            legal_daily.run_feeds(["ris", "bafin"])

    def test_new_changed_and_withdrawn_documents_are_listed_once(self):
        found = legal_store.recorded_changes()
        self.assertEqual([(item["type"], item["change"]["code"]) for item in found["changes"]],
                         [("act", "changed"), ("decision", "withdrawn"), ("act", "new"), ("adoption", "new"), ("decision", "new"), ("position", "new")])
        self.assertIn("VVG", found["changes"][0]["name"])
        self.assertEqual(legal_store.change_days(), [{"day": "2026-12-03", "new": 0, "changed": 1, "withdrawn": 1}, {"day": "2026-12-01", "new": 4, "changed": 0, "withdrawn": 0}])

    def test_list_is_filtered_and_paged(self):
        count = lambda **filters: legal_store.recorded_changes(**filters)["total"]
        self.assertEqual((count(source="bafin"), count(change="withdrawn"), count(day="2026-12-03"), count(day="2026-12-02"), count(source="gii", change="changed")), (2, 1, 2, 0, 1))
        self.assertEqual((legal_store.recorded_changes(page=2)["changes"], count(page=2)), ([], 6))

    def test_interface_is_internal_and_checks_filters(self):
        get = lambda path, user="internal": request("/api/internal/legal/" + path, user=USERS[user])
        answer = get("updates").json()
        self.assertEqual((len(answer["feeds"]), answer["automatic"], len(answer["days"])), (len(FEEDS), True, 2))
        self.assertEqual(get("changes?source=gii&day=2026-12-03").json()["total"], 1)
        self.assertEqual(len(get("acts").json()["updates"]), len(FEEDS))
        for path in ("changes?source=x", "changes?change=x", "changes?day=heute", "changes?page=0"):
            with self.subTest(path):
                self.assertEqual(get(path).status, 400)
        self.assertEqual(get("updates", "customer").status, 403)


class EmptyTests(UpdateCase):
    def test_reading_creates_no_database(self):
        self.assertEqual((legal_store.recorded_changes()["total"], legal_store.change_days()), (0, []))
        self.assertFalse(legal_path().exists())


if __name__ == "__main__":
    unittest.main()
