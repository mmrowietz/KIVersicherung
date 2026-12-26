"""Versandaufträge, Zustellung im Tageslauf und Klärung."""
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from mail_code import confirm
from backend.auth import service as auth
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.customers.privacy import inventory
from backend.modules.documents import channels, deliveries
from backend.modules.products.demo_tariff import calculate_demo

SINGLE = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
CONTACT = {"first_name": "Karla", "last_name": "Kontakt", "street": "Briefweg", "house_number": "9", "postal_code": "20095", "city": "Teststadt"}


def broken(key, document):
    raise OSError("Verbindung getrennt")


class DeliveryCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()
        self.pid, self.ada = self.policy("Ada")

    def policy(self, name):
        app = store.submit(SINGLE, calculate_demo(SINGLE), str(today()), customer=dict(
            DEMO_CUSTOMER, first_name=name, last_name=name, street=name, email=name.lower() + "@example.test"))
        self.application = app["id"]
        return store.issue(app["id"])["policy_id"], app["customer_id"]

    def rows(self, sql, *params):
        with closing(store.open_store()) as db:
            return [dict(row) for row in db.execute(sql, params)]

    def execute(self, sql, *params):
        with closing(store.open_store()) as db, db:
            db.execute(sql, params)

    def deliver(self, offset=0):
        result = daily.run_deliveries(str(today() + timedelta(days=offset)))
        self.assertEqual(result["failed"], 0)
        return result["created"]

    def attempts(self):
        return self.rows("SELECT * FROM document_delivery_attempts ORDER BY id")

    def failing(self, channel="post"):
        return patch.dict(channels.SENDERS, {channel: broken})

    def failed(self):
        """Drei Fehlversuche an drei Tagen."""
        with self.failing():
            for offset in range(3):
                self.deliver(offset)
        return store.list_deliveries()["deliveries"]


