"""Postfach: Anliegen, Bezug, Zuständigkeit, Frist, Sichtbarkeit, Überwachung und Datenschutz."""
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, timedelta
from unittest.mock import patch

from api_client import USERS, request
from business_time import today
from holder_case import HolderCase
from test_todesfall import CONTACT
from backend.auth import service as auth
from backend.database import applications as store
from backend.database import conversation_store
from backend.jobs import daily, erasure
from backend.modules.customers import conversations
from backend.modules.customers.privacy import inventory, retention

PASSWORD = "nur-ein-test-kennwort"


class RuleTests(unittest.TestCase):
    def test_three_working_days(self):
        for received, due in (("2026-03-02", "2026-03-05"), ("2026-03-05", "2026-03-10"), ("2026-03-07", "2026-03-11"),
                              ("2026-04-02", "2026-04-09"), ("2026-12-23", "2026-12-29")):
            with self.subTest(received):
                self.assertEqual(conversations.RULES.due_on(received), due)

    def test_rules_need_positive_limits(self):
        for values in (("", 3, 30), ("v", 0, 30), ("v", 3, 0)):
            with self.subTest(values), self.assertRaises(ValueError):
                conversations.MailboxRules(*values)


class MailboxCase(HolderCase):
    begins_in = -200

    def setUp(self):
        super().setUp()
        for name, roles, customer in (("ada", ["customer"], self.ada), ("anton", ["internal"], None), ("bea", ["internal"], None),
                                      ("technik", ["technical"], None)):
            auth.create_user(name, PASSWORD, roles, customer)

    def on(self, days):
        return self.at(today() + timedelta(days=days))

    def ask(self, text="Wann kommt die Rechnung?", topic="general", subject="Frage", customer=None):
        return store.start_conversation(customer or self.ada, topic, subject, text, "ada", by_customer=True)

    def write(self, item, text, actor="ada"):
        return store.send_message(item["id"], text, actor, customer_id=self.ada if actor == "ada" else None)

    def staff(self, item):
        return store.conversation_details(item["id"])

    def report(self):
        return store.report_claim(self.pid, {"occurred_on": self.day(100), "description": "Vase zerbrochen", "location": None, "items": [
            {"damage_kind": "property_damage", "description": "Vase"}]}, "ada", customer_id=self.ada)

    def kinds(self, item):
        return [entry["kind"] for entry in self.staff(item)["entries"]]

    def execute(self, sql, *params):
        with closing(store.open_store()) as db, db:
            db.execute(sql, params)


