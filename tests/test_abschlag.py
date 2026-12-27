"""Abschläge nach § 14 Abs. 2 VVG: Verlangen, Entscheidung, Auszahlung und Anrechnung."""
import sqlite3
import unittest
from contextlib import closing

from api_client import USERS, request
from test_schadenzahlung import PaymentCase
import reasons
from backend.database import applications as store
from backend.modules.claims import advances
from backend.modules.policies.periods import months_later
from business_time import today


class AdvanceCase(PaymentCase):
    """Gemeldet wird heute, der Abschlag folgt nach mehr als einem Monat."""
    def later(self, days=40):
        return self.at(str(today().fromordinal(today().toordinal() + days)))

    def requested(self, *kinds, days=40, **more):
        claim = self.confirmed(self.reviewed(*kinds, **more))
        with self.later(days):
            return store.request_claim_advance(claim["id"], "kunde", customer_id=self.ada) and store.claim_details(claim["id"])

    def grant(self, claim, amount="30.00", position=1, actor="anna", days=40):
        with self.later(days):
            return reasons.answer_claim_advance(claim["id"], claim["advance"]["request"]["id"], "granted", "Kostenvoranschlag", actor,
                                              [{"position": position, "assessment_id": claim["items"][position - 1]["assessment_id"], "amount": amount}])

    def refuse(self, claim, ground="customer_delay", reason="Belege fehlen", actor="anna"):
        with self.later():
            return reasons.answer_claim_advance(claim["id"], claim["advance"]["request"]["id"], "refused", reason, actor, ground=ground)


class RequestTests(AdvanceCase):
    def test_only_after_a_full_month_and_once(self):
        claim = self.report()
        first = months_later(today(), 1).toordinal() + 1 - today().toordinal()
        with self.later(first - 1):
            self.assertFalse(store.claim_details(claim["id"])["advance"]["possible"])
            with self.assertRaisesRegex(ValueError, "einen Monat"):
                store.request_claim_advance(claim["id"], "kunde", customer_id=self.ada)
        with self.later(first):
            self.assertTrue(store.claim_details(claim["id"], customer_id=self.ada)["advance"]["possible"])
            result = store.request_claim_advance(claim["id"], "kunde", customer_id=self.ada)
            self.assertIsNotNone(result["advance"]["request"])
            with self.assertRaisesRegex(ValueError, "bereits verlangt"):
                store.request_claim_advance(claim["id"], "kunde", customer_id=self.ada)
            self.assertEqual([entry["claim_id"] for entry in store.list_claims()["advance_requests"]], [claim["id"]])

    def test_nothing_open_means_no_advance(self):
        decided, uninsured = self.decided(), self.report(-1, text="Zu früh")
        with self.later():
            for claim in (decided, uninsured):
                with self.assertRaisesRegex(ValueError, "nicht in Betracht"):
                    store.request_claim_advance(claim["id"], "anna")

    def test_a_final_decision_settles_the_request(self):
        claim = self.requested()
        with self.later():
            claim = self.decide(claim)
            self.assertIsNone(claim["advance"]["request"])
            self.assertEqual(store.list_claims()["advance_requests"], [])
            with self.assertRaisesRegex(ValueError, "nicht mehr offen"):
                reasons.answer_claim_advance(claim["id"], 1, "refused", "x", "anna", ground="no_minimum")


