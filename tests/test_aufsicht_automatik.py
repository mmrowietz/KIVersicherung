"""Aufsicht über automatische Abläufe: Verzeichnis, Schalter, Regelfreigabe, Stichproben, Kennzahlen und Rechte."""
import json
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from api_client import USERS, request
from business_time import today
from demo_customers import DEMO_CUSTOMER
from dunning_case import as_later_premium
from holder_case import RISK, HolderCase
from oversight_case import approve, release
from backend.automation import worker
from backend.database import access_store, applications as store, oversight_store
from backend.database.migrations import runner
from backend.jobs import daily, legal_agent, legal_daily, legal_opinions, market_refresh, rulesets, waiting
from backend.modules.billing import dunning
from backend.modules.oversight import journal, register, sampling
from backend.modules.products.demo_tariff import calculate_demo
from backend.processes import event_catalog, opinions, staff_tasks
from backend.processes.portal_access import service as portal_access

TODAY = today()
STAFF = ["anna", "bernd", "carla", "dora"]
LEADER = {"username": "lena", "roles": ["internal", "management"], "customer_id": None}
BASE = "/api/internal/oversight"


def ahead(days):
    return str(TODAY + timedelta(days=days))


def switch(code, state="paused", actor="lena", leads=True):
    return oversight_store.switch(code, state, "Prüfung", actor, leads, rulesets.current())


class RegisterTests(unittest.TestCase):
    def test_every_event_without_a_person_belongs_to_a_process(self):
        listed = {event for process in register.PROCESSES.values() for event in process.events}
        automatic = {event for events in event_catalog.JOB_EVENTS.values() for event in events}
        automatic.update(event_catalog.AGENT_EVENTS + event_catalog.MARKET_EVENTS + event_catalog.OPINION_EVENTS + event_catalog.LEGAL_CLI_EVENTS)
        self.assertEqual(automatic - listed, set())
        self.assertEqual(listed - set(event_catalog.triggers()), set())
        # Auch eine Regel, die auf eine Eingabe folgt, gehört dazu. Eine Nachricht schreibt dagegen der Kunde.
        self.assertEqual(set(staff_tasks.BY_RULE) - listed, {"customer_message"})

    def test_every_job_and_ruleset_is_listed(self):
        self.assertLessEqual({job for job, _ in daily.JOBS}, set(register.PROCESSES))
        self.assertEqual(set(rulesets.current()), set(register.PROCESSES))
        self.assertTrue(all(rulesets.current().values()))
        for process in register.PROCESSES.values():
            self.assertLessEqual(set(process.opinions), set(opinions.SCOPES), process.code)
        # Wer über Kunden entscheidet, wird in Stichproben geprüft.
        self.assertLessEqual({process.code for process in register.PROCESSES.values() if process.decides}, set(sampling.SOURCES))

    def test_no_process_is_missing_from_the_documentation(self):
        text = Path("docs/betrieb/aufsicht-automatik.md").read_text()
        for process in register.PROCESSES.values():
            self.assertIn(f"`{process.code}`", text)

    def test_incomplete_entries_are_refused(self):
        with self.assertRaisesRegex(ValueError, "unvollständig"):
            replace(register.PROCESSES["dunning"], provisions="")


class OversightCase(HolderCase):
    def setUp(self):
        super().setUp()
        staff = patch.object(oversight_store.auth, "staff_names", lambda *_: STAFF)
        staff.start()
        self.addCleanup(staff.stop)

    def count(self, table):
        return self.rows(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]

    def pending_application(self, name="Berta"):
        """Antrag, dessen Abschluss noch aussteht."""
        customer = dict(DEMO_CUSTOMER, first_name=name, last_name=name, email=f"{name.lower()}@example.invalid", street=name)
        return store.submit(RISK, calculate_demo(RISK), ahead(5), customer=customer, channel="internal")["id"]


