"""Gutachten zur Automatisierung: Zuschnitt, Textprüfung, Übernahme, Freigabe, Wirkung neuer Quellen und Schnittstellen."""
import io
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import opinion_samples as samples
from api_client import USERS, request
from backend.database import legal_store
from backend.database.paths import legal_path
from backend.jobs import legal_opinions
from backend.modules.law_compliance_reporting.legal import opinions as rules
from backend.processes import opinions
from backend.processes.event_catalog import event_catalog
from test_interpretationen import LAWYER, InterpretationCase

SMALL = "B12"  # Ein Gutachten mit Vorgängen des Katalogs
FIRST = opinions.SCOPES[SMALL].events[0]


class ScopeTests(unittest.TestCase):
    def test_every_event_belongs_to_exactly_one_opinion(self):
        data = event_catalog()
        events = {event["code"] for entry in data["catalogs"] for event in entry["catalog"]["events"]} | {event["code"] for event in data["general"]["events"]}
        named = [event for item in opinions.SCOPES.values() for event in item.events]
        self.assertEqual(sorted(named), sorted(events))
        self.assertEqual({item.kind for item in opinions.SCOPES.values() if item.events}, {"existing"})
        self.assertLessEqual({item.area for item in opinions.SCOPES.values()}, set(opinions.AREAS))
        self.assertTrue(all(item.events or item.kind != "existing" for item in opinions.SCOPES.values()))

    def test_stored_texts_are_readable_and_up_to_date(self):
        found, unreadable = legal_opinions.texts()
        self.assertEqual(unreadable, {})
        self.assertEqual({code: text.subject for code, text in found.items()}, {code: opinions.subjects()[code] for code in found})
        known = {f"{code.lower()}.toml" for code in opinions.SCOPES}
        self.assertLessEqual({path.name for path in opinions.TEXTS.glob("*.toml")}, known)


class CheckTests(unittest.TestCase):
    def test_incomplete_texts_are_rejected(self):
        good = samples.opinion(SMALL)
        self.assertEqual(rules.check(good).ratings[0]["provisions"], [{"act": "vvg", "key": "p28", "label": "§ 28 VVG"}])
        rating, source = good["ratings"][0], good["sources"][0]
        for changes in ({"extra": "x"}, {"question": ""}, {"question": 3}, {"written_on": "2026-13-01"}, {"certainty": "sicher"}, {"certainty": []}, {"sections": []}, {"sections": [{"title": "Nur Titel"}]},
                        {"minimum": ""}, {"short_answer": "Ohne Beleg im Text."}, {"short_answer": "Ein Beleg fehlt [1] [2]."}, {"sources": []}, {"subject": "kurz"}, {"builds_on": "G1"},
                        {"ratings": [rating | {"level": "5"}]}, {"ratings": [rating | {"provisions": ""}]}, {"ratings": [rating | {"provisions": "irgendein Gesetz"}]}, {"ratings": [rating, rating]},
                        {"ratings": [rating | {"title": "Beides"}]}, {"ratings": [rating | {"level": "open", "provisions": ""}]}, {"sources": [source | {"quote": "kurz"}]},
                        {"sources": [source | {"kind": "buch"}]}, {"sources": [source | {"direction": "x"}]}, {"sources": [source | {"place": "2"}]}):
            with self.subTest(changes), self.assertRaises(ValueError):
                rules.check(good | changes)
        self.assertRaises(ValueError, rules.check, [])

    def test_level_without_a_person_needs_no_minimum(self):
        self.assertEqual(rules.check(samples.opinion(SMALL, level="0", minimum="")).minimum, "")
        self.assertEqual(rules.check(samples.opinion(SMALL, level="open", open_points="Die Quellen reichen nicht aus.")).ratings[0]["level"], "open")