class AnswerTests(AdvanceCase):
    def test_advance_is_paid_and_counted_towards_the_final_benefit(self):
        claim = self.grant(self.requested())
        item = claim["items"][0]
        self.assertEqual((claim["status"], item["decision"], item["advance"]["amount"], item["payable"]), ("in_review", None, "30.00", "30.00"))
        self.assertIn("voraussichtlich mindestens", self.letters()[-1]["content"])
        with self.later():
            claim = self.propose(claim)
            with self.assertRaisesRegex(ValueError, "zweite Person"):
                self.approve(claim, "anna")
            claim = self.approve(claim)
            self.assertEqual((claim["status"], self.money(claim)), ("in_review", ("30.00", "0.00", "0.00")))
            self.assertIn("Das ist ein Abschlag", self.letters()[-1]["content"])
            claim = self.decide(claim)
            self.assertEqual((claim["status"], self.money(claim)), ("decided", ("30.00", "50.50", "0.00")))

    def test_lower_final_benefit_is_reclaimed(self):
        claim = self.grant(self.requested())
        with self.later():
            claim = self.approve(self.propose(claim))
            claim = self.redecide(claim, amount="20")
        self.assertEqual(self.money(claim), ("30.00", "0.00", "10.00"))

    def test_further_advance_must_be_higher(self):
        claim = self.grant(self.requested())
        with self.later():
            claim = store.request_claim_advance(claim["id"], "anna")
        for amount in ("30.00", "10"):
            with self.assertRaisesRegex(ValueError, "höher"):
                self.grant(claim, amount)
        claim = self.grant(claim, "45")
        self.assertEqual(self.money(claim), ("0.00", "45.00", "0.00"))
        self.assertEqual([entry["outcome"] for entry in claim["advance_requests"]], ["granted", "granted"])

    def test_refusal_names_the_ground_and_keeps_the_claim_open(self):
        claim = self.refuse(self.requested())
        self.assertEqual((claim["status"], claim["items"][0]["advance"], claim["advance_requests"][0]["ground"]), ("in_review", None, "customer_delay"))
        letter = self.letters()[-1]["content"]
        self.assertIn(advances.GROUNDS["customer_delay"], letter)
        self.assertIn("Belege fehlen", letter)
        with self.later():
            self.assertTrue(store.claim_details(claim["id"])["advance"]["possible"])

    def test_invalid_answers_store_nothing(self):
        claim = self.requested("property_damage", "property_damage")
        number, item = claim["advance"]["request"]["id"], claim["items"][0]
        good = {"position": 1, "assessment_id": item["assessment_id"], "amount": "10"}
        with self.later():
            for outcome, reason, items, ground, actor in (
                    ("granted", "x", [good], None, "bernd"), ("granted", "x", [], None, "anna"), ("granted", " ", [good], None, "anna"),
                    ("granted", "x", [good, good], None, "anna"), ("granted", "x", [dict(good, amount="0")], None, "anna"),
                    ("granted", "x", [dict(good, position=3)], None, "anna"), ("granted", "x", [dict(good, assessment_id=0)], None, "anna"),
                    ("granted", "x", [dict(good, amount="99999999")], None, "anna"), ("granted", "x", [good], "no_minimum", "anna"),
                    ("refused", "x", None, None, "anna"), ("refused", "x", None, "keine Lust", "anna"), ("refused", "x", [good], "no_minimum", "anna"),
                    ("vielleicht", "x", None, None, "anna")):
                with self.subTest(outcome=outcome, items=items, ground=ground, actor=actor), self.assertRaises(ValueError):
                    reasons.answer_claim_advance(claim["id"], number, outcome, reason, actor, items, ground)
        self.assertEqual((self.count("claim_decisions"), self.count("claim_advance_answers")), (0, 0))

    def test_customer_cannot_object_to_an_advance_as_a_decision(self):
        claim = self.grant(self.requested())
        self.assertEqual(claim["decisions"][0]["label"], "Abschlag")
        with self.later():
            before = store.disputable_decisions(self.ada)
            self.redecide(claim, amount="40")
            after = store.disputable_decisions(self.ada)
        self.assertNotIn("claim_decision", str(before))
        self.assertIn("claim_decision", str(after))


class StorageTests(AdvanceCase):
    def test_records_are_final_and_an_advance_needs_a_request(self):
        claim = self.grant(self.requested())
        with closing(store.open_store()) as db:
            for sql in ("UPDATE claim_advance_requests SET claim_id = 'x'", "UPDATE claim_advance_answers SET outcome = 'refused'", "UPDATE claim_decisions SET advance = 0"):
                with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
            with self.assertRaisesRegex(sqlite3.IntegrityError, "needs a request"):
                db.execute("INSERT INTO claim_decisions (assessment_id, outcome, amount, currency, reason, recorded_by, recorded_at, effective_at, advance) "
                           "SELECT assessment_id, 'partial', '1.00', 'EUR', 'x', 'x', recorded_at, effective_at, 1 FROM claim_decisions LIMIT 1")
        self.assertEqual(claim["items"][0]["advance"]["amount"], "30.00")

    def test_routes(self):
        claim = self.confirmed(self.reviewed())
        customer = dict(USERS["customer"], customer_id=self.ada)
        with self.later():
            path = f"claims/{claim['id']}/"
            self.assertEqual(request(f"/api/customer/{path}advance-request", {}, dict(customer, customer_id="fremd")).status, 404)
            asked = request(f"/api/customer/{path}advance-request", {}, customer)
            self.assertEqual(asked.status, 200, asked.wfile.getvalue())
            body = {"request_id": asked.json()["claim"]["advance"]["request"]["id"], "outcome": "refused", "ground": "no_minimum",
                    "reason": reasons.free("Gutachten fehlt")}
            self.assertEqual(request(f"/api/customer/{path}advance-decision", body, customer).status, 404)
            store.start_claim_review(claim["id"], "internal")
            body["preparation"] = reasons.of_claim(claim["id"])["fingerprint"]
            done = request(f"/api/internal/{path}advance-decision", body, USERS["internal"])
            self.assertEqual(done.status, 200, done.wfile.getvalue())
            own = request(f"/api/customer/claims/{claim['id']}", None, customer).json()["claim"]
        self.assertNotIn("advance_requests", own)


if __name__ == "__main__":
    unittest.main()
