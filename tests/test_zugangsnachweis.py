"""Aus der letzten Mahnung folgt nur etwas, wenn ihr Zugang nachgewiesen ist."""
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from unittest.mock import patch

from api_client import USERS, request
from dunning_case import as_later_premium
from holder_case import HolderCase
import reasons
from backend.database import applications as store
from backend.database.migrations import runner
from backend.jobs import daily
from backend.modules.documents import channels


class ReceiptCase(HolderCase):
    begins_in = 10

    def setUp(self):
        super().setUp()
        as_later_premium(self)
        self.due = date.fromisoformat(self.rows("SELECT due_date FROM invoices")[0]["due_date"])

    def on(self, offset):
        return str(self.due + timedelta(days=offset))

    def dun(self, *offsets):
        for offset in offsets:
            with self.at(self.on(offset)):
                self.assertEqual(daily.run_dunning(self.on(offset))["created"], 1)

    def deliver(self, *offsets):
        for offset in offsets:
            with self.at(self.on(offset)):
                self.assertEqual(daily.run_deliveries(self.on(offset))["failed"], 0)

    def propose(self, offset):
        with self.at(self.on(offset)):
            return daily.run_proposals(self.on(offset))["created"]

    def case(self, offset=60):
        return store.policy_account(self.pid, self.on(offset))["dunning"]["cases"][0]

    def open_in_portal(self, offset, user=None, area="customer"):
        with self.at(self.on(offset)):
            return request(f"/api/{area}/policies/{self.pid}/documents", None, user or dict(USERS["customer"], customer_id=self.ada))


class ProofTests(ReceiptCase):
    def test_only_the_final_notice_goes_out_with_proof(self):
        self.dun(1)
        self.deliver(1)
        self.assertEqual(self.rows("SELECT * FROM document_proof_letters"), [])
        self.dun(16)
        self.deliver(16, 17)
        letter, = self.rows("SELECT outcome, effective_at FROM document_proof_letters")
        proof, = self.rows("SELECT source, received_on, business_valid_from FROM document_receipts")
        self.assertEqual((letter["outcome"], proof["source"], proof["received_on"], proof["business_valid_from"]), ("sent", "post", self.on(16), self.on(16)))
        self.assertEqual(self.propose(40), 1)

    def test_without_proof_there_is_no_proposal(self):
        self.dun(1, 16)
        with patch.object(channels, "proof_of", return_value=None):
            self.deliver(16, 17, 60)
        self.assertEqual(self.rows("SELECT outcome FROM document_proof_letters"), [{"outcome": "sent"}])
        self.assertEqual((self.propose(60), self.case()["status"], self.case()["needs_proof"]), (0, "running", True))
        self.assertEqual(store.list_proposals(self.on(60)), [])

    def test_the_period_starts_with_the_proven_day(self):
        self.dun(1, 16)
        with patch.object(channels, "proof_of", return_value=None):
            self.deliver(16)
        with patch.object(channels, "proof_of", return_value=self.on(50)):
            self.deliver(50)
        self.assertEqual(self.propose(64), 0)
        self.assertEqual(self.propose(70), 1)

    def test_failed_letters_are_repeated_the_next_day(self):
        self.dun(1, 16)
        with patch.object(channels, "send_with_proof", side_effect=OSError("Druckdienst")):
            self.deliver(16, 16)
        self.assertEqual((self.rows("SELECT outcome FROM document_proof_letters"), self.case()["needs_proof"]), ([{"outcome": "failed"}], True))
        self.deliver(17)
        self.assertEqual(self.rows("SELECT received_on FROM document_receipts"), [{"received_on": self.on(17)}])

    def test_implausible_answers_prove_nothing(self):
        self.dun(1, 16)
        for day in (self.on(15), self.on(30)):
            with patch.object(channels, "proof_of", return_value=day):
                self.deliver(16)
        with patch.object(channels, "proof_of", side_effect=OSError("Rückmeldung")):
            self.deliver(16)
        self.assertEqual(self.rows("SELECT * FROM document_receipts"), [])

    def test_opening_in_the_portal_counts_once(self):
        self.dun(1, 16)
        self.assertEqual(self.open_in_portal(18, USERS["internal"], "internal").status, 200)
        self.assertEqual(self.rows("SELECT * FROM document_receipts"), [], "Mitarbeitende öffnen das Schreiben nicht für den Kunden.")
        self.open_in_portal(20)
        self.open_in_portal(25)
        self.assertEqual(self.rows("SELECT source, received_on FROM document_receipts"), [{"source": "portal", "received_on": self.on(20)}])
        self.assertEqual(self.case()["notices"][-1]["receipt"]["source_label"], "im Portal geöffnet")
        self.deliver(26)
        self.assertEqual(self.rows("SELECT * FROM document_proof_letters"), [])
        self.assertEqual(self.propose(45), 1)

    def test_customers_do_not_see_the_state_of_the_proof(self):
        self.dun(1, 16)
        with self.at(self.on(18)):
            shown = request(f"/api/customer/policies/{self.pid}/account", None, dict(USERS["customer"], customer_id=self.ada)).json()["account"]
        self.assertNotIn("needs_proof", shown["dunning"]["cases"][0])
        self.assertNotIn("receipt", shown["dunning"]["cases"][0]["notices"][-1])

    def test_paid_cases_need_no_letter(self):
        self.dun(1, 16)
        with self.at(self.on(17)):
            store.record_payment(self.pid, store.policy_account(self.pid)["balance"], self.on(17), "tester")
        self.deliver(17)
        self.assertEqual(self.rows("SELECT * FROM document_proof_letters"), [])

    def test_proof_is_final(self):
        self.dun(1, 16)
        self.deliver(16)
        with closing(store.open_store()) as db:
            for change in ("UPDATE document_receipts SET received_on = '2020-01-01'", "UPDATE document_proof_letters SET outcome = 'failed'",
                           "INSERT INTO document_receipts (document_id, source, received_on, ruleset, recorded_at, effective_at) "
                           "SELECT document_id, 'post', received_on, ruleset, recorded_at, effective_at FROM document_receipts"):
                with self.subTest(change), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(change)


