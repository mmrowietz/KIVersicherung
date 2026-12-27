"""Verfahren vor Schlichtung, Aufsicht und Gericht: Schutz, Fristen, Ergebnis, Umsetzung, Instanzen, Kosten und Datenschutz."""
import sqlite3
import unittest
from datetime import timedelta
from unittest.mock import patch

from api_client import USERS, request
from business_time import today
from dunning_case import dun
from holder_case import HolderCase
from test_einspruch_entscheidung import Reviews
from test_schadenentscheidung import DecisionCase
from test_versichererkuendigung import InsurerCase
import reasons
from backend.auth import service as auth
from backend.database import applications as store
from backend.database import proceeding_store
from backend.jobs import daily, erasure
from backend.modules.customers.privacy import inventory, retention
from backend.modules.disputes import proceedings

RULES = proceedings.RULES
NOW = lambda offset=0: str(today() + timedelta(days=offset))
WAYS = "Schutz vor Mahnungen endet"


class RuleTests(unittest.TestCase):
    def test_rules_need_all_reserves_and_positive_limits(self):
        for values in (("", RULES.reserves, (1,), 7), ("v", RULES.reserves[:2], (1,), 7), ("v", (*RULES.reserves[:2], ("lawsuit", "-1")), (1,), 7),
                       ("v", RULES.reserves, (), 7), ("v", RULES.reserves, (-1,), 7), ("v", RULES.reserves, (1,), 0)):
            with self.subTest(values), self.assertRaises(ValueError):
                proceedings.ProceedingRules(*values)

    def test_reminder_steps(self):
        for due, step in (("2026-01-16", None), ("2026-01-15", 14), ("2026-01-09", 14), ("2026-01-08", 7), ("2026-01-04", 3), ("2026-01-02", 1), ("2026-01-01", 0)):
            with self.subTest(due):
                self.assertEqual(RULES.reminder(due, "2026-01-01"), step)

    def test_every_result_ends_or_names_how_it_takes_effect(self):
        for kind, outcomes in proceedings.RESULTS.items():
            for outcome in outcomes:
                with self.subTest(kind=kind, outcome=outcome):
                    self.assertIn(outcome, proceedings.outcomes(kind))
                    self.assertTrue(proceedings.told(kind, outcome))
                    self.assertEqual(bool(proceedings.bases(kind, outcome)), not proceedings.ends_at_once(kind, outcome) and outcome not in ("objection", "objected"))


class Proceedings(Reviews):
    """Kurze Aufrufe. Zuständig ist nach Regel ``bernd``, die zweite Person mit der Rolle ``legal`` ist ``dora``."""
    def open(self, item, kind="lawsuit", body="Amtsgericht Musterstadt", actor="anna", **values):
        found = store.open_proceeding(item["id"], kind, body, "Zahlung", values.pop("received_on", None) or store.clock.today(), actor, **values)
        return found["proceedings"][-1]

    def now(self, proceeding):
        with store.open_store() as db:
            return proceedings.for_staff(db, proceedings.find(db, proceeding["id"]), store.clock.today())

    def result(self, proceeding, outcome, actor="bernd", day=None):
        store.record_proceeding_result(proceeding["id"], outcome, "Tenor", day or store.clock.today(), actor)
        return self.now(proceeding)

    def effect(self, proceeding, basis, actor="bernd", day=None):
        store.record_proceeding_effect(proceeding["id"], basis, "Vermerk vom Gericht", day or store.clock.today(), actor)
        return self.now(proceeding)

    def implement(self, proceeding, kind=None, actor="bernd", **remedy):
        store.implement_proceeding(proceeding["id"], "So setzen wir es um", actor, remedy=kind and {"kind": kind, **remedy})
        return self.now(proceeding)

    def deadline(self, proceeding, due=None, label="Klageerwiderung", actor="anna"):
        store.enter_deadline(proceeding["id"], label, due or NOW(20), "Verfügung, Seite 2", actor)
        return next(entry for entry in self.now(proceeding)["deadlines"] if entry["label"] == label)

    def states(self, proceeding):
        return [entry["state"] for entry in self.now(proceeding)["deadlines"]]


