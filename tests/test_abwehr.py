"""Abwehr einer Klage gegen den Kunden: Aufnahme, Trennung der Zuständigkeit, Umsetzung, Freistellung, Kündigungsrecht und Datenschutz."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from api_client import request
from business_time import today
from test_schadenentscheidung import DecisionCase
from test_verfahren import NOW, Proceedings
from backend.auth import service as auth
from backend.database import applications as store
from backend.database.migrations import runner, v039_defences
from backend.jobs import daily, erasure
from backend.modules.claims import decisions
from backend.modules.customers.privacy import inventory, retention
from backend.modules.disputes import proceedings

VICTIM = "Vera Beispielfrau"


class DefenceCase(Proceedings, DecisionCase):
    """Zuständig ist nach Regel ``bernd``, die zweite Person mit der Rolle ``legal`` ist ``dora``."""
    decide = DecisionCase.decide

    def setUp(self):
        super().setUp()
        self.accounts()
        # Diese Tests prüfen die Umsetzung durch eine Person. Die Urteilsregel prüft tests/test_folgearbeiten.py.
        held = patch("backend.database.proceeding_store.JUDGMENT_RULESET", "nicht-freigegeben")
        held.start()
        self.addCleanup(held.stop)

    def sue(self, claim, *positions, actor="anna", **values):
        values = {"body": "Amtsgericht Musterstadt", "subject": "Schadensersatz", "received_on": NOW(), "claimant": VICTIM, **values}
        found = store.open_defence(claim["id"], positions=list(positions) or [1], actor=actor, **values)
        return found["proceedings"][-1]

    def file(self, claim):
        return store.claim_details(claim["id"])

    def decided(self, case, outcome, amount=None, basis="final", actor=None):
        actor = actor or case["assignee"]
        store.record_proceeding_result(case["id"], outcome, "Tenor", NOW(), actor, amount=amount)
        return self.effect(case, basis, actor)

    def carry_out(self, case, amounts, actor=None):
        store.implement_proceeding(case["id"], "So setzen wir es um", actor or case["assignee"], amounts=amounts)
        return self.now(case)

    def last(self):
        letter = self.letters()[-1]
        return letter["title"] + "\n" + letter["content"]


class JudgmentTests(unittest.TestCase):
    """Verteilung eines festgestellten Betrags auf die Teilschäden."""
    def item(self, position, limit="1000", coverage="a", outcome="insured", decision=None):
        return {"id": position * 10, "position": position, "assessment_id": position, "coverage_id": coverage, "coverage_limit": limit, "outcome": outcome,
                "decision": decision and {"outcome": "partial", "amount": decision}}

    def plan(self, items, amounts, due, linked=None, **options):
        found = decisions.for_judgment(items, linked or {item["id"] for item in items}, amounts, due, "Urteil", **options)
        return [(entry.position, entry.outcome, entry.amount) for entry in found]

    def test_benefits_match_the_awarded_amount(self):
        items = [self.item(1), self.item(2, coverage="b")]
        self.assertEqual(self.plan(items, {"1": "300", "2": "0"}, "300.00"), [(1, "full", "300.00"), (2, "rejected", None)])
        self.assertEqual(self.plan(items, {"1": "100", "2": "200"}, "300.00", partial=True), [(1, "partial", "100.00"), (2, "partial", "200.00")])
        for amounts in ({"1": "299", "2": "0"}, {"1": "301", "2": "0"}, {"1": "300"}, {"1": "300", "2": "0", "3": "0"}, None, {"1": "-1", "2": "0"}, {"1": 300, "2": "0"}):
            with self.subTest(amounts), self.assertRaises(ValueError):
                self.plan(items, amounts, "300.00")

    def test_less_is_allowed_only_at_the_limit_including_other_items(self):
        items = [self.item(1), self.item(2, decision="400.00")]
        self.assertEqual(self.plan(items, {"1": "600"}, "900.00", {10}), [(1, "partial", "600.00")])
        with self.assertRaisesRegex(ValueError, "Leistungsgrenze"):
            self.plan(items, {"1": "599"}, "900.00", {10})
        with self.assertRaisesRegex(ValueError, "Leistungsgrenze"):
            self.plan([self.item(1, limit=None)], {"1": "600"}, "900.00")

    def test_existing_decisions_and_missing_cover_need_nothing(self):
        self.assertEqual(self.plan([self.item(1, decision="300.00")], {"1": "300"}, "300.00"), [])
        self.assertEqual(self.plan([self.item(1, outcome="not_insured")], None, "300.00"), [])
        self.assertEqual(self.plan([self.item(1)], {"1": ""}, None), [(1, "rejected", None)])

    def test_every_result_has_a_customer_text_and_a_way_to_end(self):
        for outcome in proceedings.RESULTS["defence"]:
            with self.subTest(outcome):
                self.assertTrue(proceedings.told("defence", outcome))
                self.assertEqual(bool(proceedings.bases("defence", outcome)), not proceedings.ends_at_once("defence", outcome))
        self.assertLessEqual(set(proceedings.PAYING), set(proceedings.RESULTS["defence"]))
        with self.assertRaises(ValueError):
            proceedings.ProceedingRules("v", proceedings.RULES.reserves, (1,), 7, 3, 15)


class OpeningTests(DefenceCase):
    def test_opening_assigns_reserves_and_informs_the_customer(self):
        claim = self.reviewed("property_damage", "personal_injury")
        case = self.sue(claim, 2, reference="4 C 7/26", claimed_amount="900")
        self.assertEqual((case["assignee"], case["state"], case["kind_label"], case["positions"], case["reserves"][-1]["amount"], case["claimed_amount"]),
                         ("bernd", "running", "Klage gegen den Kunden, 1. Instanz", [2], "3000.00", "900.00"))
        letter = self.last()
        for text in ("Wir übernehmen Ihre Verteidigung", claim["number"], "Klage gegen Sie, 1. Instanz, Amtsgericht Musterstadt, Aktenzeichen 4 C 7/26", "Nr. 2", "Kosten der Verteidigung"):
            self.assertIn(text, letter)
        for text in (VICTIM, "bernd", "Leistungsgrenze von"):
            self.assertNotIn(text, letter)

    def test_demand_above_the_limit_is_pointed_out(self):
        self.sue(self.reviewed(), claimed_amount="10000001")
        self.assertIn("Gefordert werden 10000001.00 EUR", self.last())
        self.assertIn("Leistungsgrenze von 10000000 EUR", self.last())

    def test_opening_checks_input_and_cover(self):
        claim = self.reviewed("property_damage", "key_loss")
        with self.assertRaisesRegex(ValueError, "kein Versicherungsschutz"):
            self.sue(claim, 1, 2)
        self.sue(claim, reference="1 C 1/26")
        letters = len(self.letters())
        for values in ({"reference": "1 C 1/26"}, {"body": " "}, {"claimant": None}, {"received_on": NOW(1)}, {"received_on": self.day(99)}, {"claimed_amount": "0"},
                       {"claimed_amount": "viel"}, {"subject": ""}):
            with self.subTest(values), self.assertRaises(ValueError):
                self.sue(claim, **values)
        for positions in ([], [3], [1, 1], ["1"], "1", [True]):
            with self.subTest(positions), self.assertRaises(ValueError):
                store.open_defence(claim["id"], "Gericht", "Zahlung", NOW(), VICTIM, positions, "anna")
        self.assertEqual(len(self.letters()), letters)
        with self.assertRaises(ValueError):
            self.open(self.object(), "defence")

    def test_claim_stays_open_with_a_reserve_while_the_lawsuit_runs(self):
        claim = self.reviewed()
        self.assertEqual(self.decide(claim, self.entry(claim, 1, "rejected", None))["status"], "closed")
        case = self.sue(claim)
        shown = self.file(claim)
        self.assertEqual((shown["status"], shown["in_defence"], shown["items"][0]["reserve"]["amount"], shown["items"][0]["reserve"]["basis"]), ("decided", True, "1500.00", "estimate"))
        self.assertEqual(self.decided(case, "repelled")["state"], "ended")
        shown = self.file(claim)
        self.assertEqual((shown["status"], shown["in_defence"], shown["items"][0]["reserve"]["amount"], shown["items"][0]["reserve"]["basis"]), ("closed", False, "0.00", "no_benefit"))
        self.assertIn("weist den Anspruch gegen Sie ab", self.last())

    def test_restricted_processing_does_not_prevent_the_defence(self):
        claim = self.reviewed()
        store.cancel(self.pid, self.day(365), reason="customer_request")
        with self.at(self.day(400)):
            store.place_measure(self.ada, "restriction", "Richtigkeit bestritten", "tester")
            with self.assertRaises(ValueError):
                store.add_claim_note(claim["id"], "Notiz", "anna")
            self.assertEqual(self.sue(claim, received_on=self.day(400))["state"], "running")


class SeparationTests(DefenceCase):
    def test_nobody_acts_for_and_against_the_customer_in_the_same_claim(self):
        claim = self.reviewed()
        self.decide(claim, self.entry(claim, 1, "rejected", None))
        dispute = self.object(self.keys("claim_decision")[0])
        against = self.open(dispute)
        self.assertEqual(against["assignee"], "bernd")
        case = self.sue(claim)
        self.assertEqual(case["assignee"], "dora")
        self.assertNotIn("bernd", self.file(claim)["proceeding_staff"])
        self.assertNotIn("dora", self.staff(dispute)["proceeding_staff"])
        self.assertNotIn("dora", self.staff(dispute)["staff"])
        with self.assertRaisesRegex(ValueError, "Gegenseite"):
            store.assign_proceeding(case["id"], "bernd", "anna")
        with self.assertRaisesRegex(ValueError, "Gegenseite"):
            store.assign_proceeding(against["id"], "dora", "anna")
        with self.assertRaises(ValueError):
            store.assign_dispute(dispute["id"], "dora", "anna")

    def test_without_an_uninvolved_lawyer_the_case_stays_visibly_open(self):
        auth.disable_user("dora")
        claim = self.reviewed()
        self.decide(claim, self.entry(claim, 1, "rejected", None))
        self.open(self.object(self.keys("claim_decision")[0]))
        case = self.sue(claim)
        self.assertIsNone(case["assignee"])
        [listed] = store.list_claims()["defences"]
        self.assertEqual((listed["number"], listed["assignee"]), (case["number"], None))
        auth.enable_user("dora")
        self.assertEqual(daily.run_disputes()["failed"], 0)
        self.assertEqual(self.now(case)["assignee"], "dora")

    def test_other_claims_are_no_conflict(self):
        first = self.reviewed()
        self.decide(first, self.entry(first, 1, "rejected", None))
        self.open(self.object(self.keys("claim_decision")[0]))
        store.record_proceeding_result(self.sue(first)["id"], "withdrawn", "x", NOW(), "dora")
        self.assertEqual(set(self.file(self.reviewed(day=120))["proceeding_staff"]), {"bernd", "dora"})


class ResultTests(DefenceCase):
    def test_judgment_becomes_a_decision_and_payment_needs_a_second_person(self):
        claim = self.reviewed("property_damage", "property_damage", claimant=VICTIM)
        case = self.decided(self.sue(claim, 1, 2), "partly_upheld", "700")
        self.assertEqual((case["state"], case["indemnify_by"]), ("effective", NOW(14)))
        [listed] = store.list_claims()["defences"]
        self.assertEqual([(entry["label"], entry["due_on"]) for entry in listed["deadline_alerts"]], [("Freistellung", NOW(14))])
        for amounts in (None, {"1": "700"}, {"1": "600", "2": "0"}):
            with self.subTest(amounts), self.assertRaises(ValueError):
                self.carry_out(case, amounts)
        self.assertEqual(self.carry_out(case, {"1": "500", "2": "200"})["state"], "ended")
        shown = self.file(claim)
        self.assertEqual([(item["decision"]["outcome"], item["decision"]["amount"], item["paid"]) for item in shown["items"]],
                         [("partial", "500.00", "0.00"), ("partial", "200.00", "0.00")])
        self.assertIn("Teilschaden Nr. 1 leisten wir insgesamt 500.00 EUR an die geschädigte Person", self.last())
        self.assertNotIn(VICTIM, str([letter["content"] for letter in self.letters()]))
        self.assertEqual(len(shown["deadline_alerts"]), 1)  # Bis zur Zahlung bleibt die Freistellung sichtbar.
        for item in shown["items"]:
            proposed = store.propose_claim_payment(claim["id"], item["position"], item["decision_id"], "claimant", "bernd", recipient_name=VICTIM)
            [payment] = proposed["items"][item["position"] - 1]["payments"]
            with self.assertRaisesRegex(ValueError, "entschieden"):
                store.approve_claim_payment(claim["id"], str(payment["id"]), "bernd")
            store.approve_claim_payment(claim["id"], str(payment["id"]), "dora")
        self.assertEqual((self.file(claim)["status"], self.file(claim)["deadline_alerts"], store.list_claims()["defences"]), ("closed", [], []))

    def test_paying_results_need_an_amount_and_others_have_none(self):
        case = self.sue(self.reviewed())
        for outcome, amount in (("upheld", None), ("acknowledged", ""), ("upheld", "0"), ("repelled", "5"), ("withdrawn", "5"), ("granted", None)):
            with self.subTest(outcome), self.assertRaises(ValueError):
                store.record_proceeding_result(case["id"], outcome, "Tenor", NOW(), "bernd", amount=amount)
        with self.assertRaises(ValueError):
            store.record_proceeding_result(self.open(self.object())["id"], "granted", "Tenor", NOW(), "dora", amount="5")

    def test_settlement_without_payment_closes_the_item(self):
        claim = self.reviewed()
        case = self.decided(self.sue(claim), "settled", basis="accepted")
        self.assertIsNone(case["indemnify_by"])
        self.carry_out(case, {"1": "0"})
        self.assertEqual((self.file(claim)["status"], self.file(claim)["items"][0]["decision"]["outcome"]), ("closed", "rejected"))

    def test_existing_decision_is_kept(self):
        claim = self.decide(self.reviewed())
        case = self.decided(self.sue(claim), "acknowledged", "80.50", "accepted")
        self.assertEqual(self.carry_out(case, {"1": "80.5"})["state"], "ended")
        self.assertEqual((len(self.file(claim)["decisions"]), self.now(case)["entries"][-1]["remedy"]), (1, None))

    def test_failed_implementation_leaves_nothing(self):
        claim = self.reviewed()
        case, letters = self.decided(self.sue(claim), "upheld", "100"), len(self.letters())
        with self.assertRaises(ValueError):
            store.implement_proceeding(case["id"], "Text", "bernd", remedy={"kind": "none"})
        with patch("backend.database.defence_store.documents.create_defence_result", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.carry_out(case, {"1": "100"})
        self.assertEqual((self.now(case)["state"], len(self.letters()), self.file(claim)["decisions"]), ("effective", letters, []))

    def test_provisional_judgment_appeal_and_changed_amount(self):
        claim = self.reviewed()
        case = self.decided(self.sue(claim, claimed_amount="500"), "upheld", "500", "provisional")
        self.assertEqual(self.carry_out(case, {"1": "500"})["state"], "provisional")
        self.assertIn("noch nicht rechtskräftig", self.last())
        with self.assertRaises(ValueError):
            store.appeal_proceeding(case["id"], "insurer", "Landgericht", "Berufung", NOW(), "bernd")
        second = store.appeal_proceeding(case["id"], "customer", "Landgericht", "Berufung", NOW(), "bernd")["proceedings"][-1]
        self.assertEqual((second["instance"], second["positions"], second["claimant"], second["claimed_amount"], second["kind_label"]),
                         (2, [1], VICTIM, "500.00", "Klage gegen den Kunden, 2. Instanz"))
        self.assertTrue(self.file(claim)["in_defence"])
        lower = self.decided(second, "partly_upheld", "300")
        self.assertFalse(lower["reversal"])
        self.assertEqual(self.carry_out(lower, {"1": "300"})["state"], "ended")
        self.assertEqual(self.file(claim)["items"][0]["decision"]["amount"], "300.00")

    def test_repelled_claim_after_a_provisional_payment_points_to_the_balance(self):
        claim = self.reviewed()
        case = self.decided(self.sue(claim), "upheld", "500", "provisional")
        self.carry_out(case, {"1": "500"})
        second = store.appeal_proceeding(case["id"], "customer", "Landgericht", "Berufung", NOW(), "bernd")["proceedings"][-1]
        self.assertTrue(self.decided(second, "repelled")["reversal"])

    def test_lost_cover_allows_ending_without_benefit(self):
        claim = self.reviewed()
        case = self.decided(self.sue(claim), "upheld", "500")
        self.assign(claim, kinds={"1": "key_loss"})
        self.assertEqual(self.carry_out(case, None)["state"], "ended")
        self.assertIsNone(self.file(claim)["items"][0]["decision"])


class ViewTests(DefenceCase):
    def test_customer_sees_the_lawsuit_but_no_internals(self):
        claim = self.reviewed()
        case = self.sue(claim, subject=f"Klage der {VICTIM}")
        self.deadline(case)
        store.record_proceeding_result(case["id"], "upheld", f"{VICTIM} erhält 500 EUR", NOW(), "bernd", amount="500")
        own = store.claim_details(claim["id"], customer_id=self.ada)
        self.assertEqual(set(own["proceedings"][0]), {"number", "kind_label", "body", "reference", "received_on", "state", "decided_on", "outcome_label"})
        self.assertEqual((own["in_defence"], own["proceedings"][0]["outcome_label"]), (True, "Das Gericht gibt der Gegenseite recht"))
        self.assertFalse({"proceeding_staff", "deadline_alerts", "proceeding_labels"} & set(own))
        disclosed = str(store.disclose(self.ada, "Anfrage", "tester"))
        self.assertIn("Amtsgericht Musterstadt", disclosed)
        for text in (VICTIM, "Klageerwiderung", "bernd", "3000.00"):
            self.assertNotIn(text, str(own) + disclosed)

    def test_deadlines_appear_in_claim_and_work_list(self):
        claim = self.reviewed()
        self.deadline(self.sue(claim), NOW(5))
        self.assertEqual([entry["state"] for entry in self.file(claim)["deadline_alerts"]], ["unconfirmed"])
        self.assertEqual([entry["claim_id"] for entry in store.list_claims()["defences"]], [claim["id"]])

    def test_whole_case_through_the_interface(self):
        claim = self.reviewed()

        def post(path, body, name="bernd", status=200):
            answer = request("/api/internal/" + path, body, {"username": name, "roles": ["internal"], "customer_id": None})
            self.assertEqual(answer.status, status, answer.json())
            return answer.json().get("claim")
        opening = {"body": "Amtsgericht", "subject": "Zahlung", "received_on": NOW(), "claimant": VICTIM, "positions": [1]}
        case = post(f"claims/{claim['id']}/proceedings", opening)["proceedings"][0]
        post(f"claims/{claim['id']}/proceedings", {**opening, "extra": 1}, status=400)
        post("claims/fehlt/proceedings", opening, status=404)
        base = f"proceedings/{case['id']}"
        found = post(f"{base}/deadlines", {"label": "Frist", "due_on": NOW(9), "source": "Verfügung"})["proceedings"][0]["deadlines"][0]
        post(f"proceeding-deadlines/{found['id']}/confirmation", {"due_on": NOW(9)}, "anna")
        post(f"proceeding-deadlines/{found['id']}/completion", {"content": "Beleg", "completed_on": NOW()})
        post(f"{base}/result", {"outcome": "upheld", "content": "Tenor", "decided_on": NOW(), "amount": "100"})
        post(f"{base}/effect", {"basis": "final", "content": "Vermerk", "occurred_on": NOW()})
        self.assertEqual(post(f"{base}/implementation", {"content": "Erledigt", "amounts": {"1": "100"}})["proceedings"][0]["state"], "ended")


class TerminationTests(DefenceCase):
    def right(self, day):
        with self.at(day):
            return next(policy for policy in store.list_policies() if policy["id"] == self.pid)["claim_termination"]

    def test_right_lasts_during_the_lawsuit_and_a_month_after_its_end(self):
        claim = self.reviewed()
        self.assertIsNone(self.right(NOW()))
        case = self.sue(claim)
        self.assertEqual(self.right(NOW(20))["decided_on"], NOW(20))
        with self.at(NOW(20)):
            store.record_proceeding_result(case["id"], "repelled", "Tenor", NOW(20), "bernd")
            store.record_proceeding_effect(case["id"], "final", "Vermerk", NOW(20), "bernd")
        self.assertEqual(self.right(NOW(40))["decided_on"], NOW(20))
        self.assertIsNone(self.right(NOW(70)))
        with self.at(NOW(21)):
            store.cancel_after_claim(self.pid, NOW(22), customer_id=self.ada, actor="kunde")
        self.assertEqual(store.policy_at(self.pid, NOW(23), "2200-01-01T00:00:00+00:00")["status"], "cancelled")


class PrivacyTests(DefenceCase):
    def test_lawsuit_blocks_erasure_and_later_everything_is_erased(self):
        claim = self.reviewed()
        self.decide(claim, self.entry(claim, 1, "rejected", None))
        case = self.sue(claim, body="Gericht Geheim", claimant="Geheim Person", subject="Geheim 1", reference="Geheim 2")
        store.cancel(self.pid, self.day(365), reason="customer_request")
        far = f"{today().year + 12}-02-01"
        dump = lambda: str([self.rows(f"SELECT * FROM {table}") for table in ("proceedings", "proceeding_entries")])

        def erase():
            with self.at(far):
                return erasure.approve(erasure.preview("admin")["run_id"], "admin")
        with patch.object(retention, "_account", lambda *_: (0, 0)):
            erase()
            self.assertIn("Geheim Person", dump())
            store.record_proceeding_result(case["id"], "withdrawn", "Geheim 3", NOW(), "bernd")
            self.assertEqual(erase()["failed"], 0)
        self.assertNotIn("Geheim", dump() + str(self.rows("SELECT content FROM documents")))
        self.assertIn(inventory.ERASED, dump())
        with self.assertRaisesRegex(ValueError, "gelöscht"):
            self.sue(claim)


class SchemaTests(DefenceCase):
    def test_database_enforces_the_owner_and_the_items(self):
        claim, other = self.reviewed(), self.reviewed(day=120)
        case = self.sue(claim)
        opening = """INSERT INTO proceedings (id, number, dispute_id, claim_id, claimant, claimed_amount, kind, instance, opened_by, body, subject, received_on, ruleset, recorded_by, recorded_at, effective_at)
            VALUES ('x', 'x', ?, ?, ?, ?, ?, 1, 'claimant', 'x', 'x', '1', 'x', 'x', '9', '9')"""
        link = "INSERT INTO proceeding_claim_items (proceeding_id, item_id, recorded_by, recorded_at, effective_at) VALUES (?, ?, 'x', '9', '9')"
        result = """INSERT INTO proceeding_entries (proceeding_id, kind, content, outcome, amount, occurred_on, ends, ruleset, recorded_by, recorded_at, effective_at)
            VALUES (?, 'result', 'x', 'upheld', NULL, '9', 0, 'x', 'bernd', '9', '9')"""
        dispute = self.object()["id"]
        for sql, params, message in (
                (opening, (None, None, None, None, "defence"), "CHECK"), (opening, (dispute, claim["id"], "x", None, "defence"), "CHECK"),
                (opening, (None, claim["id"], None, None, "defence"), "CHECK"), (opening, (None, claim["id"], "x", None, "lawsuit"), "CHECK"),
                (opening, (dispute, None, None, "5", "lawsuit"), "CHECK"), (link, (case["id"], other["items"][0]["id"]), "another claim"),
                (result, (case["id"],), "CHECK"), ("DELETE FROM proceeding_claim_items", (), "final"), ("UPDATE proceeding_claim_items SET item_id = 0", (), "final"),
                ("UPDATE proceedings SET claimed_amount = '1'", (), "final"), ("DELETE FROM proceedings", (), "final")):
            with self.subTest(sql=sql[:60], params=params), self.assertRaisesRegex(sqlite3.IntegrityError, message):
                self.execute(sql, *params)


class MigrationTests(unittest.TestCase):
    def former(self, folder):
        """Bestand der Version 38 mit einem Verfahren in zwei Instanzen, noch ohne Migration 39."""
        path = Path(folder) / "alt.db"
        with closing(sqlite3.connect(path)) as db:
            db.row_factory = sqlite3.Row
            for migration in runner.MIGRATIONS[:38]:
                migration.apply(db)
            db.commit()
            db.execute("PRAGMA foreign_keys = OFF")
            columns = [row for row in db.execute("PRAGMA table_info(applications)") if row["notnull"] or row["pk"]]
            db.execute(f"INSERT INTO applications ({', '.join(row['name'] for row in columns)}) VALUES ({', '.join('?' for _ in columns)})",
                       ["antrag" if row["name"] == "id" else "2026-01-01" for row in columns])
            db.execute("""INSERT INTO disputes (id, number, application_id, decision_kind, decision_id, received_on, ruleset, recorded_by, recorded_at, effective_at)
                VALUES ('streit', 'E1', 'antrag', 'application_refusal', 'x', '2026-01-02', 'x', 'anna', '2026-01-02T10:00:00+00:00', '2026-01-02')""")
            for key, previous in (("eins", None), ("zwei", "eins")):
                db.execute("""INSERT INTO proceedings (id, number, dispute_id, kind, instance, previous_id, opened_by, body, subject, received_on, ruleset, recorded_by, recorded_at, effective_at)
                    VALUES (?, ?, 'streit', 'lawsuit', ?, ?, 'customer', 'Gericht', 'Zahlung', '2026-01-02', 'x', 'anna', '2026-01-02T10:00:00+00:00', '2026-01-02')""",
                           (key, key, 2 if previous else 1, previous))
            db.execute("""INSERT INTO proceeding_entries (proceeding_id, kind, topic, content, occurred_on, ends, ruleset, recorded_by, recorded_at, effective_at)
                VALUES ('eins', 'note', 'other', 'Notiz', '2026-01-02', 0, 'x', 'anna', '2026-01-02T10:00:00+00:00', '2026-01-02')""")
            db.execute("PRAGMA user_version = 38")
            db.commit()
        return path

    def test_stored_proceedings_keep_their_content_and_protection(self):
        with tempfile.TemporaryDirectory() as folder:
            with closing(store.open_store(self.former(folder))) as db:
                self.assertEqual([tuple(row) for row in db.execute("SELECT id, dispute_id, claim_id, previous_id, technical_valid_from FROM proceedings ORDER BY instance")],
                                 [("eins", "streit", None, None, "2026-01-02T10:00:00.000000+00:00"), ("zwei", "streit", None, "eins", "2026-01-02T10:00:00.000000+00:00")])
                self.assertEqual(db.execute("SELECT content FROM proceeding_entries").fetchone()[0], "Notiz")
                self.assertEqual((db.execute("PRAGMA foreign_keys").fetchone()[0], db.execute("PRAGMA foreign_key_check").fetchall()), (1, []))
                with self.assertRaisesRegex(sqlite3.IntegrityError, "final"):
                    db.execute("UPDATE proceedings SET kind = 'supervision'")
                with self.assertRaisesRegex(sqlite3.IntegrityError, "FOREIGN KEY"):
                    db.execute("INSERT INTO proceeding_reserves (proceeding_id, amount, currency, basis, ruleset, recorded_at, effective_at) VALUES ('fehlt', '1', 'EUR', 'flat', 'x', '9', '9')")

    def dangle(self, db):
        db.execute("INSERT INTO claim_notes (claim_id, content, recorded_by, recorded_at, effective_at) VALUES ('fehlt', 'x', 'x', '9', '9')")

    def test_former_invalid_references_do_not_block_the_upgrade(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.former(folder)
            with closing(sqlite3.connect(path)) as db:
                self.dangle(db)
                db.commit()
            with closing(store.open_store(path)) as db:
                self.assertEqual((runner.version(db), len(db.execute("PRAGMA foreign_key_check").fetchall())), (runner.LATEST, 1))

    def test_invalid_references_stop_the_migration_and_keep_the_old_version(self):
        with tempfile.TemporaryDirectory() as folder:
            path, apply = self.former(folder), v039_defences.apply

            def faulty(db):
                apply(db)
                self.dangle(db)
            with patch.object(v039_defences, "apply", faulty), self.assertRaisesRegex(sqlite3.IntegrityError, "ungültige Verweise"):
                store.open_store(path)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 38)
                self.assertNotIn("claim_id", [row[1] for row in db.execute("PRAGMA table_info(proceedings)")])


if __name__ == "__main__":
    unittest.main()
