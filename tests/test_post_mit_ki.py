"""Nachrichten einordnen: Hinweise der festen Regel, Prüfung durch eine Person, Ergänzungen der KI und Antworten auf einfache Fragen."""
import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from api_client import request
from business_time import today
from model_server import LABEL, data
from post_case import ANNA, ReadingModel
from file_samples import png
from test_postfach import MailboxCase
from backend.database import ai_store, triage_store, worklist_store
from backend.database import applications as store
from backend.jobs import case_sets, daily, erasure, readings
from backend.modules.ai.measurement import Invented
from backend.modules.customers import conversations, identity, triage, triage_cases
from backend.modules.customers.privacy import retention
from backend.modules.oversight.register import MESSAGE_ANSWERS

DUE = lambda urgent=False: conversations.RULES.due_on(str(today()), urgent)
CONTRACT = "Wie hoch ist mein Beitrag im Jahr?"


def found(*matters, questions=(), confidence="high"):
    """Antwort des Modells. Jeder Eintrag zitiert das erste Wort der letzten Quelle."""
    def reply(body):
        source = data(body)["nachrichten"][-1]
        entry = lambda name, code: {name: code, "source": source["quelle"], "quote": source["text"].split()[0], "confidence": confidence}
        return {"matters": [entry("matter", code) for code in matters], "questions": [entry("question", code) for code in questions]}
    return reply


def matters(text):
    return {item["matter"] for item in triage.marks(text)}


class RuleTests(unittest.TestCase):
    def test_no_declaration_in_the_cases_is_missed(self):
        for case in triage_cases.MESSAGES:
            with self.subTest(case.id):
                self.assertLessEqual({code for code in case.matters if triage.MATTERS[code].patterns}, matters(case.subject) | matters(case.text))

    def test_spelling_does_not_hide_a_declaration(self):
        for text, code in (("KÜNDIGUNG", "termination"), ("Ku\u0308ndigung", "termination"), ("Kün\u00addigung", "termination"), ("Kündi-\ngung", "termination"), ("Storno bitte", "termination"),
                           ("Ich wiederruffe", "withdrawal"), ("Einspuch, nein: EINSPRUCH", "objection"), ("Gerichtstermin", "court"), ("mein Anwalt meldet sich", "complaint")):
            with self.subTest(text):
                self.assertIn(code, matters(text))

    def test_ordinary_messages_stay_ordinary(self):
        for text in ("Wann kommt die Rechnung?", "Ich bin umgezogen.", "Vielen Dank für die Ankündigung.", "Wie hoch ist mein Beitrag?"):
            with self.subTest(text):
                self.assertFalse(triage.is_urgent(matters(text)))

    def test_urgent_messages_are_due_on_the_next_working_day(self):
        for received, due in (("2026-03-02", "2026-03-03"), ("2026-03-06", "2026-03-09"), ("2026-04-02", "2026-04-07")):
            with self.subTest(received):
                self.assertEqual(conversations.RULES.due_on(received, urgent=True), due)


class AnswerFormatTests(unittest.TestCase):
    SOURCES = {"N1": {"code": "N1", "id": 1, "text": "Wie hoch ist mein Beitrag?"}}
    MATTER = {"matter": "question", "source": "N1", "quote": "Wie hoch", "confidence": "high"}
    QUESTION = {"question": "premium", "source": "N1", "quote": "Beitrag", "confidence": "high"}

    def read(self, matters=None, questions=None):
        return triage.read({"matters": [self.MATTER] if matters is None else matters, "questions": [self.QUESTION] if questions is None else questions}, self.SOURCES)

    def test_places_are_kept(self):
        result = self.read()
        self.assertEqual([(item["start"], item["length"]) for item in (*result["matters"], *result["questions"])], [(0, 8), (18, 7)])

    def test_wrong_answers_are_refused(self):
        for change, error in (({"quote": "steht nicht da"}, Invented), ({"source": "N2"}, Invented), ({"matter": "unbekannt"}, ValueError), ({"confidence": "sicher"}, ValueError), ({"more": 1}, ValueError)):
            with self.subTest(change), self.assertRaises(error):
                self.read([self.MATTER | change])
        for matters, questions in (([], []), ([self.MATTER], []), ([self.MATTER | {"matter": "claim"}], None), ([self.MATTER, self.MATTER], None),
                                   ([self.MATTER | {"matter": "other"}, self.MATTER], None), ("x", [])):
            with self.subTest(matters=matters, questions=questions), self.assertRaises(ValueError):
                self.read(matters, questions)

    def test_every_case_accepts_its_own_answer_and_no_empty_one(self):
        for case in triage_cases.MESSAGES:
            entry = lambda name, code: {name: code, "source": "N1", "quote": case.text.split()[0], "confidence": "high"}
            answer = {"matters": [entry("matter", code) for code in case.matters], "questions": [entry("question", code) for code in case.questions]}
            with self.subTest(case.id):
                self.assertEqual(case.question()[1](answer), case.expected)
                self.assertRaises(ValueError, case.question()[1], {"matters": [], "questions": []})
        self.assertEqual(case_sets.basis(triage.APPLICATION).ruleset, triage.AI_RULESET)