class DeliveryTests(DeliveryCase):
    def test_every_document_is_delivered_once(self):
        self.assertEqual(store.list_deliveries()["counts"]["pending"], 2)
        self.assertEqual([self.deliver(), self.deliver(), self.deliver(1)], [2, 0, 0])
        self.assertEqual({(a["channel"], a["outcome"], a["number"]) for a in self.attempts()}, {("post", "delivered", 1)})
        result = store.list_deliveries()
        self.assertEqual((result["counts"], result["deliveries"]), ({"pending": 0, "held": 0, "failed": 0, "delivered": {"portal": 0, "post": 2},
                                                                    "closed": 0}, []))

    def test_daily_run_delivers_its_own_documents(self):
        day = str(today() + timedelta(days=340))
        self.assertEqual([r["failed"] for r in daily.run_all(day)], [0] * len(daily.JOBS))
        self.assertGreater(len(self.rows("SELECT 1 FROM documents")), 2)
        self.assertEqual(self.rows("SELECT 1 FROM document_deliveries WHERE finished_at IS NULL"), [])
        self.assertIn("Zustellversuche", daily.summary({"job": daily.DELIVERY_JOB, "checked": 1, "created": 1, "failed": 0}))

    def test_portal_needs_an_active_account_of_this_customer(self):
        berta, other = self.policy("Berta")
        auth.create_user("ada-konto", "nur-ein-test-kennwort", ["customer"], self.ada)
        auth.create_user("berta-konto", "nur-ein-test-kennwort", ["customer"], other)
        auth.disable_user("berta-konto")
        confirm(self.ada), confirm(other)
        self.deliver()
        found = {row["policy_id"]: row["channel"] for row in self.rows("""
            SELECT d.policy_id, a.channel FROM document_delivery_attempts a JOIN document_deliveries v ON v.id = a.delivery_id
            JOIN documents d ON d.id = v.document_id""")}
        self.assertEqual(found, {self.pid: "portal", berta: "post"})

    def test_order_is_created_with_the_document_or_not_at_all(self):
        with patch.object(deliveries, "order", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            store.change_policy(self.pid, {"family": "Couple"}, str(today()), "Heirat")
        self.assertEqual((len(self.rows("SELECT 1 FROM documents")), self.rows("SELECT 1 FROM policy_changes")), (2, []))

    def test_parallel_runs_deliver_once(self):
        start, results = threading.Barrier(3), []

        def run():
            start.wait()
            results.append(daily.run_deliveries())
        threads = [threading.Thread(target=run) for _ in range(3)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual((sum(r["created"] for r in results), sum(r["failed"] for r in results), len(self.attempts())), (2, 0, 2))

    def test_database_prevents_second_delivery_and_changes(self):
        self.deliver()
        delivery = self.attempts()[0]["delivery_id"]
        insert = """INSERT INTO document_delivery_attempts (delivery_id, number, channel, outcome, failure, ruleset, recorded_at, effective_at)
                    VALUES (?, 2, 'post', ?, ?, 'x', 'x', 'x')"""
        for sql, params in ((insert, (delivery, "delivered", None)), (insert, (delivery, "failed", "channel")),
                            ("UPDATE document_delivery_attempts SET channel = 'portal'", ()),
                            ("UPDATE document_deliveries SET finished_at = NULL", ()),
                            ("INSERT INTO document_deliveries (document_id, recorded_at, effective_at) SELECT document_id, 'x', 'x' FROM document_deliveries", ())):
            with self.subTest(sql=sql[:50]), self.assertRaises(sqlite3.IntegrityError):
                self.execute(sql, *params)

    def test_older_documents_have_no_order(self):
        for table in ("decisions", "attempts"):
            self.execute(f"DROP TABLE document_delivery_{table}")
        self.execute("DROP TABLE document_deliveries")
        self.execute("PRAGMA user_version = 22")
        self.assertEqual(self.deliver(), 0)
        documents = request(f"/api/internal/policies/{self.pid}/documents", user=USERS["internal"]).json()["documents"]
        self.assertEqual([d["delivery"] for d in documents], [None, None])
        store.change_policy(self.pid, {"family": "Couple"}, str(today()), "Heirat")
        self.assertEqual(self.deliver(), len(self.rows("SELECT 1 FROM documents")) - 2)


class ClarificationTests(DeliveryCase):
    def test_three_failures_on_different_days_need_clarification(self):
        with self.failing():
            self.assertEqual([self.deliver(), self.deliver()], [2, 0])
            self.assertEqual(store.list_deliveries()["counts"]["pending"], 2)
        self.assertEqual({a["failure"] for a in self.attempts()}, {"channel"})
        found = self.failed()
        self.assertEqual({(i["state"], i["attempts"], i["failure_label"]) for i in found}, {("failed", 3, "Versandweg meldet einen Fehler")})
        self.assertEqual(self.deliver(9), 0)

    def test_one_failure_does_not_stop_the_other_documents(self):
        first = self.rows("SELECT id FROM documents ORDER BY rowid")[0]["id"]
        self.execute("UPDATE documents SET sha256 = 'x' WHERE id = ?", first)
        self.deliver()
        self.assertEqual([(a["outcome"], a["failure"]) for a in self.attempts()], [("failed", "checksum"), ("delivered", None)])

    def test_retry_allows_three_more_attempts(self):
        found = self.failed()
        store.retry_delivery(found[0]["id"], "Dienst läuft wieder", "anna")
        with self.assertRaisesRegex(ValueError, "steht aus"):
            store.retry_delivery(found[0]["id"], "Noch einmal", "anna")
        with self.failing():
            self.assertEqual([self.deliver(n) for n in range(2, 7)], [1, 1, 1, 0, 0])
        self.assertEqual(store.list_deliveries()["counts"]["failed"], 2)
        store.retry_delivery(found[0]["id"], "Jetzt aber", "anna")
        self.assertEqual(self.deliver(7), 1)
        self.assertEqual(store.list_deliveries()["counts"]["delivered"]["post"], 1)

    def test_closing_needs_a_reason_and_is_final(self):
        found = self.failed()
        for reason in (None, " ", 5, "x" * 201):
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                store.close_delivery(found[0]["id"], reason, "anna")
        result = store.close_delivery(found[0]["id"], "Persönlich übergeben", "anna")
        self.assertEqual((result["counts"]["closed"], result["counts"]["failed"], result["total"]), (1, 1, 1))
        self.assertEqual(self.deliver(9), 0)
        with self.assertRaises(store.UnknownDelivery):
            store.close_delivery(found[0]["id"], "Noch einmal", "anna")

    def test_restricted_customer_is_paused_and_continues_afterwards(self):
        store.revoke_application(self.application, "customer_request")  # Nur ohne laufenden Vertrag möglich
        store.place_measure(self.ada, "restriction", "Prüfung", "tester")
        waiting = len(self.rows("SELECT 1 FROM documents"))
        self.assertEqual((self.deliver(), self.attempts()), (0, []))
        result = store.list_deliveries()
        self.assertEqual((result["counts"]["held"], {i["state"] for i in result["deliveries"]}), (waiting, {"held"}))
        with self.assertRaisesRegex(ValueError, "Ruht"):
            store.retry_delivery(result["deliveries"][0]["id"], "Trotzdem", "anna")
        store.close_delivery(result["deliveries"][0]["id"], "Nicht mehr nötig", "anna")
        store.lift_measure(self.ada, "restriction", "Geklärt", "tester")
        self.assertEqual(self.deliver(), waiting - 1)

    def test_death_letter_goes_by_post_while_the_rest_is_paused(self):
        auth.create_user("ada-konto", "nur-ein-test-kennwort", ["customer"], self.ada)
        self.deliver()
        store.report_death(self.ada, str(today()), "Anruf", CONTACT, "tester")
        self.assertEqual(self.deliver(), 1)
        self.assertEqual(self.attempts()[-1]["channel"], "post")
        document = self.rows("SELECT d.kind FROM documents d JOIN document_deliveries v ON v.document_id = d.id WHERE v.id = ?",
                             self.attempts()[-1]["delivery_id"])
        self.assertEqual(document, [{"kind": "death"}])

    def test_erased_documents_are_not_sent_and_reasons_are_protected(self):
        found = self.failed()
        store.close_delivery(found[0]["id"], "Zoe hat ihn abgeholt", "anna")
        disclosed = json.dumps(store.disclose(self.ada, "Anfrage", "tester"), ensure_ascii=False)
        self.assertIn("Zustellversuche", disclosed)
        self.assertNotIn("Zoe", disclosed)
        with closing(store.open_store()) as db, db:
            inventory.erase(db, inventory.subject(db, [self.ada], self.pid), ("contract",))
        self.assertNotIn("Zoe", str(self.rows("SELECT * FROM document_delivery_decisions")))
        self.assertEqual((self.deliver(9), store.list_deliveries()["total"]), (0, 0))


class DeliveryRouteTests(DeliveryCase):
    def test_routes_are_internal_and_customer_sees_only_the_result(self):
        customer, anna = dict(USERS["customer"], customer_id=self.ada), dict(USERS["internal"], username="anna")
        path = f"/api/customer/policies/{self.pid}/documents"
        self.assertEqual([d["delivery"] for d in request(path, user=customer).json()["documents"]], [None, None])
        found = self.failed()
        self.assertEqual([d["delivery"] for d in request(path, user=customer).json()["documents"]], [None, None])
        base = f"/api/internal/deliveries/{found[0]['id']}"
        self.assertEqual(request("/api/internal/deliveries", user=customer).status, 403)
        self.assertEqual(request("/api/customer/deliveries", user=customer).status, 404)
        self.assertEqual(request(base + "/retry", {"reason": "x"}, customer).status, 403)
        for body in ({}, {"reason": ""}, {"reason": "x", "more": 1}):
            self.assertEqual(request(base + "/retry", body, anna).status, 400)
        self.assertEqual(request("/api/internal/deliveries/999/close", {"reason": "x"}, anna).status, 404)
        self.assertEqual(request("/api/internal/deliveries/x/close", {"reason": "x"}, anna).status, 400)
        self.assertEqual(request(base + "/retry", {"reason": "Dienst läuft"}, anna).json()["counts"]["pending"], 1)
        self.assertEqual(self.rows("SELECT recorded_by, reason FROM document_delivery_decisions"), [{"recorded_by": "anna", "reason": "Dienst läuft"}])
        self.deliver(5)
        shown = request(path, user=customer).json()["documents"]
        self.assertEqual([d["delivery"] for d in shown if d["delivery"]],
                         [{"channel_label": "Post", "delivered_on": str(today() + timedelta(days=5))}])


if __name__ == "__main__":
    unittest.main()
