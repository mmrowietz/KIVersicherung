"""Hinweise per E-Mail: Inhalt, Einstellung, Versandweg ohne Hinweis, Fehlversuche, Nachrichten und Löschung."""
import sqlite3
import threading
import unittest
from contextlib import closing
from datetime import timedelta
from email import message_from_bytes, policy
from unittest.mock import patch

from api_client import USERS, request
from business_time import today
from demo_customers import DEMO_CUSTOMER
from holder_case import BERTA, RISK, HolderCase
from test_todesfall import CONTACT
from backend.auth import service as auth
from backend.database import applications as store
from backend.database import mail_store
from backend.database.paths import data_dir
from backend.jobs import daily, erasure
from backend.modules.customers import mail_hints
from backend.modules.customers.privacy import measures, retention
from backend.modules.documents import mail
from backend.modules.documents import service as documents
from backend.modules.products.demo_tariff import calculate_demo

OTHER = dict(BERTA, postal_code=RISK["postal_code"], birth_date=None)
PASSWORD = "nur-ein-test-kennwort"


def broken(notice_id, message):
    raise OSError("Verbindung getrennt")


class RuleTests(unittest.TestCase):
    def test_rules_need_positive_limits(self):
        for values in (("", True, 3, 30, 30), ("v", True, 0, 30, 30), ("v", True, 3, 0, 30), ("v", True, 3, 30, 0)):
            with self.subTest(values), self.assertRaises(ValueError):
                mail_hints.HintRules(*values)

    def test_text_reveals_nothing_and_has_no_link(self):
        message = mail.compose("kennung", "jörg@example.invalid")
        self.assertEqual((message["To"], message["Subject"]), ("jörg@example.invalid", mail.SUBJECT))
        text = (message.get_content() + message["Subject"]).casefold()
        for word in ("http", "www", "rechnung", "mahnung", "kündigung", "schaden", "versicherungsnummer", "police", "angebot"):
            self.assertNotIn(word, text)
        self.assertIn("schalten sie sie unter „meine daten“ ab", text)

    def test_only_harmless_kinds_do_without_a_hint(self):
        self.assertEqual(documents.INFORMATIVE_KINDS, ("refund", "payment_terms", "mandate"))


class MailCase(HolderCase):
    begins_in = -200

    def setUp(self):
        super().setUp()
        auth.create_user("ada", PASSWORD, ["customer"], self.ada)
        auth.create_user("bea", PASSWORD, ["internal"])

    def on(self, days):
        return self.at(today() + timedelta(days=days))

    def deliver(self, days=0, before=lambda: None):
        """``before`` läuft vorher unter derselben Uhr, denn jede neue Uhr beginnt am Tagesanfang."""
        with self.on(days):
            before()
            result = daily.run_deliveries(self.day_from_today(days))
        self.assertEqual(result["failed"], 0)

    def remind(self, days=0):
        with self.on(days):
            return daily.run_mail_hints(self.day_from_today(days))

    def day_from_today(self, days):
        return str(today() + timedelta(days=days))

    def files(self):
        return [message_from_bytes(path.read_bytes(), policy=policy.default) for path in sorted((data_dir() / "mailausgang").glob("*.eml"))]

    def notices(self):
        return self.rows("SELECT * FROM mail_notices ORDER BY recorded_at")

    def attempts(self):
        return self.rows("""SELECT d.kind, a.channel, a.outcome, a.notice_id FROM document_delivery_attempts a
            JOIN document_deliveries v ON v.id = a.delivery_id JOIN documents d ON d.id = v.document_id ORDER BY a.id""")

    def switch_mail(self, value, days=0):
        with self.on(days):
            return store.change_mail_settings(self.ada, value, "ada")

    def write(self, text="Bitte melden Sie sich.", days=0):
        with self.on(days):
            return store.start_conversation(self.ada, "general", "Rückfrage", text, "bea")

    def failing(self):
        return patch.dict(mail.SENDERS, {"mail": broken})


