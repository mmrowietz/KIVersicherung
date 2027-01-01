"""IT-Betrieb: Sicherungen, Systemverzeichnis, Dienstleister und Notfallplan, siehe docs/betrieb/it-betrieb.md. Alle Angaben sind erfunden."""
import io
import json
import os
import re
import sqlite3
import stat
import unittest
from contextlib import closing, redirect_stdout
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from api_client import USERS, request
from business_time import today
from holder_case import HolderCase
from backend.auth import service as auth
from backend.database import backups, clock, governance_store, it_store, oversight_store, worklist_store
from backend.database.paths import DATABASES, backup_dir, contracts_path, data_dir
from backend.database.store import open_store
from backend.jobs import backups as command
from backend.jobs import daily, rulesets
from backend.modules.governance.register import MISSING
from backend.modules.it_operations import rules, systems
from backend.modules.oversight.register import IT_OPERATIONS

BASE, PASSWORD = "/api/internal/it-operations", "Nur-fuer-Tests-4711"
ANNA = USERS["internal"]
RATED = {"code": "github", "kind": "ict", "important": False, "person": "anna"}


class RuleTests(unittest.TestCase):
    def test_deadlines(self):
        self.assertTrue(rules.test_due("2027-01-08", None))
        self.assertEqual([rules.test_due(day, "2027-01-01") for day in ("2027-01-07", "2027-01-08")], [False, True])
        self.assertEqual([rules.plan_due(day) for day in ("2027-03-01", "2028-02-29")], ["2028-03-01", "2029-02-28"])


class OperationsCase(HolderCase):
    def setUp(self):
        super().setUp()
        for name, roles in (("anna", ["internal"]), ("max", ["internal", "management"]), ("mia", ["internal", "management"])):
            auth.create_user(name, PASSWORD, roles)

    def later(self, days):
        return self.at(today() + timedelta(days=days))

    def reasons(self):
        with closing(open_store()) as db:
            return {key: due for key, _, _, due, _ in it_store.problems(db, clock.today())}

    def damage(self, name):
        path = backup_dir() / name / "automation.db.gz"
        content = path.read_bytes()
        path.write_bytes(content[:-1] + bytes([content[-1] ^ 1]))