class ProceedingTests(Proceedings, HolderCase):
    begins_in = -200

    def setUp(self):
        super().setUp()
        self.accounts()
        self.item = self.object()

    def test_opening_assigns_a_lawyer_and_builds_a_reserve(self):
        first, second = self.open(self.item), self.open(self.item, "arbitration", "Schlichtungsstelle", reference="S 1/26")
        self.assertEqual([(entry["assignee"], entry["state"], entry["reserves"][-1]["amount"]) for entry in (first, second)],
                         [("bernd", "running", "3000.00"), ("dora", "running", "500.00")])
        self.assertRegex(first["number"], r"^VER-\d{4}-000001$")
        self.assertEqual(self.open(self.item, "supervision", "Aufsicht")["reserves"][-1]["amount"], "0.00")

    def test_opening_checks_input(self):
        self.open(self.item, reference="1 C 2/26")
        self.open(self.item, reference="1 C 3/26")
        for values in ({"reference": "1 C 2/26"}, {"kind": "x"}, {"body": " "}, {"body": "x" * 201}, {"received_on": NOW(1)}, {"received_on": "gestern"}):
            with self.subTest(values), self.assertRaises(ValueError):
                self.open(self.item, **values)
        with self.assertRaises(ValueError):
            store.open_proceeding("fehlt", "lawsuit", "Gericht", "Zahlung", NOW(), "anna")

    def test_without_a_lawyer_the_case_stays_visible_until_the_daily_job_finds_one(self):
        for name in ("bernd", "dora"):
            auth.disable_user(name)
        case = self.open(self.item)
        self.assertIsNone(case["assignee"])
        with self.assertRaisesRegex(ValueError, "zuständige"):
            self.result(case, "rejected")
        auth.enable_user("dora")
        self.assertEqual(daily.run_disputes()["failed"], 0)
        self.assertEqual(self.now(case)["assignee"], "dora")

    def test_only_the_responsible_lawyer_records_results(self):
        case = self.open(self.item)
        for actor in ("anna", "dora"):
            with self.assertRaisesRegex(ValueError, "zuständige"):
                self.result(case, "granted", actor)
        with self.assertRaises(ValueError):
            store.assign_proceeding(case["id"], "anna", "anna")
        with self.assertRaisesRegex(ValueError, "bereits"):
            store.assign_proceeding(case["id"], "bernd", "anna")
        store.assign_proceeding(case["id"], "dora", "anna")
        self.assertEqual(self.result(case, "granted", "dora")["state"], "decided")

    def test_notes_keep_their_day_and_change_the_reference(self):
        case = self.open(self.item)
        store.note_proceeding(case["id"], "hearing", "Saal 3", NOW(30), "anna")
        store.note_proceeding(case["id"], "reference", "7 C 9/26", NOW(), "anna")
        self.assertEqual(self.now(case)["reference"], "7 C 9/26")
        for topic, day in (("statement", NOW(1)), ("x", NOW())):
            with self.subTest(topic), self.assertRaises(ValueError):
                store.note_proceeding(case["id"], topic, "Text", day, "anna")

    def test_results_that_need_nothing_end_at_once_with_a_letter(self):
        for kind, outcome in (("lawsuit", "withdrawn"), ("lawsuit", "dismissed"), ("arbitration", "rejected"), ("supervision", "no_objection")):
            with self.subTest(kind=kind, outcome=outcome):
                case = self.result(self.open(self.item, kind, "Stelle"), outcome)
                self.assertEqual((case["state"], case["reserves"][-1]["amount"], case["bases"], case["results"]), ("ended", "0.00", {}, {}))
                self.assertIn(proceedings.TOLD[outcome], self.answer())
                self.assertIn(f"Verfahren: {proceedings.TOLD_KINDS[kind]}", self.answer())
                with self.assertRaisesRegex(ValueError, "beendet"):
                    self.result(case, outcome)

    def test_result_takes_effect_before_it_is_implemented(self):
        case = self.open(self.item)
        with self.assertRaises(ValueError):
            self.effect(case, "final")
        self.assertEqual(self.result(case, "granted")["state"], "decided")
        with self.assertRaisesRegex(ValueError, "wirksames"):
            self.implement(case)
        for basis in ("accepted", "binding", "declined", "x"):
            with self.subTest(basis), self.assertRaises(ValueError):
                self.effect(case, basis)
        self.assertEqual(self.effect(case, "final")["state"], "effective")
        self.assertEqual(self.implement(case)["state"], "ended")
        self.assertIn("So setzen wir es um", self.answer())
        self.assertNotIn("noch nicht rechtskräftig", self.answer())

    def test_a_result_can_be_replaced_until_it_takes_effect(self):
        case = self.open(self.item)
        self.result(case, "granted")
        self.assertEqual(self.result(case, "rejected")["outcome"], "rejected")
        with self.assertRaises(ValueError):
            self.effect(case, "provisional")
        self.assertEqual(self.effect(case, "final")["state"], "ended")
        self.assertEqual([entry["outcome"] for entry in self.now(case)["entries"] if entry["kind"] == "result"], ["granted", "rejected"])

    def test_arbitration_needs_acceptance_or_binding_force(self):
        for basis, state in (("accepted", "effective"), ("binding", "effective"), ("declined", "ended")):
            with self.subTest(basis):
                case = self.open(self.item, "arbitration", basis)
                self.result(case, "partly_granted", case["assignee"])
                self.assertEqual(self.effect(case, basis, case["assignee"])["state"], state)

    def test_objection_of_the_supervisor_can_be_implemented_directly(self):
        case = self.result(self.open(self.item, "supervision", "Aufsicht"), "objection")
        self.assertEqual((case["state"], case["can_implement"]), ("effective", True))
        self.assertEqual(self.implement(case)["state"], "ended")

    def test_provisional_judgment_and_appeal(self):
        case = self.open(self.item)
        self.result(case, "granted")
        self.effect(case, "provisional")
        self.assertEqual(self.implement(case)["state"], "provisional")
        self.assertIn("noch nicht rechtskräftig", self.answer())
        for party, actor in (("x", "bernd"), ("insurer", "anna")):
            with self.subTest(party), self.assertRaises(ValueError):
                store.appeal_proceeding(case["id"], party, "Landgericht", "Aufhebung", NOW(), actor)
        second = store.appeal_proceeding(case["id"], "insurer", "Landgericht", "Aufhebung", NOW(), "bernd")["proceedings"][-1]
        self.assertEqual((self.now(case)["state"], second["instance"], second["kind_label"], second["opened_by"], second["reversal"]),
                         ("ended", 2, "Klage des Kunden, 2. Instanz", "insurer", False))
        lawyer = second["assignee"]
        self.assertTrue(self.result(second, "rejected", lawyer)["reversal"])
        third = store.appeal_proceeding(second["id"], "customer", "Bundesgerichtshof", "Revision", NOW(), lawyer)["proceedings"][-1]
        lawyer = third["assignee"]
        self.assertFalse(self.result(third, "rejected", lawyer)["can_appeal"])
        with self.assertRaises(ValueError):
            store.appeal_proceeding(third["id"], "customer", "Gericht", "Noch einmal", NOW(), lawyer)

    def test_final_judgment_after_provisional_implementation_ends_it(self):
        case = self.open(self.item)
        self.result(case, "partly_granted")
        self.effect(case, "provisional")
        self.assertEqual(self.effect(case, "final")["state"], "effective")
        self.assertFalse(self.now(case)["can_appeal"])
        self.assertEqual(self.implement(case)["state"], "ended")
        other = self.open(self.item)
        self.result(other, "granted", other["assignee"])
        self.effect(other, "provisional", other["assignee"])
        self.implement(other, actor=other["assignee"])
        self.assertEqual(self.effect(other, "final", other["assignee"])["state"], "ended")

    def test_days_must_follow_each_other(self):
        case = self.open(self.item, received_on=NOW(-10))
        for day in (NOW(1), NOW(-11)):
            with self.subTest(day), self.assertRaises(ValueError):
                self.result(case, "granted", day=day)
        self.result(case, "granted", day=NOW(-5))
        for day in (NOW(1), NOW(-6)):
            with self.subTest(day), self.assertRaises(ValueError):
                self.effect(case, "final", day=day)

    def test_costs_reduce_the_reserve_and_may_follow_the_end(self):
        case = self.open(self.item)
        cost = lambda kind, amount, text="Rechnung 1", day=None: store.record_proceeding_cost(case["id"], kind, amount, day or NOW(), text, "anna")
        cost("court", "1200.50")
        self.assertEqual((self.now(case)["cost_total"], self.now(case)["reserves"][-1]["amount"]), ("1200.50", "1799.50"))
        for values in (("court", "1200.50"), ("x", "1"), ("court", "0"), ("court", "-5"), ("court", "1", " "), ("court", "1", "a", NOW(1))):
            with self.subTest(values), self.assertRaises(ValueError):
                cost(*values)
        cost("own_lawyer", "5000")
        self.assertEqual(self.now(case)["reserves"][-1]["amount"], "0.00")
        cost("reimbursement", "6000")
        self.assertEqual((self.now(case)["cost_total"], self.now(case)["reserves"][-1]["amount"]), ("200.50", "2799.50"))
        self.result(case, "withdrawn")
        cost("opponent", "10")
        self.assertEqual([entry["amount"] for entry in self.now(case)["reserves"]], ["3000.00", "1799.50", "0.00", "2799.50", "0.00"])

    def test_customer_sees_state_and_result_but_no_internals(self):
        case = self.open(self.item)
        self.deadline(case)
        store.note_proceeding(case["id"], "statement", "Geheime Strategie", NOW(), "anna")
        self.result(case, "granted")
        own = store.dispute_details(self.item["id"], customer_id=self.ada)
        self.assertEqual(set(own["proceedings"][0]), {"number", "kind_label", "body", "reference", "received_on", "state", "decided_on", "outcome_label"})
        self.assertEqual((own["in_proceeding"], own["proceedings"][0]["outcome_label"]), (True, "Sie haben recht"))
        disclosed = str(store.disclose(self.ada, "Anfrage", "tester"))
        self.assertIn("Tenor", disclosed)
        for text in ("Geheime Strategie", "Klageerwiderung", "bernd", "3000.00"):
            self.assertNotIn(text, str(own) + disclosed)


