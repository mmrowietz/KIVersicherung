"""Schadenmeldung, Vertragszuordnung und Deckung am Schadentag."""
import sqlite3
import threading
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from holder_case import BERTA, RISK, HolderCase
from backend.database import applications as store
from backend.modules.customers.privacy import retention
from backend.modules.products.claim_rules import ClaimKind, ClaimRules
from backend.modules.products.demo_tariff import DEMO_VERSION, EXTENDED_DEMO_VERSION, calculate_demo
from backend.processes.catalog import PROCESSES

OTHER_RISK = dict(RISK, postal_code=BERTA["postal_code"])
TEXT = "Beim Umzug ist eine fremde Vase zerbrochen."


class ClaimCase(HolderCase):
    begins_in = -200

    def report(self, day=100, *kinds, text=TEXT, customer=None, policy=None, location=None, items=None, **more):
        """Je Schadenart ein Teilschaden, ``more`` ergänzt die Angaben jedes Teilschadens."""
        items = items if items is not None else [
            {"damage_kind": kind, "description": f"Teil {n}", **more} for n, kind in enumerate(kinds or ("property_damage",), 1)]
        return store.report_claim(policy or self.pid, {"occurred_on": self.day(day) if isinstance(day, int) else day,
                                                       "description": text, "location": location, "items": items},
                                  "tester", customer_id=customer)

    def assign(self, claim, day=100, policy=None, reason="Datum berichtigt", kinds=None):
        return store.assign_claim(claim["id"], policy or self.pid, self.day(day), reason, "tester", kinds)

    def item(self, claim, kind="property_damage", text="Nachgemeldet", customer=None, **more):
        return store.add_claim_item(claim["id"], {"damage_kind": kind, "description": text, **more}, "tester", customer_id=customer)

    def letters(self):
        return self.rows("SELECT * FROM documents WHERE kind = 'claim' ORDER BY rowid")

    def count(self, table):
        return self.rows(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]


