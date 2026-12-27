"""Einsprüche: Eingang, Zuständigkeit, Schutzwirkung, Fristen, Hinweise in Schreiben und Datenschutz."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch
import unittest

from api_client import USERS, request
from business_time import today
from dunning_case import dun
from holder_case import HolderCase
from test_schadenentscheidung import DecisionCase
from test_todesfall import CONTACT
from test_versichererkuendigung import InsurerCase
import reasons
from backend.auth import service as auth
from backend.database import applications as store
from backend.database import dispute_decisions, dispute_store
from backend.jobs import daily, erasure
from backend.modules.customers import identity
from backend.modules.customers.privacy import inventory, retention
from backend.modules.disputes import journal
from backend.modules.documents import remedies, service as documents

PASSWORD = "nur-ein-test-kennwort"
STAFF = (("anna", ["internal"]), ("bernd", ["internal", "legal"]), ("carla", ["internal"]), ("dora", ["internal", "legal"]), ("technik", ["technical"]))
HINT = "Sind Sie nicht einverstanden?"


class Disputes:
    """Gemeinsame Hilfen für Tests mit ``pid`` und einem Kunden."""
    owner = property(lambda self: getattr(self, "ada", None) or self.customer)

    def accounts(self, *names):
        for name, roles in STAFF:
            if not names or name in names:
                auth.create_user(name, PASSWORD, roles)

    def keys(self, kind=None, customer=None):
        found = [item["id"] for item in store.disputable_decisions(customer or self.owner)["decisions"]]
        return [key for key in found if kind is None or key.startswith(kind + ":")]

    def object(self, key=None, text="Das stimmt nicht", customer=None):
        return store.file_dispute(key or f"complaint:{self.pid}", text, "kunde", customer_id=customer or self.owner, by_customer=True)

    def record(self, key=None, text="Per Brief", **values):
        values = {"customer_id": self.owner, "channel": "letter", "received_on": store.clock.today(), **values}
        return store.file_dispute(key or f"complaint:{self.pid}", text, "anna", **values)

    def staff(self, item):
        return store.dispute_details(item["id"])

    def withdraw(self, item):
        return store.withdraw_dispute(item["id"], "kunde", customer_id=self.owner)

    def dispute_letters(self):
        return [row["title"] + "\n" + row["content"] for row in self.rows("SELECT title, content FROM documents WHERE kind = 'dispute' ORDER BY rowid")]

    def execute(self, sql, *params):
        with closing(store.open_store()) as db, db:
            db.execute(sql, params)


class RuleTests(unittest.TestCase):
    def test_deadline_and_urgency(self):
        self.assertEqual(journal.RULES.due_on("2026-12-25"), "2027-01-08")
        for end, urgent in ((None, False), ("2026-03-01", False), ("2026-03-02", True), ("2026-03-31", True), ("2026-04-01", False)):
            with self.subTest(end):
                self.assertEqual(journal.RULES.is_urgent(end, "2026-03-01"), urgent)

    def test_rules_need_positive_limits(self):
        for values in (("", 14, 30, 20), ("v", 0, 30, 20), ("v", 14, 0, 20), ("v", 14, 30, 0)):
            with self.subTest(values), self.assertRaises(ValueError):
                journal.DisputeRules(*values)


class IntakeTests(Disputes, HolderCase):
    begins_in = -200

    def test_case_assignment_and_receipt_belong_together(self):
        self.accounts()
        item = self.object()
        self.assertRegex(item["number"], r"^EIN-\d{4}-000001$")
        self.assertEqual((item["state"], item["received_on"], item["due_on"]), ("open", str(today()), journal.RULES.due_on(str(today()))))
        self.assertEqual([(entry["kind"], entry["content"]) for entry in item["entries"]], [("statement", "Das stimmt nicht")])
        [letter] = self.dispute_letters()
        for text in (f"Eingangsbestätigung: Ihre Beschwerde {item['number']}", f"antworten bis zum {item['due_on']}", remedies.FURTHER):
            self.assertIn(text, letter)
        self.assertEqual(self.staff(item)["assignee"], "anna")

    def test_all_or_nothing(self):
        self.accounts()
        with patch.object(documents, "create_dispute_document", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.object()
        self.assertEqual([self.rows(f"SELECT * FROM {table}") for table in ("disputes", "dispute_entries")], [[], []])
        self.assertEqual(self.dispute_letters(), [])

    def test_repeated_and_simultaneous_submissions_create_one_case(self):
        def submit(_):
            try:
                return self.object()["number"]
            except ValueError as error:
                return str(error)
        with ThreadPoolExecutor(6) as pool:
            answers = list(pool.map(submit, range(6)))
        self.assertEqual(sum(answer.startswith("EIN-") for answer in answers), 1)
        self.assertTrue(all("bereits offen" in answer for answer in answers if not answer.startswith("EIN-")))
        self.assertEqual((len(self.rows("SELECT id FROM disputes")), len(self.dispute_letters())), (1, 1))
        self.assertEqual(self.keys("complaint"), [])

    def test_supplement_and_withdrawal(self):
        item = self.object()
        item = store.supplement_dispute(item["id"], "Beleg folgt", "kunde", customer_id=self.ada)
        with self.assertRaisesRegex(ValueError, "bereits gespeichert"):
            store.supplement_dispute(item["id"], " Beleg folgt ", "kunde", customer_id=self.ada)
        item = self.withdraw(item)
        self.assertEqual((item["state"], item["due_on"], [entry["kind"] for entry in item["entries"]]), ("withdrawn", None, ["statement", "statement", "withdrawal"]))
        self.assertIn("Der Fall ist damit beendet", self.dispute_letters()[-1])
        for action in (lambda: self.withdraw(item), lambda: store.supplement_dispute(item["id"], "Neu", "kunde", customer_id=self.ada),
                       lambda: store.assign_dispute(item["id"], "anna", "anna")):
            with self.assertRaisesRegex(ValueError, "bereits beendet"):
                action()
        self.assertEqual(self.object(text="Neue Tatsachen")["number"][-6:], "000002")

    def test_staff_record_the_day_of_receipt_and_the_channel(self):
        early = str(today() - timedelta(days=5))
        item = self.record(received_on=early)
        self.assertEqual((item["received_on"], item["due_on"]), (early, journal.RULES.due_on(early)))
        self.assertEqual((item["entries"][0]["channel"], item["entries"][0]["recorded_by"]), ("letter", "anna"))
        self.withdraw(item)
        for values, text in (({"received_on": str(today() + timedelta(days=1))}, "Zukunft"), ({"received_on": "gestern"}, "JJJJ-MM-TT"),
                             ({"channel": "portal"}, "Eingangsweg"), ({"channel": None}, "Eingangsweg"), ({"customer_id": "fremd"}, "nicht gefunden"),
                             ({"customer_id": None}, "gehört zu einem Kunden"), ({"application_id": self.app}, "gehört zu einem Kunden"),
                             ({"text": " "}, "wird benötigt"), ({"text": "x" * 4001}, "höchstens")):
            with self.subTest(values), self.assertRaisesRegex(ValueError, text):
                self.record(**values)

    def test_late_receipt_is_still_accepted_and_named_in_the_letter(self):
        item = self.record(received_on=str(today() - timedelta(days=60)))
        self.assertTrue(store.list_disputes()["open"][0]["overdue"])
        self.assertIn("Antwortfrist ist schon abgelaufen", self.dispute_letters()[0])
        self.assertEqual(item["state"], "open")

    def test_quota_counts_only_the_portal(self):
        with patch.object(journal, "RULES", journal.DisputeRules("eng", 14, 30, 2)):
            item = self.object()
            store.supplement_dispute(item["id"], "Zwei", "kunde", customer_id=self.ada)
            with self.assertRaisesRegex(ValueError, "Heute sind keine weiteren"):
                store.supplement_dispute(item["id"], "Drei", "kunde", customer_id=self.ada)
            store.supplement_dispute(item["id"], "Per Telefon", "anna", channel="phone")

    def test_only_own_decisions_can_be_chosen(self):
        invoice = self.keys("invoice")[0]
        berta = self.change(str(today()))
        self.assertIn(invoice, self.keys())
        self.assertNotIn(invoice, self.keys(customer=berta))
        for key in (invoice, "invoice:x", "complaint:x", "", None, 5):
            with self.subTest(key), self.assertRaisesRegex(ValueError, "wogegen"):
                store.file_dispute(key, "Text", "berta", customer_id=berta, by_customer=True)
        item = self.object(invoice)
        for call in (lambda: store.dispute_details(item["id"], customer_id=berta), lambda: store.withdraw_dispute(item["id"], "berta", customer_id=berta),
                     lambda: store.dispute_details("unbekannt")):
            with self.assertRaises(journal.UnknownDispute):
                call()
        self.assertEqual(store.own_disputes(berta)["disputes"], [])

    def test_credit_note_is_named_as_such(self):
        row = {"id": "g", "number": "RE-1", "currency": "EUR", "recorded_at": store.clock.utc_now(), "customer_id": self.ada, "policy_id": self.pid}
        for amount, label in (("-5.00", "Gutschrift RE-1 über 5.00 EUR"), ("5.00", "Rechnung RE-1 über 5.00 EUR")):
            self.assertEqual(dispute_decisions._invoice({**row, "amount": amount}).label, label)

    def test_restriction_does_not_stop_legal_claims(self):
        store.cancel(self.pid, self.day(365), reason="customer_request")
        with self.at(self.day(366)):
            store.place_measure(self.ada, "restriction", "Strittig", "tester")
            self.assertEqual(self.record()["state"], "open")

    def test_after_a_death_report_the_contact_person_gets_the_letter(self):
        store.report_death(self.ada, str(today()), "Sterbeurkunde", CONTACT, "tester")
        count = len(self.dispute_letters())
        self.record(text="Von den Erben")
        self.assertEqual(len(self.dispute_letters()), count)
        letter = self.rows("SELECT kind, content FROM documents ORDER BY rowid DESC LIMIT 1")[0]
        self.assertEqual(letter["kind"], "death")
        self.assertIn(CONTACT["last_name"], letter["content"])

    def test_entries_are_final(self):
        item = self.object()
        for sql in ("UPDATE disputes SET received_on = '2020-01-01'", "DELETE FROM disputes", "UPDATE dispute_entries SET kind = 'escalation'",
                    "DELETE FROM dispute_entries"):
            with self.subTest(sql), self.assertRaises(sqlite3.DatabaseError):
                self.execute(sql)
        self.withdraw(item)
        with self.assertRaisesRegex(sqlite3.DatabaseError, "ended"), closing(store.open_store()) as db, db:
            journal.add(db, item["id"], "escalation", "rule", "x", store.clock.utc_now())

    def test_refused_wish_and_only_its_latest_repetition(self):
        for day in (150, 160):
            with self.assertRaisesRegex(ValueError, "Rückdatierungsfrist"):
                store.cancel(self.pid, str(today() - timedelta(days=day)), reason="customer_request")
        [key] = self.keys("request_refusal")
        self.assertIn("Abgelehnte Kündigung", self.object(key)["decision"]["label"])


class AssignmentTests(Disputes, DecisionCase):
    def setUp(self):
        super().setUp()
        self.accounts()

    def rejected(self):
        claim = self.reviewed()
        self.decide(claim, self.entry(claim, outcome="rejected", reason="Kein Nachweis"))
        return self.keys("claim_decision")[0]

    def test_decider_never_handles_the_objection(self):
        item = self.object(self.rejected())
        full = self.staff(item)
        self.assertEqual((full["assignee"], full["staff"]), ("bernd", ["bernd", "carla", "dora"]))
        with self.assertRaisesRegex(ValueError, "nicht beteiligt"):
            store.assign_dispute(item["id"], "anna", "bernd")
        with self.assertRaisesRegex(ValueError, "bereits zuständig"):
            store.assign_dispute(item["id"], "bernd", "bernd")
        self.assertEqual(store.assign_dispute(item["id"], "carla", "bernd")["assignee"], "carla")

    def test_only_adverse_and_current_claim_decisions(self):
        claim = self.reviewed("property_damage", "key_loss")
        self.assertEqual(self.keys("claim_decision"), [])
        cover = self.keys("claim_cover")
        claim = self.decide(claim, self.entry(claim), self.entry(claim, 2, "rejected", reason="Nicht im Tarif"))
        [first] = self.keys("claim_decision")
        self.assertTrue(set(cover).isdisjoint(self.keys("claim_cover")))
        running = self.object(first)
        self.decide(claim, self.entry(claim, 1, "partial", "10", "Zeitwert"))
        self.assertEqual(len(self.keys("claim_decision")), 1)
        self.assertIn("Ablehnung zu Schaden", self.staff(running)["decision"]["label"])

    def test_work_is_spread_and_missing_accounts_are_replaced(self):
        first, second = self.object(), self.object(self.keys("invoice")[0])
        self.assertEqual([self.staff(item)["assignee"] for item in (first, second)], ["anna", "bernd"])
        auth.disable_user("anna")
        self.assertEqual(daily.run_disputes()["created"], 1)
        self.assertEqual(self.staff(first)["assignee"], "carla")
        self.assertEqual(daily.run_disputes()["created"], 0)

    def test_overdue_case_is_reported_once_and_handed_over(self):
        item = self.object()
        due = today() + timedelta(days=14)
        self.assertEqual(daily.run_disputes(str(due))["created"], 0)
        late = str(due + timedelta(days=1))
        with self.at(late):
            self.assertEqual([daily.run_disputes(late)["created"] for _ in range(2)], [1, 0])
            full = self.staff(item)
        self.assertEqual([entry["kind"] for entry in full["entries"]], ["statement", "assignment", "escalation", "assignment"])
        self.assertEqual((full["assignee"], full["overdue"]), ("bernd", True))
        self.assertEqual([entry["kind"] for entry in store.dispute_details(item["id"], customer_id=self.ada)["entries"]], ["statement"])

    def test_one_failure_does_not_stop_the_others(self):
        first, second = self.object(), self.object(self.keys("invoice")[0])
        original, late = dispute_store._supervise_one, str(today() + timedelta(days=15))
        with patch.object(dispute_store, "_supervise_one", lambda db, key, day: 1 / 0 if key == first["id"] else original(db, key, day)), \
                patch("builtins.print") as shown, self.at(late):
            result = daily.run_disputes(late)
        self.assertEqual((result["checked"], result["created"], result["failed"]), (2, 1, 1))
        self.assertNotIn("stimmt", str(shown.call_args_list))


class DunningTests(Disputes, InsurerCase):
    def invoice(self):
        return self.keys("invoice")[0]

    def status(self, offset):
        [case] = store.policy_account(self.pid, self.day(offset))["dunning"]["cases"]
        return case["status"], case["disputed"]

    def test_contested_invoice_is_not_dunned(self):
        with self.on(0):
            item = self.object(self.invoice())
        self.assertEqual(dun(self.day(1), self.day(30)), [0, 0])
        with self.on(31):
            self.withdraw(item)
        self.assertEqual(dun(self.day(32)), [1])

    def test_open_objection_stops_the_next_stage(self):
        dun(self.day(1))
        with self.on(5):
            item = self.object(self.keys("dunning_notice")[0])
            self.assertIn("mahnen wir die Beträge aus dieser Mahnung nicht weiter", self.dispute_letters()[0])
        self.assertEqual((dun(self.day(16), self.day(60)), self.status(60)), ([0, 0], ("running", True)))
        with self.on(61):
            self.withdraw(item)
        self.assertEqual((dun(self.day(62)), self.status(62)), ([1], ("running", False)))

    def test_objection_prevents_termination_and_restarts_the_statutory_period(self):
        self.default()
        with self.on(39):
            item = self.object(self.invoice())
        self.assertEqual((self.status(45), self.propose(45)), (("running", True), 0))
        with self.on(45), self.assertRaisesRegex(ValueError, "offenen Einspruch"):
            reasons.insurer_cancel(self.pid, "payment_default", self.day(50), "anna")
        with self.on(50):
            self.withdraw(item)
            self.assertIn("erneut mindestens zwei Wochen", self.dispute_letters()[-1])
        self.assertEqual((self.status(64)[0], self.propose(64)), ("running", 0))
        self.assertEqual((self.status(70), self.propose(70)), (("completed", False), 1))

    def test_objection_after_the_proposal_blocks_its_approval(self):
        self.default()
        self.assertEqual(self.propose(), 1)
        with self.on(41):
            self.object(self.invoice())
            with self.assertRaisesRegex(ValueError, "offenen Einspruch"):
                reasons.insurer_cancel(self.pid, "payment_default", self.day(45), "anna")

    def test_payment_still_ends_a_contested_case(self):
        dun(self.day(1))
        with self.on(2):
            self.object(self.invoice())
            store.record_payment(self.pid, store.policy_account(self.pid)["balance"], self.day(2), "tester")
        self.assertEqual(store.policy_account(self.pid, self.day(3))["dunning"]["cases"][0]["status"], "ended")

    def test_other_objections_do_not_stop_dunning(self):
        with self.on(0):
            self.object()
        self.assertEqual(dun(self.day(1)), [1])

    def test_cancellation_goes_to_an_uninvolved_person_with_the_legal_role(self):
        self.accounts()
        self.default()
        with self.on(40):
            reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "bernd")
            other, item = self.object(), self.object(self.keys("insurer_cancellation")[0])
            full = self.staff(item)
            self.assertEqual((full["assignee"], full["staff"], full["urgent"]), ("dora", ["dora"], True))
            self.assertIn("hält die Kündigung nicht auf", self.dispute_letters()[-1])
            self.assertEqual([row["id"] for row in store.list_disputes()["open"]], [item["id"], other["id"]])
            with self.assertRaisesRegex(ValueError, "legal"):
                store.assign_dispute(item["id"], "carla", "anna")
            auth.disable_user("dora")
            store.withdraw_cancellation(self.pid, actor="bernd")
            self.assertEqual(self.keys("insurer_cancellation"), [])
        self.assertEqual(self.staff(item)["staff"], [])

    def test_case_without_a_suitable_person_waits_visibly(self):
        self.accounts("bernd")
        self.default()
        with self.on(40):
            reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "bernd")
            item = self.object(self.keys("insurer_cancellation")[0])
        self.assertIsNone(self.staff(item)["assignee"])
        self.accounts("dora")
        self.assertEqual(daily.run_disputes(self.day(41))["created"], 1)
        self.assertEqual(self.staff(item)["assignee"], "dora")


class LetterTests(Disputes, DecisionCase):
    """Kein belastendes Schreiben ohne Hinweis auf Einspruch, Schlichtung, Aufsicht und Gericht."""
    def hinted(self, kind):
        return [HINT in row["content"] and remedies.FURTHER in row["content"] for row in
                self.rows("SELECT content FROM documents WHERE kind = ? ORDER BY rowid", kind)]

    def test_claim_letters(self):
        claim = self.report()
        self.assertEqual(self.hinted("claim"), [False])
        claim = self.review(self.report(101, "key_loss"))
        self.assertEqual(self.hinted("claim")[-1], claim["items"][0]["outcome"] == "not_insured")
        claim = self.decide(self.reviewed(day=102))
        self.assertFalse(self.hinted("claim")[-1])
        for outcome, amount in (("partial", "10"), ("rejected", None), ("closed", None)):
            with self.subTest(outcome):
                claim = self.decide(claim, self.entry(claim, 1, outcome, amount, f"Grund {outcome}"))
                self.assertTrue(self.hinted("claim")[-1])

    def test_every_adverse_text_names_the_ways(self):
        person = dict(self.rows("SELECT * FROM customer_versions")[0], id=self.ada)
        now = store.clock.utc_now()
        snapshot = {"effective_at": "2030-01-01", "cancellation_reason": "Grund"}
        adjustment = {"effective_at": "2030-01-01", "currency": "EUR", "terminable_until": None, "product_version": "demo-2", "percent": "5", "reason": "Kosten",
                      "previous_premium": "50.00", "premium": "55.00"}
        letters = {
            "cancellation": lambda db: documents.create_insurer_cancellation_document(db, self.pid, snapshot, person, now),
            "premium_adjustment": lambda db: documents.create_adjustment_document(db, self.pid, adjustment, person, now),
            "expiry": lambda db: documents.create_expiry_document(db, self.pid, "2030-01-01", "Alter", person, now),
            "withdrawal": lambda db: documents.create_withdrawal_rejection(db, self.pid, now, "Zu spät", "2030-01-01", person, now),
            "dunning": lambda db: documents.create_dunning_document(db, self.pid, 1, None, [], "5.00", "EUR", "2030-01-01", person, now)}
        for kind, create in letters.items():
            with self.subTest(kind):
                with closing(store.open_store()) as db, db:
                    create(db)
                self.assertTrue(self.hinted(kind)[-1])

    def test_own_cancellation_and_ordinary_invoice_have_no_hint(self):
        store.cancel(self.pid, self.day(365), reason="customer_request")
        self.assertEqual((set(self.hinted("cancellation")), set(self.hinted("invoice"))), ({False}, {False}))


class ApplicationTests(Disputes, HolderCase):
    def letters_of(self, application):
        return self.rows("SELECT title, content FROM application_letters WHERE application_id = ? AND kind = 'dispute'", application)

    def reject(self, customer):
        """Ein weiterer Antrag, den die Regel ablehnt."""
        row = self.rows("SELECT * FROM applications WHERE id = ?", self.app)[0]
        new = dict(row, id="zweiter-antrag", customer_id=customer, technical_valid_to=None)
        now = store.clock.utc_now()
        with closing(store.open_store()) as db, db:
            db.execute(f"INSERT INTO applications ({', '.join(new)}) VALUES ({', '.join('?' for _ in new)})", tuple(new.values()))
            person = self.rows("SELECT * FROM customer_versions")[0]
            identity.record_request(db, new["id"], person, str(today()), now, {})
            db.execute("INSERT INTO application_decisions (application_id, recorded_at, effective_at, outcome, reason, ruleset, maximum) "
                       "VALUES (?, ?, ?, 'rejected', 'Vertragsgrenze', 'test', 1)", (new["id"], now, str(today())))
        return new["id"]

    def test_refusal_of_a_customer_can_be_contested_in_the_portal(self):
        application = self.reject(self.ada)
        item = self.object(self.keys("application_refusal")[0])
        self.assertIn(application, item["decision"]["label"])
        [letter] = self.letters_of(application)
        self.assertIn("besteht kein Versicherungsschutz aus diesem Antrag", letter["content"])
        self.withdraw(item)
        self.assertEqual(len(self.letters_of(application)), 2)

    def test_refusal_without_customer_is_recorded_by_staff_and_blocks_erasure(self):
        application = self.reject(None)
        self.assertEqual(self.keys("application_refusal"), [])
        [key] = [item["id"] for item in store.disputable_decisions(application_id=application)["decisions"]]
        item = self.record(key, customer_id=None, application_id=application)
        self.assertEqual((item["customer_id"], item["customer_name"] != ""), (None, True))
        far = f"{today().year + 5}-02-01"
        unit = lambda: next(unit for unit in self.units(far) if unit.application_id == application)
        self.assertEqual(unit().blocked, retention.OPEN_DISPUTE)
        store.withdraw_dispute(item["id"], "anna", channel="letter", received_on=str(today()))
        self.assertIsNone(unit().blocked)

    def units(self, day):
        with closing(store.open_store()) as db:
            return retention.all_units(db, day)


class PrivacyTests(Disputes, HolderCase):
    begins_in = -200

    def erase(self, day):
        with self.at(day):
            return erasure.approve(erasure.preview("admin")["run_id"], "admin")

    def test_open_objection_blocks_erasure_and_later_everything_is_erased(self):
        self.accounts()
        item = self.object(text="Vertrauliches Vorbringen")
        store.cancel(self.pid, self.day(365), reason="customer_request")
        far = f"{today().year + 12}-02-01"
        with patch.object(retention, "_account", lambda *_: (0, 0)):
            self.erase(far)
            self.assertIn("Vertrauliches", str(self.rows("SELECT content FROM dispute_entries")))
            self.withdraw(item)
            self.assertEqual(self.erase(far)["failed"], 0)
        self.assertEqual({row["content"] for row in self.rows("SELECT content FROM dispute_entries WHERE content IS NOT NULL")}, {inventory.ERASED})
        self.assertNotIn("Vertrauliches", str(self.rows("SELECT content FROM documents")))
        with self.assertRaisesRegex(ValueError, "gelöscht"):
            self.record()

    def test_disclosure_names_no_staff(self):
        self.accounts()
        self.object(text="Mein Vorbringen")
        found = {table["name"]: table["records"] for table in store.disclose(self.ada, "Ersuchen", "tester")["tables"]}
        self.assertIn("Mein Vorbringen", str(found["dispute_entries"]))
        self.assertNotIn("anna", str(found["dispute_entries"]) + str(found["disputes"]))


class RouteTests(Disputes, HolderCase):
    begins_in = -200

    def test_portal_and_staff_routes(self):
        self.accounts()
        user, key = dict(USERS["customer"], customer_id=self.ada), f"complaint:{self.pid}"
        made = request("/api/customer/disputes", {"decision": key, "content": "Text"}, user)
        self.assertEqual(made.status, 200, made.json())
        self.assertNotIn("assignee", made.json()["dispute"])
        base = "/disputes/" + made.json()["dispute"]["id"]
        for extra in ({"customer_id": "fremd"}, {"channel": "letter"}, {"received_on": "2020-01-01"}):
            self.assertEqual(request("/api/customer/disputes", {"decision": key, "content": "Text", **extra}, user).status, 400)
        self.assertEqual(request("/api/customer" + base + "/statements", {"content": "Mehr"}, user).status, 200)
        self.assertEqual(request("/api/customer" + base + "/assignment", {"assignee": "bernd"}, user).status, 404)
        intake = {"channel": "phone", "received_on": str(today())}
        staff = USERS["internal"]
        self.assertEqual(request("/api/internal" + base + "/statements", {"content": "Am Telefon", **intake}, staff).status, 200)
        self.assertEqual(request("/api/internal" + base + "/statements", {"content": "Ohne Weg"}, staff).status, 400)
        self.assertEqual(request("/api/internal" + base + "/assignment", {"assignee": "technik"}, staff).status, 400)
        self.assertEqual(request("/api/internal" + base + "/assignment", {"assignee": "carla"}, staff).json()["dispute"]["assignee"], "carla")
        self.assertEqual(len(request("/api/internal/disputes", user=staff).json()["open"]), 1)
        choices = request(f"/api/internal/customers/{self.ada}/disputable-decisions", user=staff).json()
        self.assertEqual((key in str(choices["decisions"]), len(choices["channels"])), (False, 4))
        self.assertEqual(request(f"/api/internal/applications/{self.app}/disputable-decisions", user=staff).json()["decisions"], [])
        self.assertEqual(request("/api/customer" + base + "/withdrawal", {}, user).json()["dispute"]["state"], "withdrawn")
        body = {"decision": key, "content": "Brief", "customer_id": self.ada, **intake}
        self.assertEqual(request("/api/internal/disputes", body, staff).status, 200)
        self.assertEqual([len(request("/api/customer/disputes", user=user).json()["disputes"])], [2])

    def test_foreign_and_unknown_cases_look_the_same(self):
        item, berta = self.object(), self.change(str(today() + timedelta(days=1)))
        user = dict(USERS["customer"], customer_id=berta)
        answers = [(answer.status, answer.json()) for key in (item["id"], "unbekannt") for answer in (
            request(f"/api/customer/disputes/{key}", user=user), request(f"/api/customer/disputes/{key}/statements", {"content": "x"}, user),
            request(f"/api/customer/disputes/{key}/withdrawal", {}, user))]
        self.assertEqual({str(answer) for answer in answers}, {str((404, {"error": "Einspruch nicht gefunden."}))})


if __name__ == "__main__":
    unittest.main()