class DeadlineTests(Proceedings, HolderCase):
    begins_in = -200

    def setUp(self):
        super().setUp()
        self.accounts()
        self.item = self.object()
        self.case = self.open(self.item)

    def run_on(self, offset):
        with self.at(NOW(offset)):
            result = daily.run_disputes(NOW(offset))
        self.assertEqual(result["failed"], 0)

    def test_second_person_enters_the_same_day(self):
        found = self.deadline(self.case)
        self.assertTrue(found["alert"])
        with self.assertRaisesRegex(ValueError, "zweite Person"):
            store.confirm_deadline(found["id"], NOW(20), "anna")
        with self.assertRaisesRegex(ValueError, "stimmt nicht"):
            store.confirm_deadline(found["id"], NOW(21), "carla")
        with self.assertRaisesRegex(ValueError, "nicht bestätigt"):
            store.complete_deadline(found["id"], "Eingereicht", NOW(), "carla")
        store.confirm_deadline(found["id"], NOW(20), "carla")
        self.assertEqual((self.states(self.case), self.now(self.case)["deadlines"][0]["alert"]), (["confirmed"], False))
        with self.assertRaisesRegex(ValueError, "bestätigt"):
            store.confirm_deadline(found["id"], NOW(20), "dora")

    def test_completion_needs_evidence_and_no_proceeding_ends_before(self):
        found = self.deadline(self.case)
        with self.assertRaisesRegex(ValueError, "bereits"):
            self.deadline(self.case)
        with self.assertRaisesRegex(ValueError, "Klageerwiderung"):
            self.result(self.case, "withdrawn")
        store.confirm_deadline(found["id"], NOW(20), "carla")
        for content, day in ((" ", NOW()), ("Eingereicht", NOW(1))):
            with self.subTest(day), self.assertRaises(ValueError):
                store.complete_deadline(found["id"], content, day, "anna")
        store.complete_deadline(found["id"], "Sendebericht", NOW(), "anna")
        wrong = self.deadline(self.case, NOW(5), "Falsch")
        store.cancel_deadline(wrong["id"], "Zahlendreher", "anna")
        self.assertEqual(sorted(self.states(self.case)), ["cancelled", "completed"])
        self.assertEqual(self.result(self.case, "withdrawn")["state"], "ended")
        with self.assertRaisesRegex(ValueError, "beendet"):
            self.deadline(self.case, label="Zu spät")

    def test_reminders_once_per_step_and_a_missed_day_stays(self):
        found = self.deadline(self.case, NOW(10))
        store.confirm_deadline(found["id"], NOW(10), "carla")
        for offset in (0, 0, 1, 3, 4, 7, 9, 10, 11, 12):
            self.run_on(offset)
        entries = self.now(self.case)["deadlines"][0]["entries"]
        self.assertEqual([(entry["kind"], entry["days"]) for entry in entries[1:]],
                         [("reminder", 14), ("reminder", 7), ("reminder", 3), ("reminder", 1), ("reminder", 0), ("missed", None)])
        with self.assertRaisesRegex(ValueError, "versäumt"):
            store.cancel_deadline(found["id"], "Weg damit", "anna")
        with self.at(NOW(13)):
            [listed] = store.list_disputes()["open"]
            self.assertEqual([(entry["state"], entry["overdue"]) for entry in listed["deadline_alerts"]], [("missed", True)])
            store.complete_deadline(found["id"], "Wiedereinsetzung beantragt", NOW(13), "anna")
        self.assertEqual([(entry["state"], entry["late"]) for entry in self.now(self.case)["deadlines"]], [("completed", True)])

    def test_unconfirmed_and_near_deadlines_lead_the_work_list(self):
        other = self.open(self.object(next(item["id"] for item in store.disputable_decisions(self.ada)["decisions"])))
        order = lambda: [entry["id"] for entry in store.list_disputes()["open"]]
        self.assertEqual(order(), [self.item["id"], other["dispute_id"]])
        self.deadline(other, NOW(60))
        self.assertEqual(order(), [other["dispute_id"], self.item["id"]])
        listed = store.list_disputes()["open"][0]
        self.assertEqual((listed["deadline_alerts"][0]["state"], listed["in_proceeding"]), ("unconfirmed", True))

    def test_database_enforces_the_rules(self):
        found = self.deadline(self.case)
        case, times = self.case["id"], "'x', 'anna', '9', '9'"
        entry = "INSERT INTO proceeding_deadline_entries (deadline_id, kind, content, occurred_on, ruleset, recorded_by, recorded_at, effective_at) VALUES (?, ?, ?, ?, 'x', ?, '9', '9')"
        step = "INSERT INTO proceeding_entries (proceeding_id, kind, content, outcome, basis, occurred_on, ends, ruleset, recorded_by, recorded_at, effective_at) VALUES (?, ?, 'x', ?, ?, ?, ?, 'x', ?, '9', '9')"
        for sql, params, message in (
                (entry, (found["id"], "confirmation", None, None, "anna"), "second person"), (entry, (found["id"], "completion", "x", "9", "carla"), "not possible"),
                (step, (case, "result", "withdrawn", None, "9", 1, "bernd"), "pending deadlines"), (step, (case, "result", "granted", None, "9", 0, "anna"), "responsible"),
                (step, (case, "effect", None, "final", "9", 0, "bernd"), "not effective"), (step, (case, "implementation", None, None, None, 0, "bernd"), "not effective"),
                ("UPDATE proceeding_deadlines SET due_on = '9'", (), "final"), ("DELETE FROM proceeding_deadlines", (), "final"),
                ("UPDATE proceedings SET kind = 'supervision'", (), "final"), ("UPDATE proceeding_reserves SET amount = '1'", (), "final"),
                (f"INSERT INTO proceeding_costs (proceeding_id, kind, amount, currency, incurred_on, description, recorded_by, recorded_at, effective_at) VALUES (?, 'court', '0', 'EUR', '9', {times})", (case,), "CHECK")):
            with self.subTest(sql=sql[:60], params=params), self.assertRaisesRegex(sqlite3.IntegrityError, message):
                self.execute(sql, *params)
        store.cancel_deadline(found["id"], "Überholt", "anna")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "closed"):
            self.execute(entry, found["id"], "reminder", None, None, "x")
        self.result(self.case, "withdrawn")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "has ended"):
            self.execute(step, case, "result", "granted", None, "9", 0, "bernd")

    def test_one_broken_case_does_not_hide_other_deadlines(self):
        other = self.open(self.item, "arbitration", "Stelle")
        self.deadline(other, NOW(1))
        real = proceeding_store._supervise_one

        def broken(db, proceeding_id, day):
            if proceeding_id == self.case["id"]:
                raise KeyError("x")
            return real(db, proceeding_id, day)
        with patch.object(proceeding_store, "_supervise_one", broken), patch("builtins.print"):
            self.assertEqual(daily.run_disputes()["failed"], 1)
        self.assertEqual([entry["kind"] for entry in self.now(other)["deadlines"][0]["entries"]], ["reminder"])


