"""Arbeitskorb: Vollständigkeit, Fristen und Reihenfolge, Verschwinden der Fälle, Erinnerungen und Rechte."""
import sqlite3
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from api_client import USERS, request
from business_time import today
from holder_case import HolderCase
from backend.database import applications as store, oversight_store, worklist_store
from backend.jobs import daily, rulesets
from backend.modules.policies import periods
from backend.modules.worklist import register
from backend.processes import staff_tasks

TODAY = today()
STAFF = ["anna", "bernd"]
LEADER = {"username": "lena", "roles": ["internal", "management"], "customer_id": None}
BASE = "/api/internal/worklist"


class RegisterTests(unittest.TestCase):
    def test_every_task_with_a_person_is_listed_or_exempt_with_a_reason(self):
        needed = {task.code for task in staff_tasks.TASKS if task.role != "channel"} - {"worklist"}
        covered = {code for kind in register.KINDS.values() for code in kind.tasks}
        self.assertEqual(needed - covered - set(register.EXEMPT), set())
        self.assertEqual(covered & set(register.EXEMPT), set())
        self.assertLessEqual(covered | set(register.EXEMPT), {task.code for task in staff_tasks.TASKS})
        self.assertTrue(all(register.EXEMPT.values()))

    def test_every_kind_is_documented(self):
        text = (Path(__file__).parents[1] / "docs" / "betrieb" / "arbeitskorb.md").read_text(encoding="utf-8")
        for kind in register.KINDS.values():
            self.assertIn(kind.label, text)


class BasketTests(HolderCase):
    begins_in = -30

    def setUp(self):
        super().setUp()
        for module in (worklist_store, oversight_store):
            staff = patch.object(module.auth, "staff_names", lambda *_: STAFF)
            staff.start()
            self.addCleanup(staff.stop)

    def cases(self, kind=None):
        return [case for case in worklist_store.overview()["cases"] if kind in (None, case["kind"])]

    def claim(self):
        return store.report_claim(self.pid, {"occurred_on": str(TODAY), "description": "Vase", "location": None,
                                             "items": [{"damage_kind": "property_damage", "description": "Vase"}]}, "tester")

    def message(self):
        return store.start_conversation(self.ada, "general", "Frage", "Text", "ada", by_customer=True)

    def test_cases_are_sorted_by_deadline_and_vanish_with_their_reason(self):
        claim, conversation = self.claim(), self.message()
        found = self.cases()
        self.assertEqual([case["kind"] for case in found], ["mailbox", "claim"])
        self.assertEqual([case["source"] for case in found], ["own", "law"])
        self.assertEqual(found[1]["due_on"], str(periods.month_after_receipt(date.fromisoformat(str(TODAY)))))
        self.assertEqual(found[1]["href"], f"#/claims/{claim['id']}")
        store.close_conversation(conversation["id"], "Geklärt", "anna")
        self.assertEqual([case["kind"] for case in self.cases()], ["claim"])

    def test_a_paused_process_is_a_case_without_deadline(self):
        oversight_store.switch("dunning", "paused", "Prüfung", "lena", True, rulesets.current())
        found = self.cases("oversight")
        self.assertEqual([(case["key"], case["due_on"]) for case in found], [("dunning", None)])

    def test_reminder_three_working_days_before_once_and_to_the_deputy(self):
        conversation = self.message()
        due = date.fromisoformat(self.cases("mailbox")[0]["due_on"])
        early = due - timedelta(days=14)
        self.assertEqual(worklist_store.remind(str(early)), (0, 0))
        worklist_store.assign_deputy("mailbox", "bernd", "lena")
        worklist_store.remind(str(due))
        self.assertEqual(worklist_store.remind(str(due))[1], 0)
        self.assertEqual(self.rows("SELECT COUNT(*) AS n FROM worklist_reminders WHERE case_key = ?", conversation["id"])[0]["n"], 1)
        self.assertTrue(self.cases("mailbox")[0]["reminded"])

    def test_a_paused_reminder_process_sends_nothing(self):
        self.message()
        oversight_store.switch(daily.WORKLIST_JOB, "paused", "Prüfung", "lena", True, rulesets.current())
        self.assertEqual(worklist_store.remind("2099-01-01"), (0, 0))
        self.assertEqual(daily.run_worklist()["held"], "paused")

    def test_records_are_final(self):
        worklist_store.assign_deputy("claim", "anna", "lena")
        for sql in ("DELETE FROM worklist_deputies", "UPDATE worklist_deputies SET kind = 'mailbox'"):
            with self.subTest(sql), self.assertRaisesRegex(sqlite3.DatabaseError, "final"), closing(store.open_store()) as db, db:
                db.execute(sql)

    def test_only_internal_staff_read_and_only_management_assigns(self):
        self.claim()
        body = {"deputy": "anna"}
        self.assertEqual(request(BASE, None, USERS["internal"]).status, 200)
        self.assertFalse(request(BASE, None, USERS["internal"]).json()["can_assign"])
        self.assertEqual(request(f"{BASE}/kinds/claim/deputy", body, USERS["internal"]).status, 403)
        self.assertEqual(request(f"{BASE}/kinds/claim/deputy", body, LEADER).json()["deputies"], {"claim": "anna"})
        self.assertEqual(request(f"{BASE}/kinds/fremd/deputy", body, LEADER).status, 404)
        self.assertEqual(request(f"{BASE}/kinds/claim/deputy", {"deputy": "fremd"}, LEADER).status, 400)
        for area in ("customer", "technical"):
            self.assertEqual(request(BASE, None, USERS[area]).status, 403)


if __name__ == "__main__":
    unittest.main()