class ConversationTests(MailboxCase):
    def test_message_is_assigned_and_has_a_deadline(self):
        item = self.ask()
        self.assertEqual((item["state"], item["due_on"], item["topic_label"], item["unread"]),
                         ("waiting", conversations.RULES.due_on(str(today())), "Allgemein", 0))
        self.assertEqual([(entry["kind"], entry["content"]) for entry in item["entries"]], [("message", "Wann kommt die Rechnung?")])
        full = self.staff(item)
        self.assertEqual((full["assignee"], full["customer_name"], full["staff"]), ("anton", "Ada Beispiel", ["anton", "bea"]))
        self.assertEqual(self.staff(self.ask("Zweite Frage"))["assignee"], "bea")

    def test_answer_closing_and_reopening(self):
        item = self.ask()
        self.assertEqual(self.write(item, "Sie kommt morgen.", "bea")["state"], "replied")
        self.assertIsNone(self.staff(item)["due_on"])
        self.assertEqual(self.write(item, "Danke, und die nächste?")["state"], "waiting")
        self.assertEqual(self.staff(item)["assignee"], "anton")
        self.assertEqual(store.close_conversation(item["id"], "Telefonisch geklärt", "bea")["state"], "closed")
        with self.assertRaisesRegex(ValueError, "bereits abgeschlossen"):
            store.close_conversation(item["id"], "Noch einmal", "bea")
        self.assertEqual(self.write(item, "Doch noch etwas")["state"], "waiting")

    def test_deadline_counts_from_the_first_unanswered_message(self):
        item = self.ask()
        with self.on(2):
            self.write(item, "Ich warte noch.")
            self.assertEqual(self.staff(item)["due_on"], conversations.RULES.due_on(str(today())))

    def test_customer_sees_no_internal_entries(self):
        item = self.ask()
        store.note_conversation(item["id"], "Kunde ist verärgert", "bea")
        store.assign_conversation(item["id"], "bea", "bea")
        store.close_conversation(item["id"], "Interner Grund", "bea")
        shown = store.conversation_details(item["id"], customer_id=self.ada)
        self.assertEqual([entry["kind"] for entry in shown["entries"]], ["message"])
        for secret in ("verärgert", "Interner", "bea", "anton"):  # Ganze Wörter, denn eine zufällige Kennung kann „bea“ enthalten.
            self.assertNotRegex(str(shown), rf"\b{secret}\b")
            self.assertNotRegex(str(store.own_conversations(self.ada)), rf"\b{secret}\b")
        self.assertEqual(self.kinds(item), ["message", "assignment", "note", "assignment", "closure"])

    def test_reading_is_recorded_once_per_message(self):
        item = self.ask()
        self.write(item, "Antwort", "bea")
        self.assertEqual(store.own_conversations(self.ada)["unread"], 1)
        for _ in range(2):
            self.assertEqual(store.read_conversation(item["id"], "ada", self.ada)["unread"], 0)
        self.assertEqual(len(self.staff(item)["reads"]), 1)
        self.write(item, "Nachtrag", "bea")
        self.assertEqual(store.own_conversations(self.ada)["unread"], 1)

    def test_topics_are_the_customers_own(self):
        claim = self.report()
        topics = {item["id"]: item["label"] for item in store.own_conversations(self.ada)["topics"]}
        invoice = self.rows("SELECT id, number FROM invoices")[0]
        self.assertEqual(set(topics), {"general", f"contract:{self.pid}", f"claim:{claim['id']}", *(
            f"invoice:{row['id']}" for row in self.rows("SELECT id FROM invoices"))})
        for topic, column, value in ((f"claim:{claim['id']}", "claim_id", claim["id"]), (f"invoice:{invoice['id']}", "invoice_id", invoice["id"]),
                                     (f"contract:{self.pid}", "policy_id", self.pid)):
            with self.subTest(topic):
                item = self.staff(self.ask(topic=topic))
                self.assertEqual((item[column], item["topic_label"]), (value, topics[topic]))
        for wrong in ("contract:fremd", "claim", None, ["general"], ""):
            with self.subTest(wrong), self.assertRaisesRegex(ValueError, "worum es geht"):
                self.ask(topic=wrong)

    def test_claim_reviewer_is_responsible(self):
        claim = self.report()
        store.start_claim_review(claim["id"], "bea")
        self.assertEqual(self.staff(self.ask(topic=f"claim:{claim['id']}"))["assignee"], "bea")

    def test_empty_long_and_repeated_messages(self):
        for text, subject in (("", "a"), (" ", "a"), ("x" * 4001, "a"), (5, "a"), ("a", ""), ("a", "x" * 121)):
            with self.subTest(str(text)[:5]), self.assertRaises(ValueError):
                self.ask(text, subject=subject)
        item = self.ask()
        for again in (self.ask, lambda: self.write(item, "Wann kommt die Rechnung?")):
            with self.assertRaisesRegex(ValueError, "bereits gespeichert"):
                again()
        self.assertEqual(len(self.rows("SELECT id FROM conversations")), 1)

    def test_daily_limit(self):
        item = self.ask()
        for number in range(conversations.RULES.daily_entries - 1):
            self.write(item, f"Nachricht {number}")
        for blocked in (lambda: self.write(item, "Eine zu viel"), lambda: self.ask("Neu", subject="Neu")):
            with self.assertRaisesRegex(ValueError, "Heute sind keine weiteren"):
                blocked()
        self.write(item, "Antwort", "bea")
        with self.on(1):
            self.write(item, "Am nächsten Tag")

    def test_simultaneous_sending_stores_one_message(self):
        def send(_):
            try:
                self.ask()
                return "stored"
            except ValueError:
                return "rejected"
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sorted(pool.map(send, range(4))), ["rejected"] * 3 + ["stored"])

    def test_insurer_writes_only_to_reachable_customers(self):
        item = self.ask()
        started = store.start_conversation(self.ada, f"contract:{self.pid}", "Ihr Vertrag", "Bitte melden", "bea")
        self.assertEqual((started["state"], started["assignee"]), ("replied", None))
        auth.disable_user("ada")
        for write in (lambda: self.write(item, "Antwort", "bea"),
                      lambda: store.start_conversation(self.ada, "general", "Hallo", "Text", "bea")):
            with self.assertRaisesRegex(ValueError, "keinen nutzbaren Zugang"):
                write()
        self.assertEqual(store.close_conversation(item["id"], "Brief versendet", "bea")["state"], "closed")

    def test_death_report_and_restriction(self):
        item = self.ask()
        store.report_death(self.ada, str(today()), "Sterbeurkunde", CONTACT, "tester")
        with self.assertRaisesRegex(ValueError, "keinen nutzbaren Zugang"):
            self.write(item, "Antwort", "bea")
        store.note_conversation(item["id"], "Kontaktperson anschreiben", "bea")

    def test_restricted_customer_gets_no_new_entries(self):
        item = self.ask()
        store.cancel(self.pid, self.day(365), reason="customer_request")
        with self.at(self.day(366)):
            store.place_measure(self.ada, "restriction", "Strittig", "tester")
            with self.assertRaisesRegex(ValueError, "eingeschränkt"):
                store.note_conversation(item["id"], "Weitere Notiz", "bea")
            self.assertEqual(daily.run_mailbox(self.day(366))["created"], 0)
        self.assertEqual(self.kinds(item), ["message", "assignment"])

    def test_new_holder_does_not_see_the_previous_conversation(self):
        item = self.ask(topic=f"contract:{self.pid}")
        berta = self.change(str(today() + timedelta(days=1)))
        with self.on(2):
            self.assertEqual(store.own_conversations(berta)["conversations"], [])
            with self.assertRaises(conversations.UnknownConversation):
                store.conversation_details(item["id"], customer_id=berta)
            self.assertIn(f"contract:{self.pid}", [topic["id"] for topic in store.own_conversations(berta)["topics"]])
            self.assertFalse([topic for topic in store.own_conversations(berta)["topics"] if topic["id"].startswith("invoice:")
                              and topic["id"][8:] in {row["id"] for row in self.rows("SELECT id FROM invoices WHERE customer_id = ?", self.ada)}])

    def test_records_are_final(self):
        item = self.ask()
        self.write(item, "Antwort", "bea")
        store.read_conversation(item["id"], "ada", self.ada)
        for sql in ("UPDATE conversations SET topic = 'contract'", "UPDATE conversation_entries SET kind = 'note'",
                    "UPDATE conversation_reads SET entry_id = 1", "INSERT INTO conversation_entries (conversation_id, kind, sender, ruleset, "
                    "recorded_by, recorded_at, effective_at) SELECT id, 'message', 'customer', ruleset, recorded_by, recorded_at, effective_at FROM conversations"):
            with self.subTest(sql[:40]), self.assertRaises(sqlite3.IntegrityError):
                self.execute(sql)