class SwitchTests(OversightCase):
    begins_in = -270

    def test_every_daily_job_stops_and_continues(self):
        for trial in (register.SMALL_CLAIMS, register.RECOURSE):
            release(trial, rulesets.current()[trial])
        for job, run in daily.JOBS:
            with self.subTest(job):
                switch(job)
                if job in (register.SMALL_CLAIMS, register.RECOURSE):  # Angehalten rechnen sie weiter mit, siehe tests/test_kleine_schaeden.py und tests/test_rueckgriff.py
                    self.assertNotIn("held", run())
                    switch(job, "running")
                    continue
                before = self.count("job_runs")
                result = run()
                self.assertEqual((result["held"], result["checked"], self.count("job_runs")), ("paused", 0, before))
                self.assertIn("nicht ausgeführt. Angehalten.", daily.summary(result))
                self.assertEqual(switch(job, "running")["state"], "running")
                self.assertNotIn("held", run())

    def test_applications_wait_and_none_is_lost(self):
        switch(register.CONCLUSION)
        application = self.pending_application()
        daily.run_conclusions()
        self.assertEqual([row["outcome"] for row in self.rows("SELECT outcome FROM application_decisions WHERE application_id = ?", application)], ["submitted"])
        self.assertEqual(waiting.counts([register.CONCLUSION])[register.CONCLUSION], 1)
        switch(register.CONCLUSION, "running")
        daily.run_conclusions()
        self.assertEqual(len(self.rows("SELECT 1 FROM issued_policies WHERE application_id = ?", application)), 1)

    def test_a_person_may_conclude_a_held_application(self):
        switch(register.CONCLUSION)
        result = store.issue_by_staff(self.pending_application())
        self.assertEqual((result["status"], result["policy_id"] is None), ("issued", False))

    def test_dunning_waits_and_a_pause_during_the_run_stops_it(self):
        as_later_premium(self)
        day = str(date.fromisoformat(self.rows("SELECT MAX(due_date) AS day FROM invoices")[0]["day"]) + timedelta(days=30))
        original = dunning.policies_to_check

        def pause_after_the_selection(db, today):
            found = original(db, today)
            with closing(sqlite3.connect(store_path())) as other, other:
                other.execute("""INSERT INTO automation_switches (process, state, reason, recorded_by, recorded_at, effective_at)
                                 VALUES ('dunning', 'paused', 'Mitten im Lauf', 'lena', '2099-01-01T00:00:00+00:00', '2099-01-01')""")
            return found
        with self.at(day):
            with patch.object(dunning, "policies_to_check", pause_after_the_selection):
                stopped = daily.run_dunning(day)
            self.assertEqual((stopped["created"], stopped["failed"], self.count("dunning_notices")), (0, 0, 0))
            self.assertIsNone(self.rows("SELECT finished_at FROM job_runs WHERE id = ?", stopped["run_id"])[0]["finished_at"])
            self.assertEqual(daily.run_dunning(day)["held"], "paused")
            switch("dunning", "running")
            self.assertEqual(daily.run_dunning(day)["created"], 1)

    def test_a_held_job_is_repeated_on_the_same_day(self):
        switch("mailbox")
        self.assertIn("held", {result["job"]: result for result in daily.run_if_due()}["mailbox"])
        switch("mailbox", "running")
        self.assertEqual([result["job"] for result in daily.run_if_due()], ["mailbox"])

    def test_requests_outside_the_daily_run_stop_too(self):
        for code in (register.EVENTS, register.INVITATIONS, register.WITHDRAWALS):
            switch(code)
        store.change_policy(self.pid, {"family": "Couple"}, ahead(100), "Heirat")
        self.assertFalse(worker.process_next())
        with patch.object(access_store, "due_orders", lambda *_: [1]), patch.object(access_store, "prepare", side_effect=AssertionError, create=True):
            portal_access.send_due()

    def test_background_work_on_other_stores_stops(self):
        for code in (register.LEGAL, register.OPINIONS, register.AGENT, register.MARKET):
            switch(code)
        with patch.object(legal_daily.legal_store, "due_feeds", side_effect=AssertionError):
            self.assertEqual(legal_daily.run_due(), [])
        with patch.object(market_refresh.market_store, "due", side_effect=AssertionError):
            self.assertEqual(list(market_refresh.run_due()), [])
        with patch.object(legal_opinions, "take_over", side_effect=AssertionError):
            legal_opinions.run()
        with patch.object(legal_agent, "status", lambda task=None: {"ready": True}), patch.object(legal_agent.legal_store, "next_agent_order", lambda tasks: {"id": 1}), \
                patch.object(legal_agent.own_server, "configured", lambda: None), patch.object(legal_agent, "_Work", side_effect=AssertionError):
            self.assertEqual(legal_agent.run_pending(), [])

    def test_switching_needs_a_reason_and_the_right_state(self):
        with self.assertRaisesRegex(ValueError, "Begründung"):
            oversight_store.switch("dunning", "paused", " ", "lena", True, rulesets.current())
        with self.assertRaisesRegex(ValueError, "nicht angehalten"):
            switch("dunning", "running")
        switch("dunning")
        with self.assertRaisesRegex(ValueError, "läuft gerade nicht"):
            switch("dunning")
        with self.assertRaises(oversight_store.UnknownProcess):
            switch("unbekannt")

    def test_entries_are_final(self):
        switch("dunning")
        with closing(store.open_store()) as db:
            for statement in ("UPDATE automation_switches SET state = 'running'", "DELETE FROM automation_switches", "DELETE FROM automation_releases",
                              "UPDATE automation_releases SET test = 'x'"):
                with self.subTest(statement), self.assertRaisesRegex(sqlite3.IntegrityError, "final"):
                    db.execute(statement)