class ClaimTests(Proceedings, DecisionCase):
    def setUp(self):
        super().setUp()
        self.accounts()
        self.claim = self.reviewed()
        DecisionCase.decide(self, self.claim, self.entry(self.claim, 1, "rejected", None, "Kein Nachweis"))
        self.item = self.object(self.keys("claim_decision")[0])
        self.settle(self.item, "rejected")
        self.case = self.open(self.item)
        self.result(self.case, "granted")
        self.effect(self.case, "final")

    def test_judgment_replaces_the_decision_and_payment_needs_a_second_person(self):
        with self.assertRaisesRegex(ValueError, "wählen"):
            self.implement(self.case)
        self.assertEqual(self.implement(self.case, "claim_decision", outcome="full", amount="80.50")["state"], "ended")
        full = store.claim_details(self.claim["id"])
        self.assertEqual((full["items"][0]["decision"]["amount"], full["items"][0]["paid"]), ("80.50", "0.00"))
        self.assertIn("jetzt 80.50 EUR", self.answer())

    def test_judgment_without_a_matching_remedy_needs_an_explicit_choice(self):
        self.assertEqual(self.implement(self.case, "none")["state"], "ended")
        self.assertIsNone(self.now(self.case)["entries"][-1]["remedy"])
        self.assertEqual(len(store.claim_details(self.claim["id"])["decisions"]), 1)

    def test_failed_consequence_leaves_nothing(self):
        letters = self.dispute_letters()
        with self.assertRaises(ValueError):
            self.implement(self.case, "claim_decision", outcome="rejected", amount="")
        self.assertEqual((self.now(self.case)["state"], self.dispute_letters()), ("effective", letters))
        self.assertEqual(len(store.claim_details(self.claim["id"])["decisions"]), 1)


