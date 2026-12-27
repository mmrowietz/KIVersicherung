"""Schadendialog, Zuordnung zu Leistungen und Zahlungsverzug in der Deckungsprüfung."""
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

from api_client import USERS, request
from business_time import today
from demo_customers import DEMO_CUSTOMER
from test_angebote import INPUTS, OfferCase
from dunning_case import as_later_premium, dun
from test_schadenentscheidung import DecisionCase
from test_vorgangspfade import ahead
import reasons
from backend.database import applications as store
from backend.database.migrations import v041_claim_coverages
from backend.modules.claims import coverage, dialogue
from backend.modules.customers.privacy import inventory
from backend.modules.products import catalog
from backend.modules.products.coverage_features import FEATURES
from backend.modules.products.demo_tariff import DEMO_VERSION, DETAILED_DEMO_VERSION as NEW
from backend.processes.policy_issuance import service as issuance

DAY = str(today())
VASE = {"damage_type": "property", "causer": "insured", "claimant": "third_party", "object": "third_party", "activity": "private",
        "vehicle": "no", "intent": "no"}
RENTED = dict(VASE, object="rented_room", wear="no")


class RuleTests(unittest.TestCase):
    def finding(self, facts, stated="property_damage", version=NEW):
        kind, finding = coverage.by_facts(version, facts, (stated,), [])
        return kind, finding["outcome"], [c["coverage_id"] for c in finding["coverages"]], " ".join(finding["reasons"])

    def test_clear_cases_are_assigned_to_the_matching_benefit(self):
        for facts, stated, kind in ((VASE, "property_damage", "property_damage"), (RENTED, "property_damage", "rental_damage"),
                                    (dict(RENTED, object="borrowed"), "borrowed_item", "borrowed_item"),
                                    (dict(VASE, activity="favour"), "property_damage", "favour_damage"),
                                    (dict(VASE, causer="young_child"), "property_damage", "child_damage"),
                                    (dict(VASE, damage_type="injury"), "personal_injury", "personal_injury"),
                                    (dict(VASE, damage_type="loss", object="private_key"), "key_loss", "key_loss"),
                                    (dict(VASE, damage_type="loss", object="work_key", activity="professional"), "key_loss", "work_key_loss"),
                                    ({"damage_type": "property", "causer": "other", "claimant": "insured", "activity": "private", "enforceable_title": "yes", "vehicle": "no"}, "bad_debt", "bad_debt")):
            with self.subTest(kind):
                self.assertEqual(self.finding(facts, stated)[:2], (kind, "assigned"))

    def test_adverse_or_unclear_cases_go_to_a_person(self):
        for facts, stated, reason in ((dict(VASE, intent="yes"), "property_damage", "vorsätzlich"), (dict(VASE, vehicle="yes"), "property_damage", "Fahrzeugen"),
                                      (dict(RENTED, wear="yes"), "rental_damage", "Abnutzung"), (dict(VASE, claimant="household"), "property_damage", "Haushalt"),
                                      (dict(VASE, activity="professional"), "property_damage", "Beruf"), (dict(VASE, intent="unknown"), "property_damage", "Nicht bekannt: Vorsatz"),
                                      (VASE, "personal_injury", "passen nicht zur gemeldeten"), ({}, "property_damage", "Nicht bekannt")):
            with self.subTest(reason):
                _, outcome, ids, reasons = self.finding(facts, stated)
                self.assertEqual((outcome, len(ids)), ("review", 1))
                self.assertIn(reason, reasons)

    def test_two_benefits_cover_and_the_more_specific_one_leads(self):
        broad = replace(NEW.contents[0], id="general", requires=tuple(c for c in NEW.contents[0].requires if c.feature not in ("object", "activity")))
        version = replace(NEW, contents=(broad, *NEW.contents[1:]), claim_rules=replace(NEW.claim_rules, kinds=(
            replace(NEW.claim_rules.kinds[0], coverage_id="general"), *NEW.claim_rules.kinds[1:])))
        kind, outcome, ids, _ = self.finding(RENTED, version=version)
        self.assertEqual((kind, outcome, ids), ("rental_damage", "assigned", ["rental-damage", "general"]))
        rental = next(item for item in NEW.contents if item.id == "rental-damage")
        version = replace(NEW, contents=tuple(replace(item, requires=rental.requires, exclusions=()) if item.id == "borrowed-items" else item
                                              for item in NEW.contents))
        self.assertIn("gleich spezielle", self.finding(RENTED, version=version)[3])

    def test_questions_ask_only_what_still_matters(self):
        def path(facts):
            asked, given = [], {}
            while question := dialogue.next_question(NEW, given):
                asked.append(question.feature)
                given[question.feature] = facts.get(question.feature, "unknown")
            return asked
        self.assertEqual(path(VASE), ["damage_type", "causer", "claimant", "object", "activity", "vehicle", "intent"])
        self.assertIn("wear", path(RENTED))
        self.assertNotIn("place", path(RENTED))
        self.assertEqual(path({"damage_type": "financial", "causer": "other"})[:2], ["damage_type", "causer"])
        self.assertIsNone(dialogue.next_question(NEW, {"damage_type": "financial", "causer": "other"}))
        self.assertEqual(set(dialogue.QUESTIONS), set(FEATURES))


