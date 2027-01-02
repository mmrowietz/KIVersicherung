"""Rückgriff bei Dritten und Messung der Auffälligkeiten: Beteiligte, Regel, Forderung, Ausschlüsse, Eingänge, Klage und Fehlalarme."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch

from api_client import request
from business_time import today
from oversight_case import release
from test_eigene_klagen import RecoveryCase
from test_kleine_schaeden import NAME, SmallClaimCase
from test_schadenzahlung import PaymentCase
from backend.database import applications as store
from backend.database import oversight_store, recourse_store, small_claim_store, worklist_store
from backend.database.migrations import runner, v065_recourse as migration
from backend.jobs import daily, rulesets
from backend.modules.claims import recourse, small_claims
from backend.modules.customers.privacy import inventory
from backend.modules.oversight import register

TODAY = today()
ADDRESS = {"street": "Werkstr. 1", "postal_code": "10115", "city": "Teststadt"}
PARTY = {"kind": "person", "name": "Dora Dritte", **ADDRESS, "relation": "none", "liable": "yes", "facts": "Stieß die Leiter um"}
USERS = {name: {"username": name, "roles": ["internal", *roles], "customer_id": None} for name, roles in (("anna", ()), ("bernd", ("legal",)), ("lena", ("management",)))}
FACTS = recourse.Facts(D("200"))


def ahead(days):
    return str(TODAY + timedelta(days=days))


class RecourseMixin:
    """Braucht die Helfer aus ``PaymentCase``."""
    def release(self):
        release(register.RECOURSE, recourse.RULES.version)

    def party(self, claim, root=None, actor="anna", **more):
        return recourse_store.report_party(claim["id"], {**PARTY, **more}, actor, party_id=root)

    def parties(self, claim):
        return store.claim_details(claim["id"])["recourse"]["parties"]

    def check(self):
        return recourse_store.supervise()

    def cases(self):
        return [self.case(row["id"]) for row in self.rows("SELECT id FROM recourse_cases ORDER BY id")]

    def case(self, number):
        return recourse_store.details(number)

    def demand(self, number, share=50, customer_first=False, actor="bernd"):
        return recourse_store.demand(number, share, customer_first, "Nach dem Hergang haften beide", actor)

    def opened(self, amount="200", day=100, **more):
        """Gezahlter Schaden mit einem Beteiligten, den die Regel geprüft hat."""
        claim = self.paid(amount=amount, day=day)
        self.party(claim, **more)
        self.assertEqual(self.check()[2], 0)
        found = self.cases()
        return claim, found[-1] if found else None

    def outcome(self, claim):
        return store.claim_details(claim["id"])["recourse"]["check"]


class RecourseCase(RecourseMixin, PaymentCase):
    begins_in = -200


class RuleTests(unittest.TestCase):
    def assess(self, facts=FACTS, share=50, **more):
        return recourse.assess({**PARTY, "kind": "company", **more}, facts, share)

    def test_only_settled_cases_against_companies_lead_to_a_demand(self):
        self.assertEqual([self.assess(kind=kind).outcome for kind in ("company", "insurer", "person")], ["demand", "demand", "person"])
        for change in ({"liable": "unknown"}, {"relation": "unknown"}, {"street": None}, {"facts": recourse.Facts(D(200), customer_part=True)},
                       {"facts": recourse.Facts(D(200), contested=True)}, {"facts": recourse.Facts(D(200), expired=True)}):
            with self.subTest(change):
                self.assertEqual(self.assess(**change).outcome, "person")

    def test_excluded_parties_and_small_amounts_end_without_a_case(self):
        for change in ({"relation": "household"}, {"relation": "insured"}, {"liable": "no"}, {"facts": recourse.Facts(D("99.99"))}):
            with self.subTest(change):
                self.assertEqual(self.assess(**change).outcome, "none")
        self.assertEqual(self.assess(facts=recourse.Facts(D("100"))).outcome, "demand")

    def test_share_per_head_ignores_excluded_parties(self):
        child = {**PARTY, "relation": "household"}
        self.assertEqual([recourse.default_share(parties, False) for parties in ([PARTY], [PARTY, PARTY], [PARTY, child])], [50, 33, 50])
        self.assertEqual(recourse.default_share([PARTY], True), 100)
        self.assertEqual(recourse.share_of(D("100.01"), 33), D("33.00"))

    def test_invalid_input_and_rules_are_refused(self):
        for change in ({"kind": "x"}, {"kind": []}, {"name": " "}, {"name": 5}, {"city": None}, {"relation": None}, {"liable": "maybe"}, {"facts": ""}, {"extra": 1}):
            with self.subTest(change), self.assertRaises(ValueError):
                recourse.read_party({**PARTY, **change}, False)
        with self.assertRaises(ValueError):  # Über die Mithaftung urteilt der Kunde nicht.
            recourse.read_party(PARTY, True)
        for share in (0, 101, "50", True, 50.5):
            with self.subTest(share), self.assertRaises(ValueError):
                recourse.read_share(share)
        for values in (("", D(1), 1), ("v", D(0), 1), ("v", D(1), 0)):
            with self.subTest(values), self.assertRaises(ValueError):
                recourse.RecourseRules(*values)

    def test_rule_and_database_know_the_same_actor(self):
        self.assertEqual(migration.ACTOR, recourse.ACTOR)


class CheckTests(RecourseCase):
    def test_every_payment_is_checked_once_with_reasons(self):
        claim = self.paid(amount="200")
        self.assertEqual(self.check(), (1, 0, 0))
        self.assertEqual(self.check(), (0, 0, 0))
        found = self.outcome(claim)
        self.assertEqual((found["outcome"], found["paid"], found["ruleset"]), ("none", "200.00", recourse.RULES.version))
        self.assertIn("keinen weiteren Beteiligten", found["reasons"][0])
        self.party(claim)
        self.assertEqual(self.check(), (1, 1, 0))
        self.assertEqual(self.outcome(claim)["outcome"], "person")

    def test_claims_without_payment_are_left_alone(self):
        self.party(self.decided())
        self.assertEqual((self.check(), self.cases()), ((0, 0, 0), []))

    def test_rule_only_compares_until_it_is_released(self):
        claim, case = self.opened(kind="company")
        self.assertEqual((case["state"], case["demand"] if "demand" in case else None, self.outcome(claim)["outcome"]), ("open", None, "demand"))
        self.release()
        self.party(claim, self.parties(claim)[0]["root_id"], kind="company", facts="Genauer beschrieben")
        self.check()
        case, = self.cases()
        self.assertEqual((case["state"], case["amount"], case["due_on"]), ("demanded", "100.00", ahead(30)))
        self.assertEqual(case["decisions"][0]["recorded_by"], recourse.ACTOR)
        self.assertEqual(len(self.rows("SELECT * FROM rule_decisions WHERE process = 'recourse-demands'")), 1)
        oversight_store.supervise()
        data = oversight_store.overview(rulesets.current())
        self.assertEqual([sample["decision"] for sample in data["samples"] if sample["process"] == register.RECOURSE], ["Von einem Dritten gefordert"])
        figures = next(item for item in data["processes"] if item["code"] == register.RECOURSE)["figures"]
        self.assertEqual((figures["cases"], figures["without_person"]), (1, 100.0))

    def test_private_persons_are_never_addressed_by_the_rule(self):
        self.release()
        _, case = self.opened()
        self.assertEqual((case["state"], case["decisions"]), ("open", []))
        figures = next(item for item in oversight_store.overview(rulesets.current())["processes"] if item["code"] == register.RECOURSE)["figures"]
        self.assertEqual((figures["cases"], figures["without_person"]), (1, 0.0))
        with self.assertRaisesRegex(sqlite3.IntegrityError, "liable companies"):
            self.insert_demand(case["id"], recourse.ACTOR)

    def insert_demand(self, case, actor):
        with closing(store.open_store()) as db, db:
            recourse_store.journal.insert(db, "recourse_decisions", {"case_id": case, "kind": "demand", "share": 50, "paid": "200.00", "amount": "100.00", "currency": "EUR", "due_on": ahead(30),
                                                                     "customer_first": 0, "reason": "x", "letter": "x", "ruleset": "x"}, actor, store.clock.utc_now())

    def test_household_is_excluded_and_stops_a_running_case(self):
        _, none = self.opened(relation="household")
        self.assertIsNone(none)
        claim, case = self.opened(day=101)
        self.demand(case["id"])
        self.party(claim, self.parties(claim)[0]["root_id"], relation="household")
        found = self.case(case["id"])
        self.assertEqual((found["state"], found["decisions"][-1]["recorded_by"]), ("dropped", recourse.ACTOR))
        self.assertIn("§ 86 Abs. 3 VVG", found["decisions"][-1]["reason"])
        with self.assertRaises(ValueError):
            self.demand(case["id"])
        with self.assertRaisesRegex(sqlite3.IntegrityError, "excluded"):
            self.insert_demand(case["id"], "bernd")

    def test_dropped_by_a_person_stays_dropped(self):
        claim, case = self.opened()
        recourse_store.drop(case["id"], "Nicht beweisbar", "bernd")
        self.party(claim, self.parties(claim)[0]["root_id"], facts="Neue Beobachtung")
        self.check()
        self.assertEqual([found["state"] for found in self.cases()], ["dropped"])

    def test_a_failing_claim_does_not_stop_the_others(self):
        for day in (100, 101):
            self.party(self.paid(amount="200", day=day))
        original, calls = recourse_store._examine, []

        def broken(db, claim_id, recorded):
            calls.append(claim_id)
            if len(calls) == 1:
                raise RuntimeError
            return original(db, claim_id, recorded)
        with patch.object(recourse_store, "_examine", broken):
            self.assertEqual(self.check(), (2, 1, 1))
        self.assertEqual(self.check(), (1, 1, 0))

    def test_other_causer_without_a_party_reaches_the_worklist(self):
        claim = self.paid(amount="200")
        with patch.object(recourse_store.dialogue, "completed", return_value={"facts": {"causer": "other"}}), patch.object(recourse_store.repository, "dialogues", return_value={1: []}):
            self.check()
        entry, = self.worklist()
        self.assertEqual((entry["key"], entry["link"]), (f"party-{claim['id']}", f"#/claims/{claim['id']}"))
        self.party(claim)
        self.assertEqual(self.worklist(), [])

    def worklist(self):
        with closing(store.open_store()) as db:
            return [{"key": row[0], "link": row[5]} for row in recourse_store.problems(db, store.clock.today())]


class CaseTests(RecourseCase):
    def test_demand_names_share_deadline_and_privacy_information(self):
        _, case = self.opened()
        found = self.demand(case["id"], 40)
        letter = found["decisions"][-1]["letter"]
        self.assertEqual((found["state"], found["amount"], found["remaining"]), ("demanded", "80.00", "80.00"))
        for text in ("Dora Dritte", "Werkstr. 1", "80.00 EUR", ahead(30), "Art. 14 DSGVO", "in einem Haushalt", "Nach dem Hergang haften beide"):
            self.assertIn(text, letter)

    def test_open_questions_block_a_demand(self):
        claim, case = self.opened(relation="unknown", **dict.fromkeys(ADDRESS))
        root = self.parties(claim)[0]["root_id"]
        with self.assertRaisesRegex(ValueError, "Haushalt"):
            self.demand(case["id"])
        self.party(claim, root, **dict.fromkeys(ADDRESS))
        with self.assertRaisesRegex(ValueError, "Anschrift"):
            self.demand(case["id"])
        self.party(claim, root)
        with patch.object(recourse_store, "_facts", return_value=recourse.Facts(D("200"), customer_part=True)):
            with self.assertRaisesRegex(ValueError, "gehen|vorgehen"):
                self.demand(case["id"])
            self.assertEqual(self.demand(case["id"], customer_first=True)["decisions"][-1]["customer_first"], 1)
        with self.assertRaisesRegex(ValueError, "Anschrift benötigt"):
            self.party(claim, root, **dict.fromkeys(ADDRESS))

    def test_receipts_reduce_the_demand_and_never_exceed_it(self):
        _, case = self.opened()
        with self.assertRaisesRegex(ValueError, "offene Forderung"):
            recourse_store.receive(case["id"], "payment", "1", "Beleg", "anna")
        self.demand(case["id"])
        found = recourse_store.receive(case["id"], "payment", "60", "Beleg 1", "anna")
        self.assertEqual((found["remaining"], found["state"]), ("40.00", "demanded"))
        for kind, amount, reason in (("payment", "40.01", "x"), ("payment", "0", "x"), ("gift", "1", "x"), ("payment", "1", "")):
            with self.subTest(kind=kind, amount=amount), self.assertRaises(ValueError):
                recourse_store.receive(case["id"], kind, amount, reason, "anna")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "exceeds"), closing(store.open_store()) as db, db:
            recourse_store.journal.receive(db, case["id"], "payment", "40.01", "EUR", "x", "anna", store.clock.utc_now())
        self.assertEqual(recourse_store.receive(case["id"], "waiver", "40", "Vergleich", "bernd")["state"], "settled")

    def test_answers_and_changed_payments_ask_for_a_person(self):
        claim, case = self.opened()
        self.demand(case["id"])
        for outcome, content, day in (("x", "Nein", str(TODAY)), ("disputed", "", str(TODAY)), ("disputed", "Nein", ahead(1)), ("disputed", "Nein", ahead(-1))):
            with self.subTest(outcome=outcome, day=day), self.assertRaises(ValueError):
                recourse_store.answer(case["id"], outcome, content, day, "anna")
        self.assertEqual(recourse_store.answer(case["id"], "disputed", "Ich war es nicht", str(TODAY), "anna")["state"], "disputed")
        self.assertEqual(self.demand(case["id"], 30)["state"], "demanded")
        self.assertFalse(self.case(case["id"])["changed"])
        with self.at(self.day(150)):
            self.redecide(store.claim_details(claim["id"]), amount="100")
        store.record_claim_repayment(claim["id"], 1, "100", "anna")
        self.check()
        self.assertTrue(self.case(case["id"])["changed"])

    def test_parties_are_versioned_and_final(self):
        claim = self.paid(amount="200")
        self.party(claim)
        root = self.parties(claim)[0]["root_id"]
        for values in ({}, {"root": 999}, {"root": root}):
            with self.subTest(values), self.assertRaises(ValueError):
                self.party(claim, **values)
        self.party(claim, root, liable="no")
        self.check()
        found, = self.parties(claim)
        self.assertEqual((found["liable"], found["versions"]), ("no", 2))
        for sql in ("UPDATE claim_third_parties SET liable = 'yes'", "DELETE FROM claim_third_parties", "DELETE FROM recourse_checks"):
            with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError), closing(store.open_store()) as db, db:
                db.execute(sql)

    def test_worklist_names_every_case_that_needs_a_person(self):
        _, case = self.opened()
        kinds = lambda: [item for item in worklist_store.overview()["cases"] if item["kind"] == "recourse"]
        self.assertEqual(len(kinds()), 1)
        self.demand(case["id"])
        self.assertEqual(kinds(), [])
        with closing(store.open_store()) as db:
            self.assertIn("nicht rechtzeitig", next(recourse_store.problems(db, ahead(31)))[2])


class PrivacyTests(RecourseCase):
    def test_customer_sees_only_the_own_report(self):
        claim = self.paid(amount="200")
        recourse_store.report_party(claim["id"], {key: value for key, value in PARTY.items() if key != "liable"}, "ada", customer_id=self.ada)
        self.check()
        self.demand(self.cases()[0]["id"])
        own = store.claim_details(claim["id"], customer_id=self.ada)
        self.assertEqual([party["name"] for party in own["third_parties"]["parties"]], ["Dora Dritte"])
        self.assertNotIn("recourse", own)
        self.assertNotIn("RUE-", str(own))
        with self.assertRaises(ValueError):
            recourse_store.report_party(claim["id"], {}, "fremd", customer_id="unbekannt")

    def test_erasure_removes_third_parties_and_keeps_amounts(self):
        _, case = self.opened()
        self.demand(case["id"])
        recourse_store.answer(case["id"], "disputed", "Zeugin Zoe sah alles", str(TODAY), "anna")
        recourse_store.receive(case["id"], "payment", "10", "Beleg von Dora", "anna")
        with closing(store.open_store()) as db:
            self.assertTrue(recourse_store.journal.is_open(db, self.pid))
        with closing(store.open_store()) as db, db:
            inventory.erase(db, inventory.subject(db, [self.ada], self.pid), ("contract",))
        left = str([self.rows(f"SELECT * FROM {table}") for table in migration.TABLES])
        for erased in ("Dora", "Werkstr", "Leiter", "Zoe"):
            self.assertNotIn(erased, left)
        self.assertIn("100.00", left)

    def test_disclosure_names_the_parties_but_not_the_internal_assessment(self):
        _, case = self.opened()
        self.demand(case["id"])
        text = str(store.disclose(self.ada, "Anfrage", "tester"))
        self.assertNotIn("Nach dem Hergang haften beide", text)


class RecoveryTests(RecourseMixin, RecoveryCase):
    def disputed(self):
        claim, case = self.opened()
        self.demand(case["id"], actor="dora")
        recourse_store.answer(case["id"], "disputed", "Nein", str(TODAY), "anna")
        return claim, case["id"]

    def sue(self, case):
        entry = next(entry for entry in self.found() if entry["recourse_id"] == case)
        item = self.suggest("recovery", "anna", entry, recourse_id=case)
        with self.assertRaisesRegex(ValueError, "gerichtlich"):
            recourse_store.drop(case, "Doch nicht", "bernd")
        with self.assertRaisesRegex(ValueError, "nicht selbst gefordert"):
            store.approve_recovery(item["id"], "dora")
        return self.submit(store.approve_recovery(item["id"], "bernd"))

    def test_disputed_recourse_goes_to_court_without_a_letter_to_the_customer(self):
        _, case = self.disputed()
        letters = len(self.rows("SELECT * FROM documents"))
        item = self.sue(case)
        proceeding = self.judged(item["proceedings"][-1], "repelled")
        self.carry_out(proceeding)
        found = self.case(case)
        self.assertEqual((found["state"], found["receipts"][-1]["kind"]), ("settled", "waiver"))
        self.assertEqual(len(self.rows("SELECT * FROM documents")), letters)

    def test_undisputed_demand_waits_for_its_deadline(self):
        _, case = self.opened()
        self.demand(case["id"])
        self.assertEqual([entry for entry in self.found() if entry["recourse_id"]], [])
        with self.at(ahead(31)):
            self.assertEqual(len([entry for entry in self.found() if entry["recourse_id"]]), 1)


class HintQualityTests(SmallClaimCase):
    def found(self):
        first, second = self.confirm_demand(self.ready()), self.confirm_demand(self.another())
        store.start_claim_review(second["id"], "anna")
        return first, store.claim_details(second["id"])

    def test_scan_finds_hints_without_a_demand_and_only_once(self):
        self.ready()
        second = self.another()
        self.assertEqual(small_claim_store.scan_hints()[2], 0)
        hints = self.rows("SELECT * FROM claim_hints")
        self.assertIn("same_day", {hint["kind"] for hint in hints})
        small_claim_store.scan_hints()
        self.assertEqual(len(self.rows("SELECT * FROM claim_hints")), len(hints))
        self.assertTrue(store.claim_details(second["id"])["small_claim"]["hints"])

    def test_open_hints_allow_only_the_full_benefit(self):
        _, claim = self.found()
        from reasons import decide_claim
        entry = {"position": 1, "assessment_id": claim["items"][0]["assessment_id"], "reason": "Geprüft"}
        for more in ({"outcome": "rejected"}, {"outcome": "partial", "amount": "50"}, {"outcome": "closed"}):
            with self.subTest(more), self.assertRaisesRegex(ValueError, "ungeprüfte Auffälligkeiten"):
                decide_claim(claim["id"], [entry | more], "anna")
        self.assertEqual(decide_claim(claim["id"], [entry | {"outcome": "full", "amount": "180.00"}], "anna")["status"], "decided")

    def test_confirmed_needs_a_hearing(self):
        _, claim = self.found()
        hint = claim["small_claim"]["hints"][0]
        for hearing in (None, "", "  "):
            with self.subTest(hearing), self.assertRaisesRegex(ValueError, "anhören"):
                store.review_claim_hint(claim["id"], hint["id"], "confirmed", "Gleich", "anna", hearing)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "hearing"):
            self.execute("INSERT INTO claim_hint_reviews (hint_id, outcome, reason, recorded_by, recorded_at, effective_at) VALUES (?, 'confirmed', 'x', 'anna', '2099', '2099')", hint["id"])
        found = store.review_claim_hint(claim["id"], hint["id"], "confirmed", "Gleich", "anna", "Der Kunde räumt es ein")
        self.assertEqual(found["small_claim"]["hints"][0]["outcome"], "confirmed")

    def count(self, kind, outcome, times):
        for _ in range(times):
            self.execute("INSERT INTO claim_hint_tallies (kind, outcome, ruleset, recorded_at, effective_at) VALUES (?, ?, 'v', '2026-01-01', '2026-01-01')", kind, outcome)

    def fact(self, kind="same_day"):
        return next(item for item in small_claim_store.hint_quality()["facts"] if item["kind"] == kind)

    def test_many_false_alarms_ask_the_management(self):
        self.claim(claimant=NAME)
        self.count("same_day", "dismissed", 18)
        self.count("same_day", "confirmed", 1)
        self.assertFalse(self.fact()["alarm"])  # 19 Prüfungen sind zu wenig.
        with self.assertRaisesRegex(ValueError, "ändert sich nichts"):
            store.switch_hint("same_day", True, "Grund", "lena")
        self.count("same_day", "confirmed", 1)
        self.assertTrue(self.fact()["alarm"])  # 18 von 20
        for values in (("x", False, "Grund"), ("same_day", 0, "Grund"), ("same_day", False, " ")):
            with self.subTest(values), self.assertRaises(ValueError):
                store.switch_hint(*values, "lena")
        store.switch_hint("same_day", True, "Bleibt vorerst", "lena")
        self.assertEqual((self.fact()["alarm"], self.fact()["reviewed"], self.fact()["reviewed_since"]), (False, 20, 0))
        store.switch_hint("same_day", False, "Zu viele Fehlalarme", "lena")
        self.assertFalse(self.fact()["active"])

    def test_switched_off_facts_are_not_searched(self):
        self.ready()
        self.another()
        for kind in small_claims.HINTS:
            store.switch_hint(kind, False, "Zu viele Fehlalarme", "lena")
        small_claim_store.scan_hints()
        self.assertEqual(self.rows("SELECT * FROM claim_hints"), [])

    def test_measurement_survives_the_deletion_of_hints(self):
        _, claim = self.found()
        hint = claim["small_claim"]["hints"][0]
        store.review_claim_hint(claim["id"], hint["id"], "dismissed", "Gleicher Umzug", "anna")
        with patch.object(store.clock, "today", return_value=ahead(400)):
            small_claim_store.forget_hints()
        self.assertEqual(self.rows("SELECT * FROM claim_hint_reviews"), [])
        self.assertEqual((self.fact(hint["kind"])["reviewed"], self.fact(hint["kind"])["harmless"]), (1, 1))


class InterfaceTests(RecourseCase):
    def call(self, path, user="anna", body=None):
        return request(f"/api/internal/{path}", body, USERS[user])

    def test_roles(self):
        claim = self.paid(amount="200")
        self.assertEqual(self.call(f"claims/{claim['id']}/parties", body=PARTY).status, 200)
        self.check()
        case = self.cases()[0]["id"]
        demand = {"share": 50, "customer_first": False, "reason": "Beide haften"}
        for path, body in (("demand", demand), ("drop", {"reason": "x"}), ("receipts", {"kind": "waiver", "amount": "1", "reason": "x"})):
            with self.subTest(path):
                self.assertEqual(self.call(f"recourse/{case}/{path}", body=body).status, 403)
        found = self.call(f"recourse/{case}/demand", "bernd", demand)
        self.assertEqual((found.status, found.json()["case"]["state"]), (200, "demanded"))
        self.assertEqual(self.call(f"recourse/{case}/answer", body={"outcome": "accepted", "content": "Ich zahle", "received_on": str(TODAY)}).status, 200)
        self.assertEqual(self.call(f"recourse/{case}/receipts", body={"kind": "payment", "amount": "100", "reason": "Auszug"}).json()["case"]["state"], "settled")
        listed = self.call("recourse").json()
        self.assertEqual((len(listed["finished"]), listed["can_decide"], listed["can_switch"]), (1, False, False))
        self.assertEqual([self.call(path).status for path in ("recourse/999", "recourse/x")], [404, 400])

    def test_only_the_management_switches_a_fact(self):
        body = {"active": False, "reason": "Zu viele Fehlalarme"}
        self.assertEqual([self.call("recourse/hints/same_day", user, body).status for user in ("anna", "bernd", "lena")], [403, 403, 200])

    def test_party_version_through_the_interface(self):
        claim = self.paid(amount="200")
        self.call(f"claims/{claim['id']}/parties", body=PARTY)
        root = self.parties(claim)[0]["root_id"]
        self.assertEqual(self.call(f"claims/{claim['id']}/parties", body={**PARTY, "liable": "no", "party_id": root}).status, 200)
        self.assertEqual(self.call(f"claims/{claim['id']}/parties", body={**PARTY, "party_id": "1"}).status, 400)


class JobTests(RecourseCase):
    def test_daily_run_counts_and_stays_quiet_when_repeated(self):
        self.party(self.paid(amount="200"))
        self.assertEqual([(run["checked"], run["created"], run["failed"]) for run in (daily.run_recourse(), daily.run_recourse())], [(1, 1, 0), (0, 0, 0)])


class RetentionTests(RecourseCase):
    def test_open_recourse_blocks_the_erasure_of_the_contract(self):
        _, case = self.opened()
        with closing(store.open_store()) as db:
            self.assertEqual((recourse_store.journal.is_open(db, self.pid), recourse_store.journal.last_record(db, self.pid)), (True, str(TODAY)))
        recourse_store.drop(case["id"], "Nicht beweisbar", "bernd")
        with closing(store.open_store()) as db:
            self.assertFalse(recourse_store.journal.is_open(db, self.pid))


class MigrationTests(unittest.TestCase):
    def test_former_recoveries_reviews_and_triggers_survive(self):
        """Bestand der Version 64 mit einer geprüften Auffälligkeit. Ohne Fremdschlüssel, geprüft wird nur die Übernahme."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "alt.db"
            with closing(sqlite3.connect(path)) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys = OFF")
                for step in runner.MIGRATIONS[:64]:
                    step.apply(db)
                db.commit()
                before = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type IN ('trigger', 'index') AND sql LIKE '%recovery_items%'")}
                hint = db.execute("INSERT INTO claim_hints (claim_id, kind, other_claim_id, ruleset, recorded_at, effective_at, recorded_by) VALUES ('a', 'same_day', 'b', 'v1', '2026-01-01', '2026-01-01', 'Regel')").lastrowid
                db.execute("INSERT INTO claim_hint_reviews (hint_id, outcome, reason, recorded_by, recorded_at, effective_at) VALUES (?, 'dismissed', 'Harmlos', 'anna', '2026-01-02', '2026-01-02')", (hint,))
                db.commit()
                migration.apply(db)
                migration.apply(db)  # Ein zweiter Lauf ändert nichts.
                db.commit()
                after = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type IN ('trigger', 'index') AND sql LIKE '%recovery_items%'")}
                self.assertLessEqual(before, after)
                self.assertEqual([tuple(row) for row in db.execute("SELECT kind, outcome, ruleset FROM claim_hint_tallies")], [("same_day", "dismissed", "v1")])


if __name__ == "__main__":
    unittest.main()