def store_path():
    from backend.database.paths import contracts_path
    return contracts_path()


class ReleaseTests(OversightCase):
    begins_in = -270

    def release(self, impact="Keine Nachteile für Kunden", test="Testreihe bestanden", released=(), ruleset="dunning-neu"):
        return oversight_store.release_rules("dunning", ruleset, test, impact, "lena", True, rulesets.current(), set(released))

    def test_a_new_ruleset_waits_for_test_impact_and_release(self):
        with patch.object(dunning, "RULES", replace(dunning.RULES, version="dunning-neu")):
            self.assertEqual(daily.run_dunning()["held"], "unreleased")
            for values, message in (({"test": ""}, "Test"), ({"impact": ""}, "Folgenabschätzung"), ({"ruleset": "dunning-alt"}, "neu laden")):
                with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                    self.release(**values)
            self.assertEqual(self.release()["state"], "running")
            self.assertNotIn("held", daily.run_dunning())
            with self.assertRaisesRegex(ValueError, "keine Freigabe"):
                self.release()
        self.assertNotIn("held", daily.run_dunning())  # Die frühere Version bleibt freigegeben.

    def test_processes_without_decisions_need_no_impact_note(self):
        with patch.dict(oversight_store.PROCESSES, {}), closing(store.open_store()) as db:
            self.assertEqual(journal.standing(db, "mailbox", "postfach-neu"), "unreleased")
        with patch.object(rulesets, "current", lambda: {**CURRENT, "mailbox": "postfach-neu"}):
            self.assertEqual(oversight_store.release_rules("mailbox", "postfach-neu", "Test", None, "lena", True, rulesets.current(), set())["state"], "running")

    def test_a_new_process_needs_released_opinions(self):
        with closing(store.open_store()) as db, db:
            db.execute("DROP TRIGGER automation_releases_stay")
            db.execute("DELETE FROM automation_releases WHERE process = 'dunning'")
        ruleset = dunning.RULES.version
        with self.assertRaisesRegex(ValueError, "G1, B13"):
            self.release(ruleset=ruleset)
        self.release(ruleset=ruleset, released=("G1", "B13"))

    def test_setup_adopts_the_shipped_rules_once(self):
        shipped = {code: version for code, version in rulesets.current().items() if not oversight_store.PROCESSES[code].trial}
        self.assertEqual(set(rulesets.current()) - set(shipped), {"small-claims", "recourse-demands"})  # Rechnet nur mit, bis jemand die Regel freigibt
        with closing(store.open_store()) as db:
            self.assertEqual({row["process"]: row["ruleset"] for row in db.execute("SELECT * FROM automation_releases WHERE origin = 'initial'")}, shipped)
            journal.adopt(db, {"dunning": "spätere Version"}, "2099-01-01T00:00:00+00:00")
            self.assertFalse(journal.released(db, "dunning", "spätere Version"))
        self.assertEqual(runner.LATEST, 65)


CURRENT = rulesets.current()


class SampleTests(OversightCase):
    def test_one_case_per_process_and_month_and_never_twice(self):
        for name in ("Berta", "Cora", "Dana"):
            self.pending_application(name)
        daily.run_conclusions()
        with patch.object(sampling, "rank", lambda process, number: 9999):
            oversight_store.supervise()
            oversight_store.supervise()
        self.assertEqual(self.count("automation_samples"), 1)
        with patch.object(sampling, "RULES", replace(sampling.RULES, percent=100)):
            oversight_store.supervise()
        self.assertEqual(self.count("automation_samples"), 4)  # Ada und drei weitere Anträge

    def test_the_rule_and_not_the_moment_selects(self):
        self.assertEqual(sampling.rank("dunning", 7), sampling.rank("dunning", 7))
        share = sum(sampling.rank("dunning", number) < 500 for number in range(20000)) / 20000
        self.assertAlmostEqual(share, 0.05, delta=0.006)

    def test_review_keeps_result_and_needs_a_note_for_a_deviation(self):
        oversight_store.supervise()
        [sample] = self.rows("SELECT * FROM automation_samples")
        with self.assertRaisesRegex(ValueError, "Abweichung"):
            oversight_store.review_sample(sample["id"], "deviation", "", "anna")
        with self.assertRaises(ValueError):
            oversight_store.review_sample(sample["id"], "egal", "x", "anna")
        oversight_store.review_sample(sample["id"], "deviation", "Alter falsch berechnet", "anna")
        with self.assertRaisesRegex(ValueError, "bereits geprüft"):
            oversight_store.review_sample(sample["id"], "correct", None, "anna")
        with self.assertRaises(oversight_store.UnknownProcess):
            oversight_store.review_sample(999, "correct", None, "anna")
        overview = oversight_store.overview(rulesets.current())
        self.assertEqual((overview["samples"][0]["outcome"], overview["samples"][0]["policy_id"]), ("deviation", self.pid))
        self.assertEqual({p["code"]: p for p in overview["processes"]}[register.CONCLUSION]["figures"]["samples"], {"correct": 0, "deviation": 1, "open": 0})