class MarkTests(MailboxCase):
    def test_a_possible_termination_is_urgent_and_must_be_classified(self):
        item = self.staff(self.ask("Hiermit kündige ich."))
        self.assertEqual((item["urgent"], item["unclassified"], item["due_on"]), (True, True, DUE(True)))
        mark, = item["triage"]["marks"]
        self.assertEqual((mark["matter"], mark["origin"], mark["quote"], item["triage"]["received_on"]), ("termination", "rule", "kündige", str(today())))
        for action in (lambda: self.write(item, "Danke", "bea"), lambda: store.close_conversation(item["id"], "Erledigt", "bea")):
            with self.assertRaisesRegex(ValueError, "zuerst das Anliegen einordnen"):
                action()
        store.note_conversation(item["id"], "Angerufen", "bea")
        reviewed = store.review_message(item["id"], ["termination"], "", "bea")
        self.assertEqual((reviewed["urgent"], reviewed["unclassified"], reviewed["due_on"]), (True, False, DUE(True)))
        self.assertIn("Kündigung erfassen", reviewed["triage"]["review"]["matters"][0]["step"])
        self.assertEqual(self.write(item, "Wir haben die Kündigung erfasst.", "bea")["state"], "replied")

    def test_dropping_an_urgent_mark_needs_a_reason(self):
        item = self.ask("Ich habe Ihre Kündigung der Aktion gelesen.")
        with self.assertRaisesRegex(ValueError, "Kündigung"):
            store.review_message(item["id"], ["other"], " ", "bea")
        for wrong in ([], ["x"], ["other", "other"], "other", None):
            with self.subTest(wrong), self.assertRaises(ValueError):
                store.review_message(item["id"], wrong, "Grund", "bea")
        found = store.review_message(item["id"], ["other"], "Meint eine Werbeaktion", "bea")
        self.assertEqual((found["urgent"], found["due_on"], len(found["triage"]["marks"])), (False, DUE(), 1))  # Der Hinweis bleibt gespeichert.
        with self.assertRaisesRegex(ValueError, "bereits gespeichert"):
            store.review_message(item["id"], ["other"], "Meint eine Werbeaktion", "bea")

    def test_a_new_message_needs_a_new_look(self):
        item = self.ask("Hiermit kündige ich.")
        store.review_message(item["id"], ["termination"], None, "bea")
        self.write(item, "Und ich lege Widerspruch ein.")
        self.assertTrue(self.staff(item)["unclassified"])
        self.assertFalse(self.staff(item)["triage"]["review"]["current"])

    def test_subject_counts_and_the_customer_sees_no_marks(self):
        item = self.ask("Bitte zum nächsten Termin.", subject="Kündigung")
        self.assertEqual(self.staff(item)["triage"]["marks"][0]["quote"], "Kündigung")
        for name in ("triage", "urgent", "unclassified"):
            self.assertNotIn(name, store.conversation_details(item["id"], customer_id=self.ada))

    def test_urgent_items_lead_the_mailbox_and_the_work_list(self):
        self.ask("Wann kommt die Rechnung?")
        urgent = self.ask("Ich widerrufe.", subject="Zweite")
        self.assertEqual(store.list_conversations()["waiting"][0]["id"], urgent["id"])
        cases = json.dumps(worklist_store.overview()["cases"], ensure_ascii=False)
        self.assertIn("Eilig: mögliche Kündigung", cases)

    def test_the_daily_run_marks_older_messages(self):
        with patch.object(triage, "marks", return_value=[]):
            item = self.ask("Hiermit kündige ich.")
        self.assertFalse(self.staff(item)["urgent"])
        daily.run_mailbox(str(today()))
        daily.run_mailbox(str(today()))
        self.assertEqual([mark["matter"] for mark in self.staff(item)["triage"]["marks"]], ["termination"])

    def test_nothing_can_be_changed_or_deleted(self):
        item = self.ask("Hiermit kündige ich.")
        store.review_message(item["id"], ["termination"], "Klar", "bea")
        for table in ("message_marks", "message_reviews"):
            for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET recorded_by = 'x'"):
                with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                    self.execute(sql)


class TriageCase(ReadingModel, MailboxCase):
    def setUp(self):
        super().setUp()
        self.start_model()

    def run_on(self, item, reply, invented=True):
        self.model.reply = reply
        answer = self.post(f"conversations/{item['id']}/triage", {"invented": invented})
        self.assertEqual(answer.status, 200, answer.json())
        return readings.run_pending()