class OpinionCase(InterpretationCase):
    def setUp(self):
        super().setUp()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        for item in (patch.object(opinions, "TEXTS", self.folder),):
            item.start()
            self.addCleanup(item.stop)
        self.law("Text der Vorschrift.")
        self.decide("KORE1", reasons=("Der Kläger klagt.", samples.DECISION["quote"]))

    def write(self, code=SMALL, **changes):
        samples.write(self.folder, code, **changes)

    def taken(self, code=SMALL, **changes):
        self.write(code, **changes)
        self.assertEqual(legal_opinions.take_over(), ([code], {}))
        return self.get(f"opinions/{code}")["versions"][0]["id"]

    def get(self, path, user=USERS["internal"], base="/api/internal/legal/"):
        answer = request(base + path, None, user)
        self.assertEqual(answer.status, 200)
        return answer.json()

    def version(self, number, code=SMALL):
        return next(item for item in self.get(f"opinions/{code}")["versions"] if item["id"] == number)

    def state(self, number, code=SMALL):
        return self.version(number, code)["state"]["id"]

    def judge(self, number, action="release", user=LAWYER, **body):
        body = body or ({"reasons": self.version(number)["reasons"]} if action == "release" else {"reason": "Die Herleitung ist zu kurz."})
        return self.send(f"opinion-versions/{number}/{action}", body, user)[0]


class TakeOverTests(OpinionCase):
    def test_valid_text_is_stored_once_with_exact_quotes(self):
        number = self.taken(sources=(samples.VVG, samples.DECISION))
        self.assertEqual(legal_opinions.take_over(), ([], {}))
        found = self.version(number)
        self.assertEqual([(item["name"][:6], item["quote"]) for item in found["sources"]], [("§ 28 V", samples.VVG["quote"]), ("BGH IV", samples.DECISION["quote"])])
        self.assertEqual((found["state"]["id"], found["actor"], found["model"], found["ruleset"]), ("proposed", "Claude", "testmodell", "gutachten-v1"))
        with closing(sqlite3.connect(legal_path())) as db:
            self.assertNotIn(samples.DECISION["quote"], db.execute("SELECT content FROM legal_opinion_versions").fetchone()[0])
            for table in ("versions", "ratings", "sources"):
                for statement in (f"DELETE FROM legal_opinion_{table}", f"UPDATE legal_opinion_{table} SET {'code' if table == 'versions' else 'number'} = 1"):
                    with self.subTest(statement), self.assertRaises(sqlite3.IntegrityError):
                        db.execute(statement)

    def test_wrong_quotes_and_missing_sources_block_only_that_text(self):
        self.write("G1")
        self.write(SMALL, sources=(samples.VVG | {"quote": "Steht so nirgends im Gesetz."},))
        self.write("B13", sources=(samples.VVG | {"act": "dsgvo", "key": "art22"},))
        self.write("B14", sources=(samples.DECISION | {"id": "KORE9"},))
        (self.folder / "b15.toml").write_text("kein = toml = hier", encoding="utf-8")
        taken, failed = legal_opinions.take_over()
        self.assertEqual((taken, sorted(failed)), (["G1"], ["B12", "B13", "B14", "B15"]))
        self.assertIn("nicht wörtlich", failed[SMALL])
        shown = {item["code"]: item for item in self.get("opinions")["opinions"]}
        self.assertEqual({code: shown[code]["state"]["id"] for code in ("G1", SMALL, "B15", "B1")}, {"G1": "proposed", SMALL: "blocked", "B15": "blocked", "B1": "missing"})
        self.assertIn("nicht wörtlich", self.get(f"opinions/{SMALL}")["obstacle"])
        self.write(SMALL)  # Der nächste Lauf übernimmt den berichtigten Text
        self.assertEqual(legal_opinions.take_over()[0], [SMALL])

    def test_rated_provision_must_be_stored(self):
        self.write(ratings=[item | {"provisions": "Art. 22 DSGVO"} for item in samples.opinion(SMALL)["ratings"]])
        self.assertIn("nicht im Bestand", legal_opinions.take_over()[1][SMALL])

    def test_ratings_must_match_the_scope(self):
        for code, changes in ((SMALL, {"ratings": samples.opinion(SMALL)["ratings"][1:]}), ("N1", {"ratings": []}), ("N1", {"ratings": samples.opinion(SMALL)["ratings"][:1]}),
                              (SMALL, {"builds_on": ["B1"]}), ("G1", {"builds_on": ["G1"]})):
            with self.subTest(code, changes=changes):
                self.write(code, **changes)
                self.assertRaises(ValueError, opinions.read, code)

    def test_run_never_stops_the_server(self):
        self.write()
        out = io.StringIO()
        with redirect_stdout(out), patch.object(legal_store, "new_opinions", side_effect=sqlite3.OperationalError("gesperrt")):
            legal_opinions.run()
        self.assertIn("fehlgeschlagen", out.getvalue())
        with redirect_stdout(out):
            legal_opinions.run()
            self.assertEqual(legal_opinions.main(["--check", SMALL]), 0)
            self.write(subject="0" * 16)
            self.assertEqual(legal_opinions.main(["--check", SMALL]), 1)
        self.assertIn(f"Gutachten übernommen: {SMALL}.", out.getvalue())

    def test_empty_legal_database_waits(self):
        self.write()
        legal_path().unlink()
        self.assertEqual(legal_opinions.take_over(), ([], {}))
        self.assertIn("leer", self.get(f"opinions/{SMALL}")["obstacle"])
        self.assertFalse(legal_path().exists())