class ProtectionTests(Proceedings, InsurerCase):
    def setUp(self):
        super().setUp()
        self.accounts()

    def test_running_proceeding_stops_dunning_until_it_ends(self):
        with self.on(0):
            item = self.object(self.keys("invoice")[0])
            self.settle(item, "rejected")
            case = self.open(item)
        self.assertEqual(dun(self.day(1), self.day(30)), [0, 0])
        with self.on(31):
            self.assertEqual([entry["id"] for entry in store.list_disputes()["in_proceeding"]], [item["id"]])
            self.result(case, "withdrawn")
            self.assertIn(WAYS, self.answer())
            self.assertEqual(store.list_disputes()["in_proceeding"], [])
        self.assertEqual(dun(self.day(32)), [1])

    def test_end_of_one_of_two_keeps_the_protection(self):
        with self.on(0):
            item = self.object(self.keys("invoice")[0])
            self.settle(item, "rejected")
            first, _ = self.open(item), self.open(item, "arbitration", "Stelle")
            self.result(first, "withdrawn")
            self.assertNotIn(WAYS, self.answer())
        self.assertEqual(dun(self.day(1)), [0])

    def test_proceeding_prevents_termination_and_restarts_the_statutory_period(self):
        self.default()
        with self.on(39):
            item = self.object(self.keys("invoice")[0])
            self.settle(item, "rejected")
            case = self.open(item)
        self.assertEqual(self.propose(45), 0)
        with self.on(50):
            self.result(case, "withdrawn")
        self.assertEqual((self.propose(51), self.propose(80)), (0, 1))

    def test_judgment_takes_the_cancellation_back(self):
        self.default()
        with self.on(40):
            reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "anna")
            item = self.object(self.keys("insurer_cancellation")[0])
            case = self.open(item)
            self.result(case, "granted")
            self.effect(case, "provisional")
            self.implement(case, "withdraw_cancellation")
            self.assertEqual(store.policy_at(self.pid, self.day(47))["status"], "active")