class BackupTests(OperationsCase):
    def test_a_backup_contains_every_database_and_restores_without_the_application(self):
        (data_dir() / "anhaenge").mkdir()
        (data_dir() / "anhaenge" / "datei-1").write_bytes(b"Foto")
        made = it_store.back_up("cli")
        self.assertEqual({entry["name"] for entry in made["entries"]}, {locate().name for locate, _ in DATABASES if locate().is_file()} | {"anhaenge"})
        with closing(sqlite3.connect(contracts_path())) as db, db:
            db.execute("CREATE TABLE nachher (x)")
        contracts_path().rename(contracts_path().with_suffix(".defekt"))
        target = data_dir() / "neu"
        out = io.StringIO()
        with redirect_stdout(out):
            command.main(["list"])
            command.main(["restore", made["folder"], str(target)])
        self.assertIn(made["folder"], out.getvalue())
        self.assertEqual((target / "anhaenge" / "datei-1").read_bytes(), b"Foto")
        with closing(sqlite3.connect(target / "automation.db")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM issued_policies").fetchone()[0], 1)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name = 'nachher'").fetchone())
        self.assertFalse(contracts_path().exists())

    def test_files_are_private_and_nothing_is_overwritten(self):
        name = it_store.back_up("cli")["folder"]
        folder = backup_dir() / name
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)
        self.assertEqual({stat.S_IMODE(path.stat().st_mode) for path in folder.iterdir()}, {0o600})
        full = data_dir() / "voll"
        full.mkdir()
        (full / "wichtig").write_text("x")
        for target in (full, full / "wichtig"):
            with self.subTest(target.name), self.assertRaises(backups.BackupError):
                backups.restore(name, target)
        for wrong in ("../" + name, "20270101T000000000000", ""):
            with self.subTest(wrong), self.assertRaises(backups.BackupError):
                backups.restore(wrong, data_dir() / "ziel")

    def test_the_trial_finds_damage_and_leaves_no_copy(self):
        name = it_store.back_up("cli")["folder"]
        self.assertEqual(it_store.rehearse("cli")["problems"], [])
        self.damage(name)
        self.assertIn("beschädigt", it_store.rehearse("cli")["problems"][0])
        self.assertEqual([path.name for path in backup_dir().iterdir()], [name])
        self.assertIn("backup-test", self.reasons())
        with patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as stopped:
            command.main(["test"])
        self.assertEqual(stopped.exception.code, 1)

    def test_changed_counts_are_a_difference(self):
        name = it_store.back_up("cli")["folder"]
        path = backup_dir() / name / backups.MANIFEST
        content = json.loads(path.read_text())
        content["entries"][0]["tables"]["issued_policies"] = 7
        path.write_text(json.dumps(content))
        self.assertIn("issued_policies enthält 1 statt 7", backups.rehearse(name)[0])

    def test_archives_cannot_write_outside_the_target(self):
        (data_dir() / "anhaenge").mkdir()
        (data_dir() / "anhaenge" / "datei-1").write_bytes(b"Foto")
        name = it_store.back_up("cli")["folder"]
        path = backup_dir() / name / backups.MANIFEST
        content = json.loads(path.read_text())
        content["entries"][-1]["files"] = {"andere": "0"}
        path.write_text(json.dumps(content))
        self.assertIn("unerwartete Datei", backups.rehearse(name)[0])

    def test_daily_run_saves_tests_weekly_and_expires(self):
        self.assertEqual((daily.run_it_operations()["created"], len(backups.names())), (3, 1))  # Sicherung, Probe, Verzeichnis
        for days in range(1, 17):
            with self.later(days):
                result = daily.run_it_operations()
                self.assertEqual(result["failed"], 0)
        with closing(open_store()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM backup_tests").fetchone()[0], 3)
            states = it_store.saved(db)
        self.assertEqual([item["removed"] for item in states], [False] * 15 + [True] * 2)
        self.assertEqual(len(backups.names()), 15)

    def test_the_newest_backup_survives_a_long_pause(self):
        it_store.back_up("cli")
        with self.later(60):
            self.assertEqual(it_store._expire(clock.today(), None), 0)
            self.assertIn("backup-late", self.reasons())
        self.assertEqual(len(backups.names()), 1)

    def test_a_failure_stops_no_other_job(self):
        with patch.object(backups.shutil, "disk_usage", return_value=type("Usage", (), {"free": 0})), redirect_stdout(io.StringIO()) as out:
            result = daily.run_it_operations()
        self.assertEqual(result["failed"], 1)
        self.assertIn("zu wenig Speicher", out.getvalue())
        self.assertEqual(backups.names(), [])
        self.assertIn("backup-failed", self.reasons())

    def test_an_aborted_backup_leaves_nothing_behind(self):
        with patch.object(backups, "_pack", side_effect=OSError("voll")), self.assertRaises(OSError):
            backups.create()
        self.assertEqual(list(backup_dir().iterdir()), [])
        old = backup_dir() / ".teil-alt"
        old.mkdir()
        os.utime(old, (0, 0))
        it_store.back_up("cli")
        self.assertFalse(old.exists())

    def test_a_paused_process_saves_nothing_but_people_still_can(self):
        oversight_store.switch(IT_OPERATIONS, "paused", "Umzug", "max", True, rulesets.current())
        daily.run_it_operations()
        self.assertEqual(backups.names(), [])
        self.assertFalse(it_store.overview()["running"])
        self.assertIsNotNone(it_store.back_up("cli"))

    def test_place(self):
        self.assertEqual(backups.place()["code"], "inside")
        with patch.dict(os.environ, {"KIV_BACKUP_DIR": str(data_dir().parent / "kiv-anderer-ordner")}):
            self.assertEqual(backups.place()["code"], "same_disk")
        environment = {key: value for key, value in os.environ.items() if key not in ("KIV_DATA_DIR", "KIV_BACKUP_DIR")}
        with patch.dict(os.environ, environment, clear=True):
            self.assertEqual(backup_dir(), Path(__file__).resolve().parents[1] / "sicherungen")

    def test_records_are_final(self):
        it_store.back_up("cli")
        it_store.rehearse("cli")
        with closing(open_store()) as db:
            for statement in ("DELETE FROM backups", "UPDATE backups SET bytes = 0", "DELETE FROM backup_tests"):
                with self.subTest(statement), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(statement)


class RegisterTests(OperationsCase):
    def test_only_changes_are_stored_and_never_values(self):
        with patch.dict(os.environ, {"KIV_MODEL_KEY": "streng-geheim"}):
            self.assertEqual(it_store.record_systems()[1], 1)
            self.assertEqual(it_store.record_systems()[1], 0)
            with closing(open_store()) as db:
                content = db.execute("SELECT content FROM system_registers").fetchone()[0]
        self.assertNotIn("streng-geheim", content)
        self.assertIn({"name": "KIV_MODEL_KEY", "set": True}, json.loads(content)["settings"])
        self.assertEqual(it_store.record_systems()[1], 1)  # Die Einstellung fehlt wieder

    def test_every_database_of_the_code_is_listed(self):
        source = (Path(systems.ROOT) / "backend" / "database" / "paths.py").read_text()
        self.assertEqual(len(re.findall(r"^def \w+_path\(", source, re.M)), len(DATABASES))

    def test_every_outside_address_of_the_code_is_listed(self):
        found = {host for path in (Path(systems.ROOT) / "backend" / "jobs").rglob("*.py") for host in re.findall(r"https://([a-z0-9-]+(?:\.[a-z0-9-]+)+)", path.read_text())}
        listed = {host for item in systems.collect(lambda switch: False)["outbound"] for host in (item["address"] or "").split(", ")}
        self.assertIn("api.anthropic.com", found)
        self.assertLessEqual(found, listed)


class ProviderTests(OperationsCase):
    def test_used_providers_wait_until_rated(self):
        it_store.record_systems()
        self.assertIn("provider-github", self.reasons())
        entry = request(f"{BASE}/providers", RATED, ANNA).json()["provider"]
        self.assertEqual((entry["title"], entry["person"], entry["notice_needed"]), ("GitHub", "anna", False))
        self.assertNotIn("provider-github", self.reasons())
        auth.disable_user("anna")
        self.assertIn("person-github", self.reasons())

    def test_important_outsourcing_needs_a_resolution_and_a_notice(self):
        new = {"title": "Druckerei", "service": "Briefe drucken", "kind": "outsourcing", "important": True, "person": "anna", "exit_plan": "Zweiter Anbieter"}
        number = governance_store.propose({"kind": "outsourcing", "title": "Druck ausgliedern", "content": "Vertrag"}, "anna")["id"]
        with self.assertRaisesRegex(ValueError, "angenommener"):
            it_store.record_provider({**new, "resolution_id": number}, "anna")
        for name in ("max", "mia"):
            governance_store.vote(number, "approved", None, name)
        entry = it_store.record_provider({**new, "resolution_id": number}, "anna")
        self.assertEqual((entry["code"], entry["notice_needed"]), ("eigen-1", True))
        self.assertIn("notice-eigen-1", self.reasons())
        rest = {key: value for key, value in new.items() if key not in ("title", "service")}
        entry = it_store.record_provider({**rest, "code": "eigen-1", "resolution_id": number, "notified_on": str(today()), "ends_on": str(today())}, "anna")
        self.assertEqual((entry["title"], entry["notice_needed"], entry["ended"]), ("Druckerei", False, True))
        self.assertEqual(it_store.record_provider({**new, "title": "Zweite", "resolution_id": number}, "anna")["code"], "eigen-2")

    def test_wrong_details_are_refused(self):
        for change in ({"kind": "other"}, {"kind": []}, {"important": 1}, {"kind": "none", "important": True}, {"kind": "none", "important": False}, {"person": None}, {"person": "fremd"},
                       {"important": True}, {"code": "fehlt"}, {"code": ["github"]}, {"code": None}, {"notified_on": str(today() + timedelta(days=1))}, {"ends_on": "morgen"},
                       {"contract": 5}, {"exit_plan": "x" * 2001}, {"extra": 1}):
            with self.subTest(change):
                self.assertEqual(request(f"{BASE}/providers", RATED | change, ANNA).status, 400)
        self.assertEqual(it_store.overview()["providers"], [])


class PlanTests(OperationsCase):
    def test_the_draft_has_gaps_that_must_be_filled(self):
        draft = it_store.overview()["plan"]["draft"]
        self.assertLess(len(draft), 3000)
        with self.assertRaisesRegex(ValueError, "fehlen noch Angaben"):
            governance_store.propose({"kind": "emergency", "title": "Plan", "content": draft}, "anna")
        self.assertEqual(governance_store.propose({"kind": "emergency", "title": "Plan", "content": draft.replace(MISSING, "Max")}, "anna")["state"], "open")

    def test_the_plan_returns_every_year(self):
        daily.run_it_operations()
        self.assertIn("plan", self.reasons())
        number = governance_store.propose({"kind": "emergency", "title": "Plan", "content": "Wortlaut"}, "anna")["id"]
        self.assertNotIn("plan", self.reasons())  # Es wartet die Abstimmung
        for name in ("max", "mia"):
            governance_store.vote(number, "approved", None, name)
        due = rules.plan_due(str(today()))
        self.assertEqual(it_store.overview()["plan"]["due_on"], due)
        early = (clock.date.fromisoformat(due) - today()).days - rules.PLAN_NOTICE_DAYS
        with self.later(early - 1):
            self.assertNotIn("plan", self.reasons())
        with self.later(early):
            self.assertEqual(self.reasons()["plan"], due)


class InterfaceTests(OperationsCase):
    def test_overview_and_worklist(self):
        daily.run_it_operations()
        data = request(BASE, None, ANNA).json()
        self.assertEqual((len(data["backups"]), data["backups"][0]["test"]["outcome"], data["place"]["code"]), (1, "passed", "inside"))
        self.assertEqual({item["key"] for item in worklist_store.overview()["cases"] if item["kind"] == "it-operations"}, {"plan", "provider-github"})
        for user in (USERS["customer"], USERS["technical"]):
            self.assertEqual(request(BASE, None, user).status, 403)


if __name__ == "__main__":
    unittest.main()