class DeliveryTests(MailCase):
    def test_one_mail_covers_all_letters_of_a_run(self):
        self.deliver()
        attempts, (notice,) = self.attempts(), self.notices()
        self.assertGreater(len(attempts), 1)
        self.assertEqual({(item["channel"], item["outcome"], item["notice_id"]) for item in attempts}, {("portal", "delivered", notice["id"])})
        found, = self.files()
        self.assertEqual((found["To"], notice["occasion"], notice["outcome"], notice["template"]), (DEMO_CUSTOMER["email"], "document", "sent", mail.TEMPLATE))
        text = found.as_string()
        for secret in (self.pid, DEMO_CUSTOMER["last_name"], DEMO_CUSTOMER["street"]):
            self.assertNotIn(secret, text.replace(DEMO_CUSTOMER["email"], ""))
        self.assertNotIn(DEMO_CUSTOMER["email"], str(notice))
        self.assertEqual(self.remind()["created"], 0)

    def test_second_contract_of_the_same_customer_shares_the_mail(self):
        with self.on(0):
            app = store.submit(self.risk, calculate_demo(self.risk), self.day_from_today(200), customer=DEMO_CUSTOMER)
            self.assertEqual(app["customer_id"], self.ada)
        self.deliver(1, lambda: store.change_policy(self.pid, {"family": "Couple"}, self.day_from_today(1), "Heirat"))
        self.assertEqual(len(self.notices()), 1)

    def test_later_letter_gets_its_own_mail(self):
        self.deliver()
        self.deliver(3, lambda: store.change_policy(self.pid, {"family": "Couple"}, self.day_from_today(3), "Heirat"))
        self.assertEqual(len(self.notices()), 2)

    def test_without_portal_there_is_no_mail(self):
        auth.disable_user("ada")
        self.deliver()
        self.assertEqual(({item["channel"] for item in self.attempts()}, self.notices(), self.files()), ({"post"}, [], []))

    def test_switched_off_important_letters_go_by_post(self):
        self.switch_mail(False)
        with self.on(0):
            store.change_payment_frequency(self.pid, "monthly", "ada")
        self.deliver()
        channels = {item["kind"]: item["channel"] for item in self.attempts()}
        self.assertEqual(channels.pop("payment_terms"), "portal")
        self.assertEqual(set(channels.values()), {"post"})
        self.assertEqual((self.notices(), self.files()), ([], []))
        detail = self.rows("SELECT detail FROM job_run_items ORDER BY id")[0]["detail"]
        self.assertIn("Post, weil kein Hinweis per E-Mail möglich ist: zugestellt", detail)

    def test_failed_mail_sends_important_letters_by_post_at_once(self):
        with self.on(0):
            store.change_payment_frequency(self.pid, "monthly", "ada")
        with self.failing():
            self.deliver()
        self.assertEqual({item["channel"] for item in self.attempts() if item["kind"] != "payment_terms"}, {"post"})
        self.assertEqual([item["outcome"] for item in self.notices()], ["failed"])  # ein Versuch am Tag, nicht je Schreiben
        # Das übrige Schreiben steht im Portal. Den Hinweis holt der nächste Tag nach.
        self.assertEqual([self.remind()["created"], self.remind(1)["created"], self.remind(2)["created"]], [0, 1, 0])
        self.assertEqual([item["outcome"] for item in self.notices()], ["failed", "sent"])

    def test_locked_customer_gets_nothing(self):
        self.write()
        with patch.object(measures, "portal_locked", lambda *_: True):
            self.deliver()
            self.remind()
        self.assertEqual((self.attempts(), self.notices()), ([], []))

    def test_death_stops_hints(self):
        self.write()
        store.report_death(self.ada, self.day_from_today(0), "Sterbeurkunde", CONTACT, "tester")
        self.deliver()
        self.assertEqual((self.remind()["created"], self.notices()), (0, []))
        with self.assertRaises(ValueError):
            self.switch_mail(False)

    def test_parallel_runs_send_one_mail(self):
        start = threading.Barrier(3)

        def run():
            start.wait()
            daily.run_deliveries()
        threads = [threading.Thread(target=run) for _ in range(3)]
        [thread.start() for thread in threads]
        [thread.join() for thread in threads]
        self.assertEqual((len(self.notices()), len(self.files())), (1, 1))