class PrivacyTests(Proceedings, HolderCase):
    begins_in = -200

    def erase(self, day):
        with self.at(day):
            return erasure.approve(erasure.preview("admin")["run_id"], "admin")

    def test_proceeding_blocks_erasure_and_later_everything_is_erased(self):
        self.accounts()
        item = self.object()
        store.cancel(self.pid, self.day(365), reason="customer_request")
        case = self.open(item, body="Gericht Geheim", reference="Geheim 1")
        store.note_proceeding(case["id"], "other", "Geheim 2", NOW(), "anna")
        store.record_proceeding_cost(case["id"], "court", "5", NOW(), "Geheim 3", "anna")
        store.cancel_deadline(self.deadline(case, label="Geheim 4")["id"], "Geheim 5", "anna")
        self.settle(item, "rejected")
        far = f"{today().year + 12}-02-01"
        dump = lambda: str([self.rows(f"SELECT * FROM {table}") for table in
                            ("proceedings", "proceeding_entries", "proceeding_deadlines", "proceeding_deadline_entries", "proceeding_costs")])
        with patch.object(retention, "_account", lambda *_: (0, 0)):
            self.erase(far)
            self.assertIn("Geheim 1", dump())
            self.result(case, "withdrawn")
            self.assertEqual(self.erase(far)["failed"], 0)
        self.assertNotIn("Geheim", dump())
        self.assertNotIn("Geheim", str(self.rows("SELECT content FROM documents")))
        self.assertIn(inventory.ERASED, dump())
        with self.assertRaisesRegex(ValueError, "gelöscht"):
            self.open(item)