class MigrationTests(ReceiptCase):
    def test_former_proposals_and_decisions_are_kept(self):
        self.dun(1, 16)
        self.deliver(16)
        self.assertEqual(self.propose(40), 1)
        with self.at(self.on(41)):
            reasons.reject_proposal(self.pid, "Ratenzahlung vereinbart", "tester")
        former = "id, policy_id, case_id, event_code, ruleset, recorded_at, effective_at, technical_valid_from, technical_valid_to, business_valid_from, business_valid_to"
        before = [self.rows(f"SELECT {former} FROM termination_proposals"), self.rows("SELECT * FROM termination_proposal_decisions")]
        with closing(store.open_store()) as db:
            db.execute("PRAGMA foreign_keys = OFF")
            db.executescript(f"""
                CREATE TABLE former (id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
                    case_id INTEGER NOT NULL UNIQUE REFERENCES dunning_cases(id), event_code TEXT NOT NULL, ruleset TEXT NOT NULL,
                    recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, technical_valid_from TEXT, technical_valid_to TEXT,
                    business_valid_from TEXT, business_valid_to TEXT);
                INSERT INTO former SELECT {former} FROM termination_proposals;
                DROP TABLE termination_proposals; ALTER TABLE former RENAME TO termination_proposals;
                DROP TABLE document_receipts; DROP TABLE document_proof_letters;
                PRAGMA user_version = 46;
            """)
        with closing(store.open_store()) as db:
            self.assertEqual(runner.version(db), runner.LATEST)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual([self.rows(f"SELECT {former} FROM termination_proposals"), self.rows("SELECT * FROM termination_proposal_decisions")], before)
        self.assertTrue(before[0][0]["technical_valid_from"])