class ReportTests(OversightCase):
    def test_monthly_report_without_names(self):
        daily.run_all()
        daily.run_oversight()
        [report] = self.rows("SELECT * FROM automation_reports")
        first = TODAY.replace(day=1)
        self.assertEqual(report["period"], (first - timedelta(days=1)).isoformat()[:7])
        content = json.loads(report["content"])
        self.assertEqual((set(content["processes"]), set(content["without_owner"])), (set(register.PROCESSES), set(register.PROCESSES)))
        following = (first + timedelta(days=32)).replace(day=1)
        switch("dunning")
        oversight_store.assign_owner("dunning", "anna", "bernd", "lena")
        with self.at(str(following)):
            daily.run_oversight(str(following))
        latest = self.rows("SELECT * FROM automation_reports ORDER BY id")[-1]
        content = json.loads(latest["content"])
        conclusion = content["processes"][register.CONCLUSION]
        self.assertEqual((latest["period"], conclusion["cases"], conclusion["without_person"]), (str(TODAY)[:7], 1, 100.0))
        self.assertEqual(content["processes"]["dunning"]["pauses"], 1)
        self.assertNotIn("dunning", content["without_owner"])
        for name in ("lena", "anna", "bernd"):
            self.assertNotIn(name, latest["content"])

    def test_share_counts_cases_a_person_had_to_clarify(self):
        similar = store.submit(RISK, calculate_demo(RISK), ahead(5), customer=dict(DEMO_CUSTOMER, street="Neuer Weg"))["id"]
        store.resolve_identity(similar, None, True)
        figures = {p["code"]: p["figures"] for p in oversight_store.overview(rulesets.current())["processes"]}
        self.assertEqual((figures[register.CONCLUSION]["cases"], figures[register.CONCLUSION]["without_person"]), (2, 50.0))
        self.assertIsNone(figures["mailbox"]["cases"])
        self.assertIsNone(figures[register.LEGAL]["runs"])


class RightsTests(OversightCase):
    begins_in = -270

    def person(self, name):
        return dict(USERS["internal"], username=name)

    def test_only_management_assigns_and_responsible_persons_control(self):
        body = {"owner": "anna", "deputy": "bernd"}
        self.assertEqual(request(f"{BASE}/processes/dunning/owner", body, self.person("anna")).status, 403)
        for wrong in ({"owner": "anna", "deputy": "anna"}, {"owner": "anna", "deputy": "fremd"}):
            self.assertEqual(request(f"{BASE}/processes/dunning/owner", wrong, LEADER).status, 400)
        reason = {"reason": "Häufung von Beschwerden"}
        self.assertEqual(request(f"{BASE}/processes/dunning/pause", reason, self.person("anna")).status, 403)
        self.assertEqual(request(f"{BASE}/processes/dunning/owner", body, LEADER).status, 200)
        self.assertEqual(request(f"{BASE}/processes/dunning/owner", body, LEADER).status, 400)
        self.assertEqual(request(f"{BASE}/processes/dunning/pause", reason, self.person("carla")).status, 403)
        self.assertEqual(request(f"{BASE}/processes/dunning/pause", reason, self.person("bernd")).json()["process"]["state"], "paused")
        found = {p["code"]: p for p in request(BASE, None, self.person("anna")).json()["processes"]}
        self.assertEqual((found["dunning"]["state"], found["dunning"]["can_control"], found["mailbox"]["can_control"]), ("paused", True, False))
        self.assertIsNotNone(found["dunning"]["waiting"])
        self.assertIsNone(found["mailbox"]["waiting"])
        self.assertEqual(request(f"{BASE}/processes/dunning/resume", reason, self.person("anna")).json()["process"]["state"], "running")
        self.assertIn(request(f"{BASE}/processes/fremd/pause", reason, LEADER).status, (400, 404))
        for area in ("customer", "technical"):
            self.assertEqual(request(BASE, None, USERS[area]).status, 403)

    def test_one_person_alone_can_not_adopt_an_adjustment(self):
        adjustment = store.preview_adjustment("phv-demo", "demo-2", "5", str(TODAY), "Kosten", "lena")
        path = f"/api/internal/premium-adjustments/{adjustment['id']}/approve"
        self.assertEqual([request(path, {}, LEADER).status for _ in range(2)], [200, 400])
        self.assertEqual(self.count("premium_adjustment_decisions"), 0)
        self.assertEqual(approve(adjustment["id"], "bernd")["decided_by"], "bernd")


if __name__ == "__main__":
    unittest.main()