class RouteTests(Proceedings, HolderCase):
    begins_in = -200

    def test_whole_case_through_the_interface(self):
        self.accounts()
        item = self.object()
        staff = lambda name: {"username": name, "roles": ["internal"], "customer_id": None}

        def post(path, body, name="bernd", status=200):
            answer = request("/api/internal/" + path, body, staff(name))
            self.assertEqual(answer.status, status, answer.json())
            return answer.json().get("dispute")
        case = post(f"disputes/{item['id']}/proceedings", {"kind": "lawsuit", "body": "Amtsgericht", "subject": "Zahlung", "received_on": NOW()})["proceedings"][0]
        base = f"proceedings/{case['id']}"
        post(f"{base}/notes", {"topic": "mandate", "content": "Kanzlei", "occurred_on": NOW()})
        post(f"{base}/assignment", {"assignee": "dora"})
        post(f"{base}/costs", {"kind": "court", "amount": "10", "incurred_on": NOW(), "description": "Vorschuss"})
        for number, action in enumerate(("completion", "cancellation")):
            found = post(f"{base}/deadlines", {"label": f"Frist {number}", "due_on": NOW(9), "source": "Verfügung"})["proceedings"][0]["deadlines"][-1]
            post(f"proceeding-deadlines/{found['id']}/confirmation", {"due_on": NOW(9)}, "anna")
            post(f"proceeding-deadlines/{found['id']}/{action}", {"content": "Beleg", **({"completed_on": NOW()} if action == "completion" else {})})
        post(f"{base}/result", {"outcome": "granted", "content": "Tenor", "decided_on": NOW()}, "dora")
        post(f"{base}/effect", {"basis": "provisional", "content": "Tenor Nr. 3", "occurred_on": NOW()}, "dora")
        post(f"{base}/implementation", {"content": "Erledigt"}, "dora")
        shown = post(f"{base}/appeal", {"party": "insurer", "body": "Landgericht", "subject": "Berufung", "received_on": NOW()}, "dora")
        self.assertEqual([entry["state"] for entry in shown["proceedings"]], ["ended", "running"])
        post(f"{base}/notes", {"topic": "mandate"}, status=400)
        post("proceedings/fehlt/assignment", {"assignee": "dora"}, status=404)
        for key in ("0", "x", "9" * 20):
            post(f"proceeding-deadlines/{key}/confirmation", {"due_on": NOW()}, status=404)
        self.assertEqual(request(f"/api/internal/{base}/notes", {}, USERS["technical"]).status, 403)


if __name__ == "__main__":
    unittest.main()
