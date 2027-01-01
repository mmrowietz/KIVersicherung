"""Auswertung der Vertragsereignisse im Tageslauf und Abschluss der Prüfliste."""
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
from backend.automation import rules, worker
from backend.automation.store import history, record_policy_event
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.customers.privacy import inventory
from backend.modules.products.demo_tariff import calculate_demo

SINGLE = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
BERTA = dict(DEMO_CUSTOMER, first_name="Berta", last_name="Muster", street="Anderer Weg", email="berta@example.test")
TODAY = today()


class RuleTests(unittest.TestCase):
    def test_every_event_has_label_and_expected_documents(self):
        self.assertEqual(set(rules.LABELS), set(rules.EXPECTED))

    def test_all_expected_groups_are_needed(self):
        for documents, outcome in ((("policy", "invoice"), "completed"), (("policy",), "review"), (("invoice",), "review"), ((), "review")):
            with self.subTest(documents=documents):
                self.assertEqual(rules.decide("PolicyIssued", "regular", documents)[1], outcome)

    def test_origin_unknown_kind_and_lapsed_changes(self):
        for args, outcome in ((("PolicyCancelled", "correction", ["cancellation"]), "completed"),
                              (("PolicyCancelled", "import", ["cancellation"]), "review"),
                              (("InvoiceDue", "regular", ["invoice"]), "review"),
                              (("PolicyChangeRevised", "correction", ["cancellation"], "family"), "review"),
                              (("PolicyChangeRevised", "correction", ["cancellation"], "renewal"), "completed"),
                              (("PolicyChangeRevised", "correction", ["cancellation"], "adjustment"), "completed")):
            with self.subTest(args=args):
                self.assertEqual(rules.decide(*args)[1], outcome)


class ReviewCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()
        app = store.submit(SINGLE, calculate_demo(SINGLE), str(TODAY), customer=dict(DEMO_CUSTOMER))
        self.application, self.ada = app["id"], app["customer_id"]
        self.pid = store.issue(app["id"])["policy_id"]

    def rows(self, sql, *params):
        with closing(store.open_store()) as db:
            return [dict(row) for row in db.execute(sql, params)]

    def execute(self, sql, *params):
        with closing(store.open_store()) as db, db:
            db.execute(sql, params)

    def evaluate(self):
        result = daily.run_events()
        self.assertEqual(result["failed"], 0)
        return result["created"]

    def lapse(self):
        """Eine geplante Änderung entfällt durch eine frühere Kündigung."""
        store.change_policy(self.pid, {"family": "Couple"}, str(TODAY + timedelta(days=200)), "Heirat")
        store.cancel(self.pid, str(TODAY + timedelta(days=100)), reason="customer_request")
        self.assertEqual(self.evaluate(), 1)
        return store.list_reviews()["reviews"][0]