class DialogueCase(OfferCase):
    def claim(self, kind="property_damage", version="demo-4", **more):
        issuance.submit({"inputs": INPUTS, "effective_at": DAY, "customer": DEMO_CUSTOMER, "product": NEW.product.id, "version": version})
        policy, = store.list_policies()
        self.policy_id, self.customer_id = policy["id"], policy["customer_id"]
        return store.report_claim(policy["id"], {"occurred_on": DAY, "description": "Testfall", "items": [
            {"damage_kind": kind, "description": "Teil", **more}]}, "anna")

    def answer(self, claim, facts, customer=False, finish=True):
        """Beantwortet jede gestellte Frage wie ein Kunde."""
        own = {"customer_id": self.customer_id} if customer else {}
        while question := claim["items"][0]["dialogue"]["next"]:
            claim = store.answer_claim_question(claim["id"], 1, question["question"], facts[question["question"]], "kunde", **own)
        return store.complete_claim_dialogue(claim["id"], 1, "kunde", **own) if finish else claim

    def confirm(self, claim, coverages, reason="Geprüft", actor="anna"):
        return store.confirm_claim_coverage(claim["id"], 1, claim["items"][0]["assessment_id"], coverages, reason, actor)

    def pay(self, claim, amount="80.00"):
        return reasons.decide_claim(claim["id"], [{"position": 1, "assessment_id": claim["items"][0]["assessment_id"], "outcome": "full", "amount": amount, "reason": "Belegt"}], "anna")

    def execute(self, sql, *params):
        with closing(store.open_store()) as db, db:
            db.execute(sql, params)

    def rows(self, sql):
        with closing(store.open_store()) as db:
            return [dict(row) for row in db.execute(sql)]


