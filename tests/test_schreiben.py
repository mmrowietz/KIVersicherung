"""Schreiben in Verfahren: mögliche Fristen finden, prüfen, von einer KI benennen lassen und das Verfahren bis dahin offen halten."""
import json
import sqlite3
import unittest
from contextlib import closing

from api_client import request
from holder_case import HolderCase
from model_server import data
from post_case import ReadingModel
from test_verfahren import NOW, Proceedings
from backend.database import applications as store
from backend.database import letter_store, proceeding_store
from backend.jobs import case_sets, readings
from backend.modules.ai.measurement import Invented
from backend.modules.disputes import letter_cases, letters

SERVED = "2026-01-15"
TEXT = "Amtsgericht Musterstadt\nGeschäftsnummer: 12 C 345/26\n\nDie Klageerwiderung ist binnen zwei Wochen einzureichen. Die Belege sind spätestens am Monatsende vorzulegen."


def days(text, served=SERVED):
    return [item["due_on"] for item in letters.places(text, served) if letters.needs_check(item, served)]


class RuleTests(unittest.TestCase):
    def test_no_deadline_in_the_cases_is_missed(self):
        for case in letter_cases.LETTERS:
            found = days(case.text, letter_cases.SERVED)
            for _, day in case.deadlines:
                with self.subTest(case.id):
                    self.assertIn(day, found)

    def test_last_day(self):
        for text, day in (("binnen zwei Wochen", "2026-01-29"), ("innerhalb eines Monats", "2026-02-15"), ("14 Tage", "2026-01-29"), ("bis 3.2.", "2026-02-03"), ("bis 3.1.", "2027-01-03"),
                          ("am 3. März 2026", "2026-03-03"), ("bis 03.03.26", "2026-03-03"), ("in drei Werktagen", "2026-01-18"), ("dreiwöchige", "2026-02-05"), ("ein Jahr", "2027-01-15")):
            with self.subTest(text):
                self.assertEqual(days(text), [day])

    def test_a_month_never_ends_too_late(self):
        self.assertEqual(days("binnen eines Monats", "2026-01-31"), ["2026-02-28"])
        self.assertEqual(days("binnen eines Jahres", "2028-02-29"), ["2029-02-28"])

    def test_a_deadline_without_a_day_is_shown(self):
        for text in ("Antworten Sie spätestens am Monatsende.", "Bitte unverzüglich melden.", "Die Frist läuft.", "bis 31.02.2026"):
            with self.subTest(text):
                self.assertEqual(days(text), [None])

    def test_the_date_of_the_letter_needs_no_check(self):
        self.assertEqual(days("Musterstadt, den 12.01.2026"), [])


class AnswerFormatTests(unittest.TestCase):
    ENTRY = {"label": "Klage erwidern", "kind": "deadline", "quote": "binnen zwei Wochen", "confidence": "high"}

    def read(self, *entries, reference="12 C 345/26"):
        return letters.read({"reference_quote": reference, "deadlines": list(entries)}, letters.build(TEXT, SERVED, ()))

    def test_the_rule_computes_the_day(self):
        reference, deadline = self.read(self.ENTRY)
        self.assertEqual((reference["code"], deadline["due_on"]), ("reference", "2026-01-29"))
        self.assertIsNone(self.read(self.ENTRY | {"quote": "Monatsende"})[1]["due_on"])

    def test_wrong_answers_are_refused(self):
        self.assertRaises(Invented, self.read, self.ENTRY | {"quote": "binnen drei Wochen"})
        self.assertRaises(Invented, self.read, reference="99 X 1/26")
        for change in ({"kind": "x"}, {"label": ""}, {"confidence": None}, {"due_on": "2026-01-29"}):
            with self.subTest(change), self.assertRaises(ValueError):
                self.read(self.ENTRY | change)
        self.assertRaises(ValueError, self.read, self.ENTRY, self.ENTRY)

    def test_every_case_accepts_its_own_answer(self):
        self.assertEqual(case_sets.basis(letters.APPLICATION).ruleset, letters.AI_RULESET)
        for case in letter_cases.LETTERS:
            with self.subTest(case.id):
                asked = case.question()[0]
                self.assertIn(case.reference, asked.messages[1]["content"])
                self.assertRaises(ValueError, case.question()[1], {"deadlines": []})