class SupervisionTests(MailboxCase):
    def test_overdue_message_is_reported_once_and_passed_on(self):
        item = self.ask()
        due = date.fromisoformat(item["due_on"])
        with self.at(due):
            self.assertEqual(daily.run_mailbox(str(due))["created"], 0)
            self.assertFalse(self.staff(item)["overdue"])
        late = due + timedelta(days=1)
        with self.at(late):
            self.assertTrue(self.staff(item)["overdue"])
            self.assertEqual([daily.run_mailbox(str(late))["created"] for _ in range(2)], [1, 0])
        self.assertEqual((self.kinds(item), self.staff(item)["assignee"]), (["message", "assignment", "escalation", "assignment"], "bea"))
        self.write(item, "Antwort", "bea")
        with self.at(late):
            self.write(item, "Neue Frage")
        with self.at(late + timedelta(days=9)):
            self.assertEqual(daily.run_mailbox(str(late + timedelta(days=9)))["created"], 1)

    def test_locked_account_and_missing_staff(self):
        item = self.ask()
        auth.disable_user("anton")
        self.assertEqual(daily.run_mailbox()["created"], 1)
        self.assertEqual(self.staff(item)["assignee"], "bea")
        auth.disable_user("bea")
        other = self.ask("Niemand da?", subject="Neu")
        self.assertIsNone(self.staff(other)["assignee"])
        self.assertEqual(daily.run_mailbox()["created"], 0)
        auth.enable_user("anton")
        self.assertEqual(daily.run_mailbox()["created"], 2)

    def test_single_employee_keeps_an_overdue_conversation(self):
        auth.disable_user("bea")
        item = self.ask()
        with self.on(9):
            daily.run_mailbox(str(today() + timedelta(days=9)))
        self.assertEqual((self.kinds(item), self.staff(item)["assignee"]), (["message", "assignment", "escalation"], "anton"))

    def test_one_failure_does_not_stop_the_others(self):
        first, second = self.ask(), self.ask("Zweite", subject="Zweite")
        original = conversation_store._supervise_one
        with patch.object(conversation_store, "_supervise_one", lambda db, key, day: 1 / 0 if key == first["id"] else original(db, key, day)), \
                patch("builtins.print") as shown, self.on(9):
            result = daily.run_mailbox(str(today() + timedelta(days=9)))
        self.assertEqual((result["checked"], result["created"], result["failed"]), (2, 1, 1))
        self.assertNotIn("Rechnung", str(shown.call_args_list))
        self.assertIn("escalation", self.kinds(second))

    def test_work_list_starts_with_the_oldest(self):
        with self.on(-3):
            old = self.ask("Alt", subject="Alt")
        new, done = self.ask("Neu", subject="Neu"), self.ask("Erledigt", subject="Erledigt")
        store.close_conversation(done["id"], "Erledigt", "bea")
        found = store.list_conversations()
        self.assertEqual(([item["id"] for item in found["waiting"]], [item["id"] for item in found["others"]], found["total"]),
                         ([old["id"], new["id"]], [done["id"]], 3))