class MessageTests(MailCase):
    def setUp(self):
        super().setUp()
        self.deliver()
        self.before = len(self.notices())

    def sent(self):
        return len(self.notices()) - self.before

    def test_unread_messages_lead_to_one_mail(self):
        self.write(days=1)
        self.write("Noch etwas.", days=1)
        self.assertEqual([self.remind(1)["created"], self.remind(1)["created"], self.remind(2)["created"]], [1, 0, 0])
        self.assertEqual(self.notices()[-1]["occasion"], "message")
        self.write("Neu.", days=3)
        self.assertEqual(self.remind(3)["created"], 1)

    def test_read_message_needs_no_mail(self):
        item = self.write(days=1)
        with self.on(1):
            store.read_conversation(item["id"], "ada", self.ada)
        self.remind(1)
        self.assertEqual(self.sent(), 0)

    def test_own_message_and_notes_are_no_news(self):
        with self.on(1):
            item = store.start_conversation(self.ada, "general", "Frage", "Text", "ada", by_customer=True)
            store.note_conversation(item["id"], "Intern", "bea")
        self.remind(1)
        self.assertEqual(self.sent(), 0)

    def test_at_most_three_days_of_attempts(self):
        self.write(days=1)
        with self.failing():
            for day in (1, 1, 2, 3, 4, 5):
                self.assertEqual((self.remind(day)["created"], self.remind(day)["failed"]), (0, 0))
        self.assertEqual(self.sent(), 3)
        self.remind(6)
        self.assertEqual(self.sent(), 3)
        self.write("Neue Nachricht", days=7)
        self.assertEqual(self.remind(7)["created"], 1)

    def test_old_unread_message_is_no_news(self):
        self.switch_mail(False, 1)
        self.write(days=1)
        self.remind(1)
        self.switch_mail(True, 40)
        self.remind(40)
        self.assertEqual(self.sent(), 0)

    def test_one_broken_customer_does_not_stop_the_others(self):
        self.write(days=1)
        real = mail_store._reachable
        with self.on(1):
            app = store.submit(self.risk, calculate_demo(self.risk), self.day_from_today(1), customer=OTHER)
            auth.create_user("berta", PASSWORD, ["customer"], app["customer_id"])
            store.start_conversation(app["customer_id"], "general", "Hinweis", "Text", "bea")

        def reachable(db, customer_id):
            if customer_id == app["customer_id"]:
                raise KeyError(customer_id)
            return real(db, customer_id)
        with patch.object(mail_store, "_reachable", reachable), patch("builtins.print"):
            result = self.remind(1)
        self.assertEqual((result["checked"], result["created"], result["failed"]), (2, 1, 1))
        self.assertEqual(self.remind(2)["created"], 1)

    def test_local_files_vanish_after_thirty_days(self):
        self.write(days=1)
        self.remind(1)
        (data_dir() / "mailausgang" / "verwaist.eml").write_text("Rest eines Abbruchs", encoding="utf-8")
        self.remind(2)
        self.assertEqual(len(self.files()), 2)
        self.remind(31)
        self.assertEqual(len(self.files()), 1)
        self.remind(32)
        self.assertEqual((len(self.files()), len(self.notices())), (0, 2))


class PreferenceTests(MailCase):
    def test_history_and_repeated_choice(self):
        self.assertTrue(store.mail_settings(self.ada)["enabled"])
        self.assertEqual([self.switch_mail(value)["enabled"] for value in (False, False, True)], [False, False, True])
        store.change_mail_settings(self.ada, False, "bea", reason="Wunsch am Telefon", internal=True)
        view = store.mail_settings(self.ada, internal=True)
        self.assertEqual([(item["enabled"], item["channel"], item["reason"], item["recorded_by"]) for item in view["changes"]],
                         [(False, "internal", "Wunsch am Telefon", "bea"), (True, "portal", None, "ada"), (False, "portal", None, "ada")])

    def test_change_acts_on_the_next_attempt(self):
        self.write()
        self.switch_mail(False)
        self.assertEqual(self.remind()["created"], 0)
        self.switch_mail(True)
        self.assertEqual(self.remind()["created"], 1)

    def test_last_choice_counts_after_a_merge(self):
        with self.on(0):
            app = store.submit(self.risk, calculate_demo(self.risk), self.day_from_today(1), customer=OTHER)
        other = app["customer_id"]
        store.change_mail_settings(other, False, "bea", reason="Wunsch", internal=True)
        store.merge_customers(other, self.ada, "Dublette")
        self.assertFalse(store.mail_settings(self.ada)["enabled"])
        self.assertFalse(store.mail_settings(other)["enabled"])
        self.assertTrue(self.switch_mail(True)["enabled"])

    def test_new_address_is_used(self):
        self.deliver(0, lambda: store.change_customer(self.ada, {"email": "neu@example.invalid"}, self.day_from_today(0), "Neue Adresse"))
        self.assertEqual([item["To"] for item in self.files()], ["neu@example.invalid"])

    def test_database_keeps_choices_and_notices(self):
        self.switch_mail(False)
        self.switch_mail(True)
        self.deliver()
        with self.failing():
            self.write(days=1)
            self.remind(1)
        failed = next(item["id"] for item in self.notices() if item["outcome"] == "failed")
        with self.on(2):
            store.change_policy(self.pid, {"family": "Couple"}, self.day_from_today(2), "Heirat")
        insert = """INSERT INTO document_delivery_attempts (delivery_id, number, channel, outcome, ruleset, recorded_at, effective_at, notice_id)
                    SELECT id, 1, ?, 'delivered', 'x', 'x', 'x', ? FROM document_deliveries WHERE finished_at IS NULL LIMIT 1"""
        sent = next(item["id"] for item in self.notices() if item["outcome"] == "sent")
        for sql, params in (("UPDATE mail_preferences SET enabled = 0", ()), ("UPDATE mail_notices SET outcome = 'sent'", ()),
                            ("UPDATE document_delivery_attempts SET notice_id = NULL", ()), (insert, ("portal", failed)), (insert, ("post", sent)),
                            ("INSERT INTO mail_preferences (customer_id, enabled, channel, ruleset, recorded_by, recorded_at, effective_at) "
                             "SELECT id, 1, 'internal', 'x', 'x', 'x', 'x' FROM customers", ())):
            with self.subTest(sql=sql[:60], params=params), self.assertRaises(sqlite3.IntegrityError), closing(store.open_store()) as db, db:
                db.execute(sql, params)