class EvaluationTests(ReviewCase):
    def test_contract_events_are_completed_without_new_documents(self):
        store.change_policy(self.pid, {"family": "Couple"}, str(TODAY), "Heirat")
        store.change_customer(self.ada, {"street": "Neuer Weg"}, str(TODAY + timedelta(days=5)), "Umzug")
        documents = len(self.rows("SELECT 1 FROM documents"))
        self.assertEqual(store.list_reviews()["pending"], 3)
        self.assertEqual([self.evaluate(), self.evaluate()], [0, 0])
        self.assertEqual({(e["outcome"], e["ruleset"]) for e in history()}, {("completed", rules.RULESET)})
        self.assertEqual((len(self.rows("SELECT 1 FROM action_decisions")), len(self.rows("SELECT 1 FROM documents"))), (3, documents))
        self.assertEqual(store.list_reviews(), {"reviews": [], "total": 0, "pending": 0})

    def test_revocation_is_completed(self):
        store.revoke_application(self.application, "customer_request")
        self.assertEqual(self.evaluate(), 0)
        self.assertIn("PolicyApplicationRevoked", {e["kind"] for e in history()})

    def test_missing_document_is_reviewed(self):
        self.execute("DELETE FROM document_deliveries")
        self.execute("DELETE FROM withdrawal_instructions")
        self.execute("DELETE FROM documents WHERE kind = 'policy'")
        self.assertEqual(self.evaluate(), 1)
        self.assertIn("fehlt", store.list_reviews()["reviews"][0]["reason"])

    def test_document_of_another_process_does_not_count(self):
        self.execute("DELETE FROM document_deliveries")
        self.execute("UPDATE documents SET recorded_at = '2020-01-01T00:00:00+00:00' WHERE kind = 'policy'")
        self.assertEqual(self.evaluate(), 1)

    def test_lapsed_customer_change_is_reviewed(self):
        item = self.lapse()
        self.assertEqual((item["kind"], item["label"], item["policy_id"]), ("PolicyChangeRevised", "Änderung neu bewertet", self.pid))
        self.assertIn("entfallen", item["reason"])

    def test_daily_run_evaluates_events_of_its_own_jobs(self):
        day = str(TODAY + timedelta(days=340))
        self.assertEqual([r["failed"] for r in daily.run_all(day)], [0] * len(daily.JOBS))
        self.assertEqual(store.list_reviews()["pending"], 0)
        self.assertIn("Prüfliste", daily.summary({"job": daily.EVENT_JOB, "checked": 1, "created": 1, "failed": 0}))

    def test_import_for_unknown_policy_does_not_stop_the_run(self):
        record_policy_event("extern-1", "unbekannt", {"status": "cancelled"}, "PolicyCancelled", "import", str(TODAY))
        self.evaluate()
        item = store.list_reviews()["reviews"][0]
        self.assertEqual((item["policy_id"], item["origin_label"]), ("unbekannt", "Import"))
        self.assertEqual(self.rows("SELECT 1 FROM event_outbox WHERE processed_at IS NULL"), [])

    def test_parallel_runs_decide_once(self):
        start, results = threading.Barrier(3), []

        def run():
            start.wait()
            results.append(daily.run_events())
        threads = [threading.Thread(target=run) for _ in range(3)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual((sum(r["failed"] for r in results), len(self.rows("SELECT 1 FROM action_decisions"))), (0, 1))

    def test_failure_leaves_the_event_open(self):
        with patch.object(worker, "decide", side_effect=RuntimeError):
            self.assertEqual(daily.run_events()["failed"], 1)
        self.assertEqual(store.list_reviews()["pending"], 1)
        self.assertEqual(self.evaluate(), 0)

    def test_decisions_of_the_first_ruleset_stay_and_reviews_are_listed(self):
        event = self.rows("SELECT id FROM domain_events")[0]["id"]
        self.execute("""INSERT INTO action_decisions (event_id, action, outcome, reason, ruleset, decided_at)
                        VALUES (?, 'unassigned', 'review', 'Alt', 'local-example-v1', '2026-01-01T00:00:00+00:00')""", event)
        self.execute("UPDATE event_outbox SET processed_at = '2026-01-01T00:00:00+00:00'")
        self.assertEqual(self.evaluate(), 0)
        self.assertEqual([(i["reason"], i["ruleset"]) for i in store.list_reviews()["reviews"]], [("Alt", "local-example-v1")])


class ReissueTests(ReviewCase):
    def remove(self, *kinds):
        self.execute("DELETE FROM document_deliveries")
        self.execute("DELETE FROM withdrawal_instructions")
        for kind in kinds:
            self.execute("DELETE FROM documents WHERE kind = ?", kind)

    def titles(self):
        return sorted((row["kind"], row["title"].startswith("Nachträglich erstellt: ")) for row in self.rows("SELECT kind, title FROM documents"))

    def test_missing_contract_documents_are_created_once(self):
        self.remove("policy", "invoice")
        self.assertEqual(self.evaluate(), 1)
        self.assertEqual(daily.run_reviews()["created"], 1)
        self.assertEqual(self.titles(), [("invoice", True), ("policy", True)])
        self.assertEqual(store.list_reviews()["total"], 0)
        self.assertEqual(daily.run_reviews()["created"], 0)
        self.assertEqual(len(self.titles()), 2)
        self.assertEqual(len(self.rows("SELECT 1 FROM withdrawal_instructions")), 1)

    def test_missing_cancellation_confirmation_is_created(self):
        store.cancel(self.pid, str(TODAY + timedelta(days=100)), reason="customer_request")
        self.remove("cancellation")
        self.assertEqual(self.evaluate(), 1)
        self.assertEqual(daily.run_reviews()["created"], 1)
        self.assertIn(("cancellation", True), self.titles())

    def test_later_events_leave_the_entry_to_a_person(self):
        self.remove("policy")
        store.change_policy(self.pid, {"family": "Couple"}, str(TODAY), "Heirat")
        self.assertEqual(self.evaluate(), 1)
        self.assertEqual(daily.run_reviews()["created"], 0)
        self.assertEqual(store.list_reviews()["total"], 1)
        self.assertNotIn(("policy", True), self.titles())


class ClosureTests(ReviewCase):
    def test_closing_needs_a_reason_and_happens_once(self):
        item = self.lapse()
        for reason in (None, " ", 5, "x" * 201):
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                store.close_review(item["id"], reason, "anna")
        self.assertEqual(store.close_review(item["id"], "Kunde angerufen", "anna")["total"], 0)
        with self.assertRaises(store.UnknownReview):
            store.close_review(item["id"], "Noch einmal", "anna")
        closed = self.rows("SELECT reason, recorded_by, decision_id FROM action_decision_closures")
        self.assertEqual(closed, [{"reason": "Kunde angerufen", "recorded_by": "anna", "decision_id": item["id"]}])
        self.assertEqual(len([e for e in history() if e["closed_at"]]), 1)

    def test_database_protects_decisions_and_closures(self):
        item = self.lapse()
        completed = self.rows("SELECT id FROM action_decisions WHERE outcome = 'completed'")[0]["id"]
        store.close_review(item["id"], "Geklärt", "anna")
        insert = "INSERT INTO action_decision_closures (decision_id, reason, recorded_by, recorded_at, effective_at) VALUES (?, 'x', 'x', 'x', 'x')"
        for sql, params in ((insert, (item["id"],)), (insert, (completed,)), (insert, (999,)),
                            ("UPDATE action_decisions SET outcome = 'completed'", ()),
                            ("UPDATE action_decision_closures SET recorded_by = 'x'", ())):
            with self.subTest(sql=sql[:45], params=params), self.assertRaises(sqlite3.IntegrityError):
                self.execute(sql, *params)

    def test_reason_is_withheld_and_erased_even_at_the_moment_of_a_transfer(self):
        store.change_holder(self.pid, str(TODAY + timedelta(days=30)), "Single", 0, "Verkauf", "tester", customer=BERTA, birth_date="1980-05-05")
        event = self.rows("SELECT id FROM domain_events WHERE kind = 'PolicyChanged'")[0]["id"]
        self.execute("""INSERT INTO action_decisions (event_id, action, outcome, reason, ruleset, decided_at)
                        VALUES (?, 'manual_review', 'review', 'Test', 'x', '2026-01-01T00:00:00+00:00')""", event)
        self.execute("UPDATE event_outbox SET processed_at = '2026-01-01T00:00:00+00:00'")
        store.close_review(store.list_reviews()["reviews"][0]["id"], "Zoe hat zugestimmt", "anna")
        disclosed = json.dumps(store.disclose(self.ada, "Anfrage", "tester"), ensure_ascii=False)
        self.assertIn("Abschlüsse der Prüfliste", disclosed)
        self.assertNotIn("Zoe", disclosed)
        with closing(store.open_store()) as db, db:
            inventory.erase(db, inventory.subject(db, [self.ada], self.pid), ("contract",))
        self.assertEqual(self.rows("SELECT reason FROM action_decision_closures"), [{"reason": inventory.ERASED}])

    def test_routes_are_internal(self):
        item, customer, anna = self.lapse(), dict(USERS["customer"], customer_id=self.ada), dict(USERS["internal"], username="anna")
        path = f"/api/internal/event-reviews/{item['id']}/close"
        self.assertEqual(request("/api/internal/event-reviews", user=customer).status, 403)
        self.assertEqual(request("/api/customer/event-reviews", user=customer).status, 404)
        self.assertEqual(request(path, {"reason": "x"}, customer).status, 403)
        for body in ({}, {"reason": ""}, {"reason": "x", "more": 1}):
            self.assertEqual(request(path, body, anna).status, 400)
        self.assertEqual(request("/api/internal/event-reviews/999/close", {"reason": "x"}, anna).status, 404)
        self.assertEqual(request("/api/internal/event-reviews/x/close", {"reason": "x"}, anna).status, 400)
        self.assertEqual(request("/api/internal/event-reviews", user=anna).json()["total"], 1)
        self.assertEqual(request(path, {"reason": "Geklärt"}, anna).json(), {"reviews": [], "total": 0, "pending": 0})
        self.assertEqual(self.rows("SELECT recorded_by FROM action_decision_closures"), [{"recorded_by": "anna"}])


if __name__ == "__main__":
    unittest.main()