class ReadingTests(TriageCase):
    def test_the_model_only_adds_marks(self):
        item = self.ask("Hiermit kündige ich.")
        self.assertEqual(self.run_on(item, found("death")), ["completed"])
        view = self.staff(item)
        self.assertEqual([(mark["matter"], mark["origin"]) for mark in view["triage"]["marks"]], [("termination", "rule"), ("death", "model")])
        self.assertTrue(view["unclassified"])
        self.assertEqual(view["triage"]["run"]["model"], LABEL)

    def test_an_urgent_mark_of_the_model_counts(self):
        item = self.ask("Mir reicht es mit Ihnen.")
        self.run_on(item, found("termination", confidence="low"))
        self.assertEqual((self.staff(item)["unclassified"], self.staff(item)["due_on"]), (True, DUE(True)))

    def test_names_and_numbers_do_not_leave(self):
        with closing(store.open_store()) as db:
            person = identity.version_at(db, self.ada)
        item = self.ask(f"Hier schreibt {person['last_name']}, {person['street']}, Konto DE89370400440532013000. {CONTRACT}")
        self.run_on(item, found("question", questions=["other"]))
        sent = json.dumps(self.model.requests, ensure_ascii=False)
        for secret in (person["last_name"], person["street"], "DE89370400440532013000"):
            self.assertNotIn(secret, sent)
        self.assertIn("Beitrag", sent)

    def test_only_invented_messages_without_health_are_read(self):
        path = lambda item: f"conversations/{item['id']}/triage"
        item = self.ask()
        for value in (False, None, 1, "true"):
            self.refused(self.post(path(item), {"invented": value}), "erfunden")
        self.assertEqual(self.post(path(item), {}).status, 400)
        self.refused(self.post(path(self.ask("Meine Nachbarin wurde verletzt.", subject="B")), {"invented": True}), "Gesundheit")
        reviewed = self.ask("Hiermit kündige ich.", subject="C")
        store.review_message(reviewed["id"], ["termination"], None, "bea")
        self.refused(self.post(path(reviewed), {"invented": True}), "schon bearbeitet")
        self.assertEqual((readings.run_pending(), self.model.requests), ([], []))

    def test_without_assignment_or_release_nothing_starts(self):
        item = self.ask()
        with patch.object(readings.oversight_store, "may_run", return_value=False):
            self.assertIn("angehalten", readings.status()[triage.APPLICATION]["hint"])
        ai_store.assign(triage.APPLICATION, "", "", "Test", "test", "2027-01-01T10:00:00+00:00")
        self.assertFalse(readings.status()[triage.APPLICATION]["ready"])
        self.assertEqual(self.post(f"conversations/{item['id']}/triage", {"invented": True}).status, 400)
        status = request("/api/internal/readings", user=ANNA).json()["readings"]
        self.assertEqual(set(status), set(readings.TASKS))
        self.assertTrue(status[triage.APPLICATION]["hint"])

    def test_faults_change_nothing_and_are_limited(self):
        item = self.ask()
        self.model.status = 503
        self.assertEqual(self.run_on(item, found("other")), ["failed"])
        self.model.status = 200
        for _ in range(2):
            self.assertEqual(self.run_on(item, lambda body: {"matters": []}), ["rejected_output"])
        self.refused(self.post(f"conversations/{item['id']}/triage", {"invented": True}), "selbst prüfen")
        self.assertEqual((self.staff(item)["triage"]["marks"], self.staff(item)["state"]), ([], "waiting"))

    def test_the_same_text_is_read_once(self):
        item = self.ask()
        self.run_on(item, found("question", questions=["other"]))
        self.refused(self.post(f"conversations/{item['id']}/triage", {"invented": True}), "schon gelesen")

    def test_a_result_after_a_new_message_or_review_is_void(self):
        for late in (lambda item: self.write(item, "Hiermit kündige ich."), lambda item: store.review_message(item["id"], ["question"], None, "bea")):
            item = self.ask(CONTRACT, subject=f"Frage {len(self.rows('SELECT id FROM conversations'))}")
            self.post(f"conversations/{item['id']}/triage", {"invented": True})
            run = triage_store.next_run()
            late(item)
            answer = triage.request(run["input"]).read(found("question", questions=["premium"])({"messages": [None, {"content": triage.request(run["input"]).messages[1]["content"]}]}))
            triage_store.finish(run["id"], "completed", LABEL, 1, "", answer)
            with self.subTest(item["subject"]):
                self.assertEqual((self.staff(item)["triage"]["run"]["outcome"], self.staff(item)["state"]), ("failed", "waiting"))

    def test_erasure_removes_texts(self):
        secret = "Geheimwort Zitronenfalter"
        item = self.ask(f"{secret}. {CONTRACT}")
        self.run_on(item, found("question", questions=["premium", "other"]))
        store.review_message(item["id"], ["question"], secret, "bea")
        tables = ("message_reviews", "reading_runs", "message_answers")
        texts = lambda: json.dumps([self.rows(f"SELECT * FROM {name}") for name in tables], ensure_ascii=False)
        self.assertIn(secret, texts())
        store.close_conversation(item["id"], "Beantwortet", "bea")
        store.cancel(self.pid, self.day(365), reason="customer_request")
        with patch.object(retention, "_account", lambda *_: (0, 0)), self.at(f"{today().year + 12}-02-01"):
            run = erasure.preview("admin")
            self.assertEqual(erasure.approve(run["run_id"], "admin")["failed"], 0)
        self.assertNotIn(secret, texts())