class ReportTests(ClaimCase):
    def test_report_creates_claim_assignment_and_receipt(self):
        claim = self.report(location="Flur", claimant="Nachbarin", estimated_amount="80.5")
        self.assertRegex(claim["number"], r"^SCH-\d{4}-000001$")
        self.assertEqual((claim["customer_id"], claim["policy_id"], claim["outcome"]), (self.ada, self.pid, "insured"))
        item, = claim["items"]
        self.assertEqual((item["product_version"], item["coverage_limit"], item["ruleset"], item["position"]),
                         ("demo-2", "10000000", "phv-claims-demo-v1", 1))
        self.assertEqual((item["claimant"], item["estimated_amount"], item["changed"]), ("Nachbarin", "80.50", None))
        said, = claim["statements"]
        self.assertEqual((said["description"], said["location"]), (TEXT, "Flur"))
        letter, = self.letters()
        self.assertEqual((letter["claim_id"], letter["customer_id"]), (claim["id"], self.ada))
        self.assertIn(claim["number"], letter["title"])
        self.assertIn("weder eine Zusage noch eine Ablehnung", letter["content"])

    def test_first_and_last_insured_day(self):
        store.cancel(self.pid, self.day(250), reason="customer_request")
        with self.at(self.day(260)):
            outcomes = {day: self.report(day, text=f"Tag {day}")["outcome"] for day in (-1, 0, 249, 250)}
        self.assertEqual(outcomes, {-1: "not_insured", 0: "insured", 249: "insured", 250: "not_insured"})

    def test_uninsured_days_are_stored_with_their_reason(self):
        early = self.report(-1)
        self.assertIn("noch nicht begonnen", early["items"][0]["decision_reason"])
        for text in ("vorläufiger Befund", "Eine Person prüft ihn und entscheidet"):
            self.assertIn(text, self.letters()[0]["content"])
        self.assertNotIn("keine Leistung erbringen", self.letters()[0]["content"])
        store.cancel(self.pid, self.day(250), reason="customer_request")
        with self.at(self.day(260)):
            self.assertIn("beendet", self.report(255)["items"][0]["decision_reason"])
        self.assertEqual(self.count("claims"), 2)

    def test_coverage_follows_the_tariff_on_the_loss_day(self):
        lost = self.report(100, "key_loss")
        self.assertEqual((lost["outcome"], lost["items"][0]["coverage_limit"]), ("not_insured", None))
        self.assertIn("demo-2 nicht versichert", lost["items"][0]["decision_reason"])
        offer = store.tariff_options(self.pid, self.day(210))
        premium = next(o["premium"] for o in offer["options"] if o["version"] == "demo-3")
        store.change_tariff(self.pid, "demo-3", self.day(210), premium, actor="tester")
        with self.at(self.day(220)):
            before, after = self.report(209, "key_loss", text="vorher"), self.report(210, "key_loss", text="nachher")
        self.assertEqual((before["outcome"], before["items"][0]["product_version"]), ("not_insured", "demo-2"))
        self.assertEqual((after["outcome"], *(after["items"][0][k] for k in ("product_version", "coverage_limit"))), ("insured", "demo-3", "50000"))

    def test_invalid_details_store_nothing(self):
        cases = ({"day": str(today() + timedelta(days=3))}, {"day": "1.1.2026"}, {"day": None}, {"damage_kind": "fire"}, {"damage_kind": None},
                 {"text": "  "}, {"text": "x" * 4001}, {"text": 5}, {"estimated_amount": "12,5"}, {"estimated_amount": "-1"},
                 {"location": "x" * 201}, {"policy": "unbekannt"}, {"policy": 7}, {"items": []}, {"items": "x"}, {"items": [{}]},
                 {"items": [{"damage_kind": "property_damage", "description": "gleich"}] * 2}, {"extra": "x"},
                 {"items": [{"damage_kind": "property_damage", "description": str(n)} for n in range(21)]})
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                self.report(**case)
        self.assertEqual([self.count(t) for t in ("claims", "claim_statements", "claim_items", "claim_assignments")], [0, 0, 0, 0])

    def test_same_report_is_stored_once(self):
        number = self.report()["number"]
        with self.assertRaisesRegex(ValueError, number):
            self.report()
        self.report(text="Ein anderer Schaden am selben Tag")
        self.assertEqual(self.count("claims"), 2)

    def test_parallel_reports_get_different_numbers(self):
        errors = []

        def run(index):
            try:
                self.report(text=f"Meldung {index % 4}")
            except ValueError as error:
                errors.append(str(error))

        threads = [threading.Thread(target=run, args=(i,)) for i in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        numbers = [r["number"] for r in self.rows("SELECT number FROM claims ORDER BY number")]
        self.assertEqual([n[-6:] for n in numbers], ["000001", "000002", "000003", "000004"])
        self.assertEqual(len(errors), 4)

    def test_a_failing_consequence_stores_nothing(self):
        with patch("backend.modules.documents.service.create_claim_document", side_effect=RuntimeError), \
                self.assertRaises(RuntimeError):
            self.report()
        self.assertEqual([self.count(t) for t in ("claims", "claim_statements", "claim_items", "claim_assignments")], [0, 0, 0, 0])

    def test_report_changes_neither_contract_nor_account(self):
        before = (self.count("policy_versions"), self.count("invoices"), self.account())
        self.report()
        self.assertEqual((self.count("policy_versions"), self.count("invoices"), self.account()), before)


class ItemTests(ClaimCase):
    def test_each_item_has_its_own_cover(self):
        claim = self.report(100, "property_damage", "key_loss", "personal_injury")
        self.assertEqual([(i["position"], i["damage_kind"], i["outcome"]) for i in claim["items"]], [
            (1, "property_damage", "insured"), (2, "key_loss", "not_insured"), (3, "personal_injury", "insured")])
        self.assertEqual(claim["outcome"], "partly_insured")
        letter, = self.letters()
        for text in ("Nr. 1, Sachschaden", "Nr. 2, Schlüsselverlust", "weder eine Zusage", "vorläufiger Befund"):
            self.assertIn(text, letter["content"])

    def test_later_item_follows_the_current_assignment(self):
        claim = self.assign(self.report(), 120)
        claim = self.item(claim, "key_loss", customer=self.ada)
        self.assertEqual([(i["position"], i["outcome"], i["channel"]) for i in claim["items"]],
                         [(1, "insured", "internal"), (2, "not_insured", "customer")])
        full = store.claim_details(claim["id"])
        self.assertEqual([len(a["items"]) for a in full["assignments"]], [1, 2])
        letter = self.letters()[-1]
        self.assertIn(self.day(120), letter["content"])
        self.assertIn("Nr. 2", letter["content"])
        self.assertNotIn("Nr. 1", letter["content"])

    def test_same_item_and_too_many_items_are_rejected(self):
        claim = self.item(self.report())
        with self.assertRaisesRegex(ValueError, "bereits gemeldet"):
            self.item(claim)
        self.item(claim, claimant="Andere Person")
        with patch("backend.modules.claims.models.MAX_ITEMS", 3), self.assertRaisesRegex(ValueError, "höchstens 3"):
            self.item(claim, text="Noch einer")
        self.assertEqual(self.count("claim_items"), 3)

    def test_corrected_kind_keeps_the_reported_one(self):
        claim = self.assign(self.report(100, "property_damage", "property_damage"), kinds={"2": "key_loss"})
        self.assertEqual([(i["reported_kind"], i["damage_kind"], i["outcome"]) for i in claim["items"]],
                         [("property_damage", "property_damage", "insured"), ("property_damage", "key_loss", "not_insured")])
        again = self.assign(claim, 101)
        self.assertEqual([i["damage_kind"] for i in again["items"]], ["property_damage", "key_loss"])

    def test_assessment_cannot_mix_claims(self):
        first, second = self.report(), self.report(text="Anderes Ereignis")
        with closing(store.open_store()) as db, self.assertRaisesRegex(sqlite3.IntegrityError, "another claim"):
            db.execute("""INSERT INTO claim_item_assessments (item_id, assignment_id, damage_kind, outcome, decision_reason, product_id,
                product_version, currency, ruleset, recorded_by, recorded_at, effective_at, finding_id)
                VALUES (?, ?, 'x', 'not_insured', 'x', 'x', 'x', 'EUR', 'x', 'x', 'x', 'x', 'x')""",
                       (first["items"][0]["id"], second["assignment_id"]))


class HolderTests(ClaimCase):
    begins_in = -100

    def setUp(self):
        super().setUp()
        self.switch = self.day(110)
        self.berta = self.change(self.switch)

    def test_claim_belongs_to_the_holder_of_the_loss_day(self):
        with self.at(self.day(120)):
            first, second = self.report(109, text="vor"), self.report(110, text="nach")
        self.assertEqual((first["customer_id"], first["outcome"]), (self.ada, "insured"))
        self.assertEqual((second["customer_id"], second["outcome"]), (self.berta, "insured"))
        self.assertEqual([c["number"] for c in store.own_claims(self.ada)], [first["number"]])
        self.assertEqual([c["number"] for c in store.own_claims(self.berta)], [second["number"]])

    def test_portal_report_for_a_day_of_another_person_is_not_insured(self):
        with self.at(self.day(120)):
            claim = self.report(115, customer=self.ada)
        self.assertEqual(claim["outcome"], "not_insured")
        self.assertIn("nicht Versicherungsnehmer", claim["items"][0]["decision_reason"])
        self.assertNotIn("Berta", str(claim))

    def test_future_holder_cannot_report_yet(self):
        with self.assertRaisesRegex(ValueError, "nicht gefunden"):
            self.report(90, customer=self.berta)


class AssignmentTests(ClaimCase):
    def test_reassignment_keeps_the_report_and_the_earlier_assignment(self):
        claim = self.assign(self.report(-1), 5)
        self.assertEqual((claim["outcome"], claim["occurred_on"]), ("insured", self.day(5)))
        self.assertEqual([a["items"][0]["outcome"] for a in claim["assignments"]], ["not_insured", "insured"])
        self.assertEqual((claim["assignments"][1]["reason"], claim["assignments"][1]["recorded_by"]), ("Datum berichtigt", "tester"))
        self.assertEqual(claim["statements"][0]["occurred_on"], self.day(-1))
        self.assertEqual(len(self.letters()), 2)
        self.assertIn("Geänderte Zuordnung", self.letters()[1]["title"])
        self.assertNotIn("Datum berichtigt", self.letters()[1]["content"])

    def test_unchanged_check_sends_no_letter(self):
        claim = self.assign(self.report())
        self.assertEqual((len(claim["assignments"]), len(self.letters())), (2, 1))

    def test_later_contract_change_is_shown_and_not_applied(self):
        claim = self.report(150)
        with patch("backend.modules.claims.service._stand", return_value=None):
            shown = store.claim_details(claim["id"])
        self.assertEqual((shown["outcome"], shown["items"][0]["changed"]["outcome"]), ("insured", "not_insured"))
        self.assertIsNone(store.claim_details(claim["id"])["items"][0]["changed"])

    def test_retroactive_death_ends_the_cover(self):
        claim = self.report(150)
        store.report_death(self.ada, self.day(120), "Sterbeurkunde lag vor", dict(
            first_name="Carla", last_name="Kontakt", street="Briefweg", house_number="9", postal_code="50667", city="Köln"), "tester")
        shown = store.claim_details(claim["id"])
        self.assertEqual((shown["outcome"], shown["items"][0]["changed"]["outcome"]), ("insured", "not_insured"))
        self.assertEqual(self.assign(claim, 150, reason="Todesfall")["outcome"], "not_insured")

    def test_only_contracts_of_the_same_customer(self):
        claim = self.report()
        with self.at(self.day(0)):
            app = store.submit(OTHER_RISK, calculate_demo(OTHER_RISK),
                               self.day(0), customer=BERTA)
            other = store.issue(app["id"])["policy_id"]
        for values in ({"policy": other}, {"policy": "x"}, {"kinds": {"1": "fire"}}, {"kinds": {"2": "key_loss"}}, {"kinds": ["key_loss"]}, {"reason": " "}, {"day": 400}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.assign(claim, **values)
        self.assertEqual(self.count("claim_assignments"), 1)

    def test_recorded_facts_cannot_be_rewritten(self):
        claim = self.report()
        for sql in ("UPDATE claims SET customer_id = ?", "UPDATE claim_statements SET occurred_on = ?",
                    "UPDATE claim_items SET damage_kind = ?", "UPDATE claim_assignments SET policy_id = ?",
                    "UPDATE claim_item_assessments SET outcome = ?"):
            with self.subTest(sql=sql), closing(store.open_store()) as db, self.assertRaises(sqlite3.IntegrityError):
                db.execute(sql, ("not_insured",))
        self.assertEqual(store.claim_details(claim["id"])["outcome"], "insured")


class ListTests(ClaimCase):
    def test_newest_first_with_search_and_limit(self):
        claims = [self.report(text=f"Nummer {i}") for i in range(3)]
        with patch("backend.database.claim_store.SHOWN_CLAIMS", 2):
            page = store.list_claims()
        self.assertEqual(([c["number"] for c in page["claims"]], page["total"]), ([claims[2]["number"], claims[1]["number"]], 3))
        self.assertEqual(store.list_claims(claims[0]["number"])["total"], 1)
        self.assertEqual(store.list_claims(self.pid)["total"], 3)
        for nothing in ("%", "_", "SCH-1900", "'"):
            self.assertEqual(store.list_claims(nothing)["total"], 0, nothing)


class PrivacyTests(ClaimCase):
    begins_in = -100

    def test_disclosure_contains_the_report_without_notes_and_third_parties(self):
        claim = self.report(50, claimant="Nora Nachbarin")
        store.add_claim_note(claim["id"], "Rückruf bei Zeugin Zoe", "tester")
        self.assign(claim, 51, reason="Zeugin Zoe nennt anderen Tag")
        result = str(store.disclose(self.ada, "Anfrage", "tester"))
        self.assertIn(TEXT, result)
        for hidden in ("Nora", "Zoe"):
            self.assertNotIn(hidden, result)

    def test_open_claim_blocks_erasure(self):
        self.report(50)
        with self.at(self.day(101)):
            store.cancel(self.pid, self.day(140), reason="customer_request")
        with closing(store.open_store()) as db:
            unit = next(u for u in retention.customer_units(db, self.ada, self.day(6000)) if u.kind == "contract")
        self.assertEqual(unit.blocked, "Offener Schaden")

    def test_erasure_overwrites_all_texts(self):
        from backend.modules.customers.privacy import inventory
        claim = self.report(50, claimant="Nora Nachbarin", location="Hinterhof")
        self.item(claim)
        store.supplement_claim(claim["id"], "Ergänzter Hergang", "tester")
        store.add_claim_note(claim["id"], "Geheime Notiz", "tester")
        self.assign(claim, 51, reason="Persönlicher Grund")
        with closing(store.open_store()) as db, db:
            inventory.erase(db, inventory.subject(db, [self.ada], self.pid), ("contract",))
        left = str([self.rows(f"SELECT * FROM {t}") for t in (
            "claims", "claim_statements", "claim_items", "claim_assignments", "claim_item_assessments", "claim_notes", "documents")])
        for text in (TEXT, "Nora", "Hinterhof", "Hergang", "Geheime", "Persönlicher", "Teil 1", "Nachgemeldet"):
            self.assertNotIn(text, left)
        self.assertEqual(self.rows("SELECT outcome FROM claim_item_assessments")[0]["outcome"], "insured")

    def test_restricted_processing_blocks_entries(self):
        claim = self.report(50)
        with patch("backend.modules.customers.privacy.measures.active", return_value={"id": 1}):
            for action in (lambda: self.report(51), lambda: store.add_claim_note(claim["id"], "x", "tester"),
                           lambda: store.supplement_claim(claim["id"], "x", "tester"), lambda: self.assign(claim), lambda: self.item(claim)):
                with self.assertRaisesRegex(ValueError, "eingeschränkt"):
                    action()


class RouteTests(ClaimCase):
    def setUp(self):
        super().setUp()
        self.customer = dict(USERS["customer"], customer_id=self.ada)
        self.body = {"policy_id": self.pid, "occurred_on": self.day(100), "description": TEXT,
                     "items": [{"damage_kind": "property_damage", "description": "Vase"}]}

    def test_customer_reports_and_sees_no_internal_details(self):
        answer = request("/api/customer/claims", self.body, self.customer)
        self.assertEqual(answer.status, 200, answer.json())
        claim = answer.json()["claim"]
        store.add_claim_note(claim["id"], "Interner Verdacht", "tester")
        self.assign(claim, 101, reason="Interne Begründung")
        url = "/api/customer/claims/" + claim["id"]
        added = request(url + "/statements", {"description": "Foto liegt vor"}, self.customer).json()["claim"]
        self.assertEqual([s["kind"] for s in added["statements"]], ["report", "supplement"])
        more = request(url + "/items", {"damage_kind": "personal_injury", "description": "Schnitt"}, self.customer).json()["claim"]
        self.assertEqual([i["position"] for i in more["items"]], [1, 2])
        for answer in (request(url, user=self.customer), request("/api/customer/claims", user=self.customer)):
            text = answer.wfile.getvalue().decode()
            self.assertIn(claim["number"], text)
            for hidden in ("Interner Verdacht", "Interne Begründung", "tester", "notes", "assignment", "coverage_limit"):
                self.assertNotIn(hidden, text)

    def test_claims_of_others_are_not_reachable(self):
        with self.at(self.day(0)):
            stranger = store.submit(OTHER_RISK, calculate_demo(OTHER_RISK),
                                    self.day(0), customer=BERTA)["customer_id"]
        other = dict(USERS["customer"], customer_id=stranger)
        url = "/api/customer/claims/" + self.report()["id"]
        self.assertEqual(request(url, user=other).status, 404)
        self.assertEqual(request("/api/customer/claims/unbekannt", user=other).status, 404)
        self.assertEqual(request(url + "/statements", {"description": "x"}, other).status, 404)
        self.assertEqual(request(url + "/items", self.body["items"][0], other).status, 404)
        self.assertEqual(request("/api/customer/claims", user=other).json()["claims"], [])
        self.assertEqual(request("/api/customer/claims", self.body, other).status, 400)
        self.assertEqual(self.count("claim_statements"), 1)

    def test_internal_actions_need_the_internal_area(self):
        claim = self.report()
        for path, body in (("notes", {"text": "x"}), ("assignment", {"policy_id": self.pid, "occurred_on": self.day(3),
                                                                     "damage_kinds": {"1": "key_loss"}, "reason": "x"})):
            self.assertEqual(request(f"/api/customer/claims/{claim['id']}/{path}", body, self.customer).status, 404)
            self.assertEqual(request(f"/api/internal/claims/{claim['id']}/{path}", body, self.customer).status, 403)
            self.assertEqual(request(f"/api/internal/claims/{claim['id']}/{path}", body, USERS["internal"]).status, 200)
        self.assertEqual(request("/api/internal/claims?search=SCH", user=USERS["internal"]).json()["total"], 1)
        self.assertEqual(request("/api/internal/claims", dict(self.body, customer_id="x"), USERS["internal"]).status, 400)


class CatalogTests(unittest.TestCase):
    def test_rules_need_their_events_and_unique_kinds(self):
        kind = ClaimKind("a", "A", "private-liability")
        with self.assertRaises(ValueError):
            ClaimRules("v", (kind, kind))
        events = DEMO_VERSION.business_events
        with self.assertRaisesRegex(ValueError, "Schadenregel"):
            replace(DEMO_VERSION, business_events=replace(events, codes=tuple(c for c in events.codes if c != "claim_report")))

    def test_claim_events_are_no_way_to_end_a_contract(self):
        with self.assertRaises(ValueError):
            DEMO_VERSION.business_events.resolve("claim_report", "customer")

    def test_every_covered_kind_has_a_limit_where_the_tariff_contains_it(self):
        contents = {c.id for c in EXTENDED_DEMO_VERSION.contents}
        self.assertLessEqual({k.coverage_id for k in EXTENDED_DEMO_VERSION.claim_rules.kinds}, contents)

    def test_no_step_depends_on_the_planned_analysis(self):
        steps = next(p for p in PROCESSES if p.id == "claim-handling").steps
        self.assertIn("analysis", {s.id for s in steps})
        self.assertFalse([s.id for s in steps if "analysis" in s.depends_on])


if __name__ == "__main__":
    unittest.main()