class PrivacyTests(MailCase):
    def test_disclosure_names_choice_and_hints(self):
        self.switch_mail(False)
        self.switch_mail(True)
        self.deliver()
        data = store.disclose(self.ada, "Auskunft", "tester", ["ada"])
        found = {table["name"]: len(table["records"]) for table in data["tables"]}
        self.assertEqual((found["mail_preferences"], found["mail_notices"]), (2, 1))

    def test_erasure_removes_files_and_reasons(self):
        self.deliver()
        store.change_mail_settings(self.ada, False, "bea", reason="Privater Grund", internal=True)
        store.cancel(self.pid, self.day_from_today(100), reason="customer_request")
        self.assertEqual(len(self.files()), 1)
        with patch.object(retention, "_account", lambda *_: (0, 0)), self.at(f"{today().year + 12}-02-01"):
            run = erasure.preview("admin")
            self.assertEqual(erasure.approve(run["run_id"], "admin")["failed"], 0)
        self.assertEqual(self.files(), [])
        self.assertNotIn("Privater Grund", str(self.rows("SELECT * FROM mail_preferences")))


class RouteTests(MailCase):
    def user(self, name, role, customer=None):
        return {"username": name, "roles": [role], "customer_id": customer}

    def test_customer_switches_and_sees_only_the_own_setting(self):
        ada = self.user("ada", "customer", self.ada)
        shown = request("/api/customer/mail-hints", user=ada).json()["mail"]
        self.assertEqual((shown["enabled"], shown["email"], set(shown)), (True, DEMO_CUSTOMER["email"], {"enabled", "email", "note"}))
        self.assertFalse(request("/api/customer/mail-hints", {"enabled": False}, ada).json()["mail"]["enabled"])
        for body in ({}, {"enabled": "nein"}, {"enabled": 0}, {"enabled": True, "customer_id": "x"}):
            with self.subTest(body):
                self.assertEqual(request("/api/customer/mail-hints", body, ada).status, 400)
        self.assertFalse(store.mail_settings(self.ada)["enabled"])

    def test_staff_needs_a_reason(self):
        url, bea = f"/api/internal/customers/{self.ada}/mail-hints", self.user("bea", "internal")
        self.assertEqual([request(url, body, bea).status for body in ({"enabled": False}, {"enabled": False, "reason": " "})], [400, 400])
        answer = request(url, {"enabled": False, "reason": "Brief vom Kunden"}, bea).json()["mail"]
        self.assertEqual((answer["enabled"], answer["changes"][0]["recorded_by"]), (False, "bea"))
        self.assertEqual(request(url, user=bea).json()["mail"], answer)
        self.assertEqual(request(url.replace(self.ada, "fehlt"), user=bea).status, 400)
        self.assertEqual(request(url, user=USERS["technical"]).status, 403)


if __name__ == "__main__":
    unittest.main()