class DialogueTests(DialogueCase):
    def test_without_dialogue_a_person_confirms_before_a_benefit(self):
        claim = store.start_claim_review(self.claim()["id"], "anna")
        item = claim["items"][0]
        self.assertEqual((item["outcome"], item["finding"]["outcome"]), ("insured", "review"))
        with self.assertRaisesRegex(ValueError, "Zuordnung bestätigen"):
            self.pay(claim)
        with self.assertRaisesRegex(ValueError, "selbst in Prüfung"):
            self.confirm(claim, ["property-damage"], actor="bernd")
        confirmed = self.confirm(claim, ["property-damage", "favours"])
        self.assertEqual([c["coverage_id"] for c in confirmed["items"][0]["finding"]["coverages"]], ["property-damage", "favours"])
        paid = self.pay(confirmed)["items"][0]
        self.assertEqual((paid["decision"]["amount"], paid["coverage_id"], paid["payable"]), ("80.00", "property-damage", "80.00"))

    def test_clear_dialogue_assigns_without_staff(self):
        claim = self.answer(self.claim(), RENTED, customer=True)
        item = claim["items"][0]
        self.assertEqual((item["damage_kind"], item["coverage_check"]), ("rental_damage", {
            "outcome": "assigned", "label": "Zugeordnet", "coverages": ["Schäden an gemieteten Räumen"]}))
        self.assertNotIn("finding", item)
        inside = store.start_claim_review(claim["id"], "anna")
        self.assertEqual((inside["items"][0]["coverage_id"], inside["items"][0]["finding"]["basis"], inside["items"][0]["changed"]), ("rental-damage", "dialogue", None))
        self.assertEqual(self.pay(inside)["items"][0]["decision"]["amount"], "80.00")
        letters = self.rows("SELECT title, content FROM documents WHERE kind = 'claim' ORDER BY rowid")
        self.assertIn("Geprüfte Leistung", letters[1]["title"])

    def test_transcript_keeps_every_answer_and_the_exact_words(self):
        claim, words = self.claim(), "  Die Vase\n stand »schief«  "
        claim = store.answer_claim_question(claim["id"], 1, "damage_type", "loss", "kunde", words)
        claim = store.answer_claim_question(claim["id"], 1, "damage_type", "loss", "kunde", words)  # doppelt gesendet
        claim = store.answer_claim_question(claim["id"], 1, "damage_type", "property", "kunde")
        entries = claim["items"][0]["dialogue"]["entries"]
        self.assertEqual([(e["answer"], e["content"]) for e in entries], [("loss", words), ("property", None)])
        self.assertEqual((entries[0]["question_text"], entries[0]["tree"], entries[0]["features"]), ("Was ist passiert?", "schadendialog-v1", "deckungsmerkmale-v1"))
        for sql in ("UPDATE claim_dialogue_entries SET answer = 'injury'", "DELETE FROM claim_dialogue_entries", "UPDATE claim_item_findings SET outcome = 'assigned'"):
            with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                self.execute(sql)

    def test_dialogue_can_pause_and_wrong_input_changes_nothing(self):
        claim = self.claim()
        for question, value, text in (("intent", "no", None), ("damage_type", "x", None), (None, "no", None), ("damage_type", "property", 5), ("damage_type", "property", "x" * 2001)):
            with self.subTest(question=question), self.assertRaises(ValueError):
                store.answer_claim_question(claim["id"], 1, question, value, "kunde", text)
        with self.assertRaisesRegex(ValueError, "zuerst die Fragen"):
            store.complete_claim_dialogue(claim["id"], 1, "kunde")
        store.answer_claim_question(claim["id"], 1, "damage_type", "property", "kunde")
        with self.assertRaisesRegex(ValueError, "alle Fragen"):
            store.complete_claim_dialogue(claim["id"], 1, "kunde")
        again = store.claim_details(claim["id"])["items"][0]
        self.assertEqual((again["dialogue"]["status"], again["dialogue"]["next"]["question"], again["finding"]["basis"]), ("open", "causer", "kind"))
        self.assertEqual(len(self.rows("SELECT * FROM claim_item_assessments")), 1)

    def test_correction_after_completion_counts_once_completed_again(self):
        claim = self.answer(self.claim(), VASE)
        claim = store.answer_claim_question(claim["id"], 1, "intent", "yes", "kunde")
        self.assertEqual(claim["items"][0]["finding"]["outcome"], "assigned")
        claim = store.complete_claim_dialogue(claim["id"], 1, "kunde")
        self.assertEqual((claim["items"][0]["finding"]["outcome"], claim["items"][0]["outcome"]), ("review", "insured"))
        with self.assertRaisesRegex(ValueError, "keine neuen"):
            store.complete_claim_dialogue(claim["id"], 1, "kunde")

    def test_new_answers_during_the_review_are_announced(self):
        claim = store.start_claim_review(self.claim()["id"], "anna")
        self.assertTrue(self.answer(claim, VASE) and store.claim_details(claim["id"])["new_information"] is False)
        claim = store.answer_claim_question(claim["id"], 1, "intent", "unknown", "kunde", customer_id=self.customer_id)
        self.assertNotIn("new_information", store.complete_claim_dialogue(claim["id"], 1, "kunde", customer_id=self.customer_id))
        self.assertTrue(store.claim_details(claim["id"])["new_information"])

    def test_person_can_refuse_cover_and_the_contract_state_stays_comparable(self):
        claim = store.start_claim_review(self.answer(self.claim(), dict(VASE, intent="yes"))["id"], "anna")
        claim = self.confirm(claim, [], "Vorsatz eingeräumt")
        item = claim["items"][0]
        self.assertEqual((item["outcome"], item["coverage_id"], item["changed"], item["reserve"]["amount"]), ("not_insured", None, None, "0.00"))
        with self.assertRaisesRegex(ValueError, "kein Versicherungsschutz"):
            self.pay(claim)
        with self.assertRaisesRegex(ValueError, "bereits gespeichert"):
            self.confirm(claim, [], "Vorsatz eingeräumt")
        own = store.claim_details(claim["id"], customer_id=self.customer_id)["items"][0]
        self.assertNotIn("Vorsatz eingeräumt", str(own))
        self.assertEqual(self.confirm(claim, ["property-damage"], "Doch versichert")["items"][0]["outcome"], "insured")

    def test_estimate_above_the_limit_needs_a_person(self):
        facts = dict(RENTED, object="borrowed")
        item = self.answer(self.claim("borrowed_item", estimated_amount="60000"), facts)["items"][0]
        self.assertEqual((item["finding"]["outcome"], len(item["finding"]["reasons"])), ("review", 1))
        self.assertIn("Grenze der führenden Leistung", item["finding"]["reasons"][0])

    def test_no_dialogue_for_older_tariffs_or_after_a_decision(self):
        claim = self.claim(version="demo-2")
        self.assertEqual((claim["items"][0]["finding"]["outcome"], claim["items"][0]["dialogue"]["available"]), ("assigned", False))
        with self.assertRaisesRegex(ValueError, "kein Dialog möglich"):
            store.answer_claim_question(claim["id"], 1, "damage_type", "property", "kunde")

    def test_decided_items_keep_their_decision(self):
        claim = self.pay(store.start_claim_review(self.answer(self.claim(), VASE)["id"], "anna"))
        with self.assertRaisesRegex(ValueError, "kein Dialog möglich"):
            store.answer_claim_question(claim["id"], 1, "intent", "yes", "kunde")
        self.assertEqual(store.claim_details(claim["id"])["items"][0]["decision"]["amount"], "80.00")

    def test_routes_check_owner_and_role(self):
        claim = self.claim()
        body = {"position": 1, "question": "damage_type", "answer": "property"}
        own = dict(USERS["customer"], customer_id=self.customer_id)
        path = f"/api/customer/claims/{claim['id']}/dialogue"
        self.assertEqual(request(path, body, user=dict(own, customer_id="fremd")).status, 404)
        answered = request(path, body, user=own)
        self.assertIn(answered.status, (200, 201))
        self.assertNotIn("recorded_by", answered.json()["claim"]["items"][0]["dialogue"]["entries"][0])
        self.assertEqual(request(f"/api/customer/claims/{claim['id']}/coverages", {}, user=own).status, 404)

    def test_erasure_covers_transcript_and_reasons(self):
        claim = self.claim()
        store.answer_claim_question(claim["id"], 1, "damage_type", "property", "kunde", "Geheimer Hergang")
        self.confirm(store.start_claim_review(claim["id"], "anna"), ["property-damage"], "Geheime Begründung")
        told = str(store.disclose(self.customer_id, "Anfrage", "anna", ()))
        self.assertIn("Geheimer Hergang", told)
        self.assertNotIn("Geheime Begründung", told)
        for table, column in (("claim_dialogue_entries", "content"), ("claim_item_findings", "reason")):
            entry = next(item for item in inventory.TABLES if item.name == table)
            self.assertEqual(entry.personal[column], inventory.ERASED)
        with closing(store.open_store()) as db, db:
            inventory.erase(db, inventory.subject(db, [self.customer_id], self.policy_id), ("contract",))
            left = "".join(db.iterdump())
        self.assertNotIn("Geheim", left)