class PrivacyTests(MailboxCase):
    def disclosed(self):
        result = store.disclose(self.ada, "Ersuchen", "tester")
        return {item["name"]: item["records"] for item in result["tables"]}

    def test_disclosure_holds_messages_but_no_internal_text(self):
        general, contract = self.ask(), self.ask("Zum Vertrag", topic=f"contract:{self.pid}")
        store.note_conversation(general["id"], "Interne Einschätzung", "bea")
        store.close_conversation(contract["id"], "Interner Grund", "bea")
        found = self.disclosed()
        self.assertEqual([row["subject"] for row in found["conversations_general"] + found["conversations"]], ["Frage", "Frage"])
        text = str(found)
        self.assertIn("Zum Vertrag", text)
        for secret in ("Einschätzung", "Interner Grund", "anton", "'bea'"):
            self.assertNotIn(secret, text)

    def erase(self, day):
        with self.at(day):
            run = erasure.preview("admin")
            return erasure.approve(run["run_id"], "admin")

    def test_open_conversation_blocks_and_later_everything_is_erased(self):
        general, contract = self.ask("Privates Anliegen"), self.ask("Vertragliches Anliegen", topic=f"contract:{self.pid}")
        store.cancel(self.pid, self.day(365), reason="customer_request")
        with patch.object(retention, "_account", lambda *_: (0, 0)):
            far = f"{today().year + 12}-02-01"
            self.erase(far)
            self.assertIn("Vertragliches", str(self.rows("SELECT content FROM conversation_entries")))
            for item in (general, contract):
                store.close_conversation(item["id"], "Beantwortet per Post", "bea")
            self.assertEqual(self.erase(far)["failed"], 0)
        self.assertEqual({row["content"] for row in self.rows("SELECT content FROM conversation_entries WHERE content IS NOT NULL")}, {inventory.ERASED})
        self.assertEqual({row["subject"] for row in self.rows("SELECT subject FROM conversations")}, {inventory.ERASED})
        with self.assertRaisesRegex(ValueError, "gelöscht"):
            store.note_conversation(general["id"], "Nachtrag", "bea")


class RouteTests(MailboxCase):
    def test_portal_and_staff_routes(self):
        user = dict(USERS["customer"], customer_id=self.ada)
        body = {"topic": "general", "subject": "Frage", "content": "Text"}
        made = request("/api/customer/conversations", body, user)
        self.assertEqual(made.status, 200)
        base = "/conversations/" + made.json()["conversation"]["id"]
        self.assertEqual(request("/api/customer/conversations", {**body, "customer_id": "fremd"}, user).status, 400)
        self.assertEqual(request("/api/internal" + base + "/messages", {"content": "Antwort"}, USERS["internal"]).json()["conversation"]["state"], "replied")
        self.assertEqual(request("/api/customer" + base + "/read", {}, user).json()["conversation"]["unread"], 0)
        self.assertEqual(request("/api/internal" + base + "/assignment", {"assignee": "technik"}, USERS["internal"]).status, 400)
        self.assertEqual(request("/api/internal" + base + "/assignment", {"assignee": "bea"}, USERS["internal"]).status, 200)
        self.assertEqual(request("/api/internal" + base + "/notes", {"content": "Notiz"}, USERS["internal"]).status, 200)
        self.assertEqual(request("/api/internal" + base + "/close", {"reason": "Fertig"}, USERS["internal"]).status, 200)
        self.assertEqual(request(f"/api/internal/customers/{self.ada}/conversation-topics", user=USERS["internal"]).json()["topics"][0]["id"], "general")
        self.assertEqual(request("/api/internal/conversations", {"customer_id": self.ada, **body, "subject": "Neu"}, USERS["internal"]).status, 200)
        self.assertEqual(len(request("/api/internal/conversations", user=USERS["internal"]).json()["others"]), 2)
        for path in ("/notes", "/assignment", "/close"):
            self.assertEqual(request("/api/customer" + base + path, {}, user).status, 404)

    def test_foreign_and_unknown_conversations_look_the_same(self):
        item, berta = self.ask(), self.change(str(today() + timedelta(days=1)))
        user = dict(USERS["customer"], customer_id=berta)
        answers = [(answer.status, answer.json()) for key in (item["id"], "unbekannt") for answer in (
            request(f"/api/customer/conversations/{key}", user=user), request(f"/api/customer/conversations/{key}/messages", {"content": "x"}, user),
            request(f"/api/customer/conversations/{key}/read", {}, user))]
        self.assertEqual({str(answer) for answer in answers}, {str((404, {"error": "Anliegen nicht gefunden."}))})


if __name__ == "__main__":
    unittest.main()