class LetterCase(Proceedings, HolderCase):
    begins_in = -200

    def setUp(self):
        super().setUp()
        self.accounts()
        self.item = self.object()
        self.proceeding = self.open(self.item)

    def add(self, text=TEXT, **more):
        store.add_letter(self.proceeding["id"], more.get("sender", "Amtsgericht"), more.get("received", NOW(0)), more.get("served", NOW(0)), text, "anna")
        return self.letter()

    def letter(self):
        return self.now(self.proceeding)["letters"][0]

    def rows(self, sql):
        with closing(store.open_store()) as db:
            return [dict(row) for row in db.execute(sql)]


class LetterTests(LetterCase):
    def test_every_place_is_adopted_or_dismissed_before_the_letter_is_done(self):
        letter = self.add()
        self.assertEqual((letter["pending"], [item["quote"] for item in letter["findings"]]), (2, ["zwei Wochen", "spätestens"]))
        with self.assertRaisesRegex(ValueError, "offen: 2"):
            store.close_letter(letter["id"], "anna")
        period, mention = letter["findings"]
        self.assertEqual(period["due_on"], NOW(14))
        store.adopt_finding(letter["id"], period["id"], "Klageerwiderung", NOW(13), "anna")
        store.dismiss_finding(letter["id"], mention["id"], "Gilt nur für die Klägerin", "anna")
        with self.assertRaisesRegex(ValueError, "schon geprüft"):
            store.dismiss_finding(letter["id"], mention["id"], "Noch einmal", "anna")
        store.close_letter(letter["id"], "anna")
        now = self.now(self.proceeding)
        deadline, = now["deadlines"]
        self.assertEqual((deadline["state"], deadline["due_on"], now["letters"][0]["closed"]["recorded_by"]), ("unconfirmed", NOW(13), "anna"))
        self.assertIn("„zwei Wochen“", deadline["source"])
        for action in (lambda: store.close_letter(letter["id"], "anna"), lambda: store.adopt_finding(letter["id"], period["id"], "X", NOW(5), "anna")):
            self.assertRaisesRegex(ValueError, "schon geprüft", action)

    def test_two_places_may_mean_the_same_deadline(self):
        letter = self.add("Antwort binnen zwei Wochen, also bis zum " + NOW(14) + ".")
        for item in letter["findings"]:
            store.adopt_finding(letter["id"], item["id"], "Antwort", NOW(14), "anna")
        self.assertEqual(len(self.now(self.proceeding)["deadlines"]), 1)

    def test_an_open_letter_warns_and_keeps_the_proceeding_open(self):
        self.add("Ihnen wird die Entscheidung übersandt.")
        alert, = next(entry for entry in [item for group in store.list_disputes().values() if isinstance(group, list) for item in group] if entry["id"] == self.item["id"])["deadline_alerts"]
        self.assertEqual((alert["state"], alert["label"]), ("unread", "Schreiben von Amtsgericht"))
        with self.assertRaisesRegex(ValueError, "Schreiben"):
            self.result(self.proceeding, "withdrawn")
        store.close_letter(self.letter()["id"], "anna")
        self.assertEqual(self.result(self.proceeding, "withdrawn")["state"], "ended")
        with self.assertRaises(ValueError):
            self.add("Ein weiteres Schreiben")

    def test_input_is_checked(self):
        for wrong in (dict(text=" "), dict(text="x" * 20001), dict(sender=""), dict(received=NOW(1)), dict(served=NOW(1)), dict(served="gestern")):
            with self.subTest(wrong), self.assertRaises(ValueError):
                self.add(**wrong)
        letter = self.add()
        with self.assertRaisesRegex(ValueError, "bereits gespeichert"):
            self.add()
        for finding, day in ((None, NOW(3)), ("1", NOW(3)), (10 ** 9, NOW(3)), (letter["findings"][0]["id"], NOW(-3)), (letter["findings"][0]["id"], "x")):
            with self.subTest(finding=finding, day=day), self.assertRaises(ValueError):
                store.adopt_finding(letter["id"], finding, "Frist", day, "anna")
        self.assertRaises(ValueError, store.dismiss_finding, letter["id"], letter["findings"][0]["id"], "", "anna")
        self.assertRaises(ValueError, store.close_letter, 10 ** 9, "anna")

    def test_the_database_keeps_everything(self):
        self.add()
        for table in ("proceeding_letters", "proceeding_letter_findings"):
            for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET recorded_by = 'x'"):
                with self.subTest(sql), closing(store.open_store()) as db, self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
        with closing(store.open_store()) as db, self.assertRaisesRegex(sqlite3.IntegrityError, "open letters"):
            row = dict(db.execute("SELECT * FROM proceeding_entries LIMIT 1").fetchone(), id=None, ends=1)
            db.execute(f"INSERT INTO proceeding_entries ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))


class ReadingTests(ReadingModel, LetterCase):
    ANSWER = {"reference_quote": "12 C 345/26", "deadlines": [{"label": "Klageerwiderung einreichen", "kind": "deadline", "quote": "binnen zwei Wochen", "confidence": "high"}]}

    def setUp(self):
        super().setUp()
        self.start_model(lambda body: self.ANSWER)

    def read(self, letter, invented=True):
        return self.post(f"proceeding-letters/{letter['id']}/reading", {"invented": invented})

    def test_the_model_names_places_and_enters_nothing(self):
        letter = self.add()
        self.assertEqual(self.read(letter).status, 200)
        self.assertTrue(self.letter()["reading"])
        self.assertEqual(readings.run_pending(), ["completed"])
        letter = self.letter()
        self.assertEqual((letter["reference"], letter["pending"], self.now(self.proceeding)["deadlines"]), ("12 C 345/26", 2, []))
        self.assertEqual([item["proposal"] and item["proposal"]["label"] for item in letter["findings"]], ["Klageerwiderung einreichen", None])
        self.refused(self.read(letter), "schon gelesen")
        self.assertIn("binnen zwei Wochen", data(self.model.requests[0])["text"])

    def test_an_empty_answer_hides_nothing(self):
        self.model.reply = lambda body: {"reference_quote": "", "deadlines": []}
        letter = self.add()
        self.read(letter)
        readings.run_pending()
        self.assertEqual(self.letter()["pending"], 2)

    def test_locks(self):
        letter = self.add()
        self.refused(self.read(letter, False), "erfunden")
        health = self.add("Der Kläger wurde schwer verletzt. Frist: zwei Wochen.")
        self.refused(self.read(health), "Gesundheit")
        self.assertEqual((readings.run_pending(), self.model.requests), ([], []))

    def test_a_checked_letter_is_not_read_any_more(self):
        letter = self.add("Ohne Inhalt.")
        self.read(letter)
        store.close_letter(letter["id"], "anna")
        self.assertEqual((readings.run_pending(), self.model.requests), (["failed"], []))
        self.refused(self.read(letter), "schon geprüft")

    def test_known_names_do_not_leave(self):
        with closing(store.open_store()) as db:
            _, known = letter_store._known(db, proceeding_store.proceedings.find(db, self.proceeding["id"]))
        name = next(value for value in known if value and len(value) > 2)
        self.read(self.add(f"In Sachen {name}: Antwort binnen zwei Wochen."))
        self.model.reply = lambda body: {"reference_quote": "", "deadlines": []}
        readings.run_pending()
        self.assertNotIn(name, json.dumps(self.model.requests, ensure_ascii=False))


class RouteTests(LetterCase):
    def test_staff_only_and_the_whole_way(self):
        user = {"username": "anna", "roles": ["internal"], "customer_id": None}
        post = lambda path, body, who=user: request("/api/internal/" + path, body, who)
        path = f"proceedings/{self.proceeding['id']}/letters"
        body = {"sender": "Amtsgericht", "received_on": NOW(0), "served_on": NOW(0), "content": "Antwort binnen zwei Wochen, spätestens aber zügig.\n\nBitte unverzüglich melden."}
        self.assertEqual(post(path, body, {"username": "ada", "roles": ["customer"], "customer_id": self.ada}).status, 403)
        self.assertEqual(post(path, {"sender": "x"}).status, 400)
        self.assertEqual(post("proceedings/gibt-es-nicht/letters", body).status, 404)
        letter = post(path, body).json()["dispute"]["proceedings"][-1]["letters"][0]
        first, second = letter["findings"]
        self.assertEqual(post(f"proceeding-letters/{letter['id']}/deadlines", {"finding_id": first["id"], "label": "Antwort", "due_on": NOW(14)}).status, 200)
        self.assertEqual(post(f"proceeding-letters/{letter['id']}/dismissals", {"finding_id": second["id"], "reason": "Nur eine Bitte"}).status, 200)
        self.assertEqual(post(f"proceeding-letters/{letter['id']}/closure", {}).status, 200)
        self.assertEqual(post("proceeding-letters/x/closure", {}).status, 400)


if __name__ == "__main__":
    unittest.main()