class StorageTests(DialogueCase):
    def test_database_rejects_an_item_without_finding(self):
        self.claim()
        copy = "INSERT INTO claim_item_assessments ({0}) SELECT {1} FROM claim_item_assessments LIMIT 1"
        columns = [row["name"] for row in self.rows("SELECT name FROM pragma_table_info('claim_item_assessments')") if row["name"] != "id"]
        for value in ("NULL", "'fehlt'"):
            with self.subTest(value), self.assertRaises(sqlite3.IntegrityError):
                self.execute(copy.format(", ".join(columns), ", ".join(value if name == "finding_id" else name for name in columns)))
        self.assertEqual(len(self.rows("SELECT * FROM claim_item_assessments")), 1)

    def test_existing_claims_receive_their_former_result(self):
        claim = self.claim(version="demo-2")
        with closing(store.open_store()) as db, db:
            db.execute("DROP TRIGGER claim_item_findings_stay"), db.execute("DROP TRIGGER claim_item_coverages_stay"), db.execute("DROP TRIGGER claim_assessment_finding_is_final")
            db.execute("PRAGMA defer_foreign_keys = ON")
            db.execute("UPDATE claim_item_assessments SET finding_id = NULL")
            db.execute("DELETE FROM claim_item_findings"), db.execute("DELETE FROM claim_item_coverages")
            v041_claim_coverages.apply(db)
        item = store.claim_details(claim["id"])["items"][0]
        self.assertEqual((item["finding"]["outcome"], item["finding"]["basis"], item["finding"]["coverages"][0]["coverage_id"]), ("assigned", "kind", "private-liability"))


class ArrearsTests(DecisionCase):
    def test_claim_after_the_last_reminder_goes_to_a_person(self):
        dun(ahead(-180), ahead(-160))
        before, after = self.report(5), self.report(150, text="Später")
        self.assertEqual(before["items"][0]["finding"]["outcome"], "assigned")
        self.assertEqual((after["items"][0]["outcome"], after["items"][0]["finding"]["outcome"]), ("insured", "review"))
        self.assertIn("§ 37", after["items"][0]["finding"]["reasons"][0])
        self.assertIn("§ 37", after["first_premium_note"])
        self.assertIsNone(before["first_premium_note"])
        self.assertNotIn("§ 37", str(store.claim_details(after["id"], customer_id=self.ada)))

    def test_later_premium_names_the_other_provision(self):
        as_later_premium(self)
        dun(ahead(-180), ahead(-160))
        claim = self.report(150)
        self.assertIn("§ 38", claim["items"][0]["finding"]["reasons"][0])
        self.assertIsNone(claim["first_premium_note"])


if __name__ == "__main__":
    unittest.main()