class DecisionTests(OpinionCase):
    def test_release_needs_role_and_current_reasons(self):
        number = self.taken()
        self.assertEqual(self.judge(number, user=USERS["internal"]), 403)
        self.assertEqual(self.judge(number, reasons=["Veralteter Anlass"]), 400)
        self.assertEqual(self.judge(number), 200)
        self.assertEqual(self.state(number), "released")
        self.assertEqual(self.judge(number + 1, reasons=[]), 404)

    def test_newer_version_waits_beside_the_released_one(self):
        first = self.taken()
        self.judge(first)
        second = self.taken(level="0", minimum="")
        item = next(entry for entry in self.get("opinions")["opinions"] if entry["code"] == SMALL)
        self.assertEqual((item["state"]["id"], item["levels"], item["waiting"]), ("released", ["2"], second))
        self.judge(second)
        self.assertEqual((self.state(first), self.state(second)), ("superseded", "released"))
        self.assertEqual(self.judge(second, "reject"), 200)
        self.assertEqual(self.state(second), "rejected")

    def test_changed_law_and_new_decisions_call_for_a_recheck(self):
        number = self.taken()
        self.judge(number)
        self.decide("KORE2", file="IV ZR 2/20")
        self.assertEqual(self.state(number), "recheck")
        self.assertEqual(self.judge(number), 200)
        self.law("Text der Vorschrift. Ein neuer Satz.")
        self.assertEqual((self.state(number), self.version(number)["broken"]), ("recheck", False))
        self.law("Ganz anderer Wortlaut.")
        self.assertTrue(self.version(number)["broken"])
        self.assertEqual(self.judge(number), 400)

    def test_recalled_decision_removes_the_wording(self):
        number = self.taken(sources=(samples.DECISION,))
        self.decide("KORE1", deleted=True)
        found = self.version(number)
        self.assertEqual((found["sources"][0]["quote"], found["broken"]), (None, True))

    def test_changed_event_blocks_the_release(self):
        number = self.taken()
        with patch.object(opinions, "subjects", lambda: {SMALL: "0" * 16}):
            self.assertTrue(self.version(number)["broken"])
            self.assertEqual(self.judge(number), 400)

    def test_unreleased_basis_puts_the_opinion_under_reservation(self):
        basis, number = self.taken("G1"), self.taken(builds_on=["G1"])
        self.assertEqual(self.version(number)["reservation"], ["G1 " + opinions.SCOPES["G1"].title])
        self.send(f"opinion-versions/{basis}/release", {"reasons": []}, LAWYER)
        self.assertEqual(self.version(number)["reservation"], [])


class InterfaceTests(OpinionCase):
    def test_overview_counts_every_event_and_technical_view_has_no_texts(self):
        self.taken()
        data = self.get("opinions")
        self.assertEqual(sum(sum(area["counts"].values()) for area in data["areas"]), len(opinions.OF_EVENT))
        self.assertEqual(sum(area["counts"]["2"] for area in data["areas"]), len(opinions.SCOPES[SMALL].events))
        self.assertEqual(self.get("acts")["opinions"], {"written": 1, "planned": 71})
        short = self.get("opinions", USERS["technical"], "/api/technical/")
        item = next(entry for entry in short["opinions"] if entry["code"] == SMALL)
        self.assertEqual((item["events"][0]["code"], item["events"][0]["level"]["id"]), (FIRST, "2"))
        self.assertNotIn("versions", item)

    def test_unknown_opinion_and_foreign_roles(self):
        self.assertEqual(request("/api/internal/legal/opinions/B99", None, USERS["internal"]).status, 404)
        self.assertEqual(request("/api/internal/legal/opinions", None, USERS["customer"]).status, 403)
        self.assertEqual(request("/api/technical/opinions", None, USERS["internal"]).status, 403)


del InterpretationCase, OpinionCase


if __name__ == "__main__":
    unittest.main()