class AnswerTests(TriageCase):
    def ask_model(self, text=CONTRACT, questions=("premium",), confidence="high", topic="general", **more):
        item = self.ask(text, topic, **more)
        self.run_on(item, found("question", questions=questions, confidence=confidence))
        return self.staff(item)

    def test_a_simple_question_is_answered_and_labelled(self):
        item = self.ask_model()
        own = store.conversation_details(item["id"], customer_id=self.ada)
        last = own["entries"][-1]
        premium = store.list_policies(self.ada)[0]["quote"]["premium"]
        self.assertEqual((item["state"], last["automatic"], last["sender"]), ("replied", True, "insurer"))
        for text in (triage.money(premium), "Diese Antwort ist automatisch entstanden", "Eine Person soll antworten"):
            self.assertIn(text, last["content"])
        self.assertEqual([entry["automatic"] for entry in own["entries"][:-1]], [False])
        decision, = self.rows(f"SELECT * FROM rule_decisions WHERE process = '{MESSAGE_ANSWERS}'")
        self.assertEqual((decision["ruleset"], decision["outcome"]), (triage.ANSWER_RULESET, "answered"))

    def test_every_known_question_has_a_text(self):
        item = self.ask_model("Beitrag, offene Rechnung, Laufzeit und Unterlagen?", ("premium", "open_amount", "term", "documents"))
        text = item["entries"][-1]["content"]
        self.assertEqual(item["state"], "replied", item["triage"]["answer"])
        for part in ("EUR", "hat am", "Kundenportal"):
            self.assertIn(part, text)

    def test_the_customer_reaches_a_person_with_one_click(self):
        item = self.ask_model()
        self.write(item, "Bitte eine Person antworten lassen.")
        view = self.staff(item)
        self.assertEqual((view["state"], [mark["matter"] for mark in view["triage"]["marks"]]), ("waiting", ["person"]))
        self.assertEqual(self.run_on(item, found("question", questions=["premium"])), ["completed"])
        self.assertEqual(self.staff(item)["state"], "waiting")

    def test_a_person_answers_when_anything_is_unclear(self):
        cases = (("Eine andere Frage", dict(questions=("premium", "other")), "bekannten einfachen Fragen"), ("Unsicher", dict(confidence="medium"), "nicht sicher"),
                 ("Mit Rückruf", dict(text=f"{CONTRACT} Bitte um Rückruf."), "Wunsch nach einer Person"), ("Kein Schaden", dict(questions=("claim_status",)), "genau einen Schaden"))
        for subject, more, reason in cases:
            with self.subTest(subject):
                item = self.ask_model(subject=subject, **more)
                self.assertEqual(item["state"], "waiting")
                self.assertIn(reason, item["triage"]["answer"]["refusal"])

    def test_a_refused_answer_stays_as_a_draft(self):
        answer = self.ask_model(confidence="low")["triage"]["answer"]
        self.assertEqual((answer["sent"], answer["current"]), (False, True))
        self.assertIn("EUR", answer["content"])

    def test_the_status_of_the_only_claim(self):
        claim = self.report()
        self.assertIn(claim["number"], self.ask_model("Wie weit ist mein Schaden?", ("claim_status",))["entries"][-1]["content"])

    def test_a_paused_process_answers_nothing(self):
        with patch.object(triage_store.oversight, "may_run", return_value=False):
            item = self.ask_model()
        self.assertEqual(item["state"], "waiting")
        self.assertIn("angehalten", item["triage"]["answer"]["refusal"])

    def test_a_file_waits_for_a_person(self):
        item = self.ask(CONTRACT)
        store.attach_to_conversation(item["id"], "bild.png", png(b"1"), "ada", customer_id=self.ada)
        self.run_on(item, found("question", questions=["premium"]))
        self.assertIn("Datei", self.staff(item)["triage"]["answer"]["refusal"])


if __name__ == "__main__":
    unittest.main()
