"""Pauschale Schadenreserven je Teilschaden."""
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from decimal import Decimal as D
from unittest.mock import patch

from api_client import USERS, request
from test_schadenentscheidung import DecisionCase
from backend.database import applications as store
from backend.modules.claims import reserves
from backend.modules.products.claim_reserves import METHODS, LineReserves
from backend.modules.products.demo_tariff import DEMO_VERSION, EXTENDED_DEMO_VERSION


class ReserveTests(DecisionCase):
    def amounts(self, claim):
        return [(i["reserve"]["amount"], i["reserve"]["basis"]) for i in store.claim_details(claim["id"])["items"]]

    def test_report_builds_a_flat_reserve_per_item(self):
        claim = self.report(100, "property_damage", "personal_injury", "financial_loss", "key_loss", estimated_amount="5")
        self.assertEqual(self.amounts(claim), [("1500.00", "estimate"), ("10000.00", "estimate"), ("3000.00", "estimate"),
                                               ("0.00", "not_insured")])
        self.assertEqual({(r["method"], r["ruleset"]) for r in claim["reserves"]}, {("flat", "phv-reserve-demo-v1")})
        self.assertEqual(self.amounts(self.item(claim))[-1], ("1500.00", "estimate"))
        self.assertEqual(store.list_claims()["reserve_totals"], [{"currency": "EUR", "amount": "16000.00"}])

    def test_uninsured_day_needs_no_reserve_until_it_is_corrected(self):
        claim = self.report(-1)
        self.assertEqual(self.amounts(claim), [("0.00", "not_insured")])
        claim = self.assign(claim, 5, kinds={"1": "personal_injury"})
        self.assertEqual([r["amount"] for r in claim["reserves"]], ["0.00", "10000.00"])

    def test_decision_replaces_the_estimate_and_history_stays(self):
        claim = self.reviewed("property_damage", "property_damage")
        self.assertEqual(len(claim["reserves"]), 2)
        claim = self.decide(claim, self.entry(claim), self.entry(claim, 2, "rejected"))
        self.assertEqual(self.amounts(claim), [("80.50", "decision"), ("0.00", "no_benefit")])
        self.assertEqual(len(claim["reserves"]), 4)
        self.assertEqual(self.amounts(self.assign(claim)), [("1500.00", "estimate")] * 2)

    def test_product_version_of_the_loss_day_can_override_the_line(self):
        rules = replace(DEMO_VERSION.reserve_rules, version="v2", overrides=(("property_damage", D("99.90")),))
        with patch.dict("backend.modules.products.catalog.VERSIONS",
                        {("phv-demo", "demo-2"): replace(DEMO_VERSION, reserve_rules=rules)}):
            claim = self.report(100, "property_damage", "personal_injury")
        self.assertEqual([r["amount"] for r in claim["reserves"]], ["99.90", "10000.00"])
        self.assertEqual({r["ruleset"] for r in claim["reserves"]}, {"v2"})

    def test_older_claims_get_a_reserve_with_the_next_event(self):
        with patch("backend.modules.claims.repository.reserve"):
            claim = self.report()
        self.assertEqual((claim["items"][0]["reserve"], claim["reserves"]), (None, []))
        self.assertEqual(self.amounts(self.review(claim)), [("1500.00", "estimate")])

    def test_a_failing_reserve_stores_no_claim(self):
        with patch("backend.modules.claims.repository.reserve", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.report()
        self.assertEqual(self.count("claims"), 0)

    def test_reserves_stay_internal(self):
        customer = dict(USERS["customer"], customer_id=self.ada)
        claim = self.report()
        for path in ("/api/customer/claims", f"/api/customer/claims/{claim['id']}"):
            text = request(path, user=customer).wfile.getvalue().decode()
            self.assertNotIn("reserve", text)
            self.assertNotIn("1500", text)
        self.assertNotIn("1500", self.letters()[0]["content"])
        disclosed = str(store.disclose(self.ada, "Anfrage", "tester"))
        self.assertIn("Reserven für Teilschäden", disclosed)
        self.assertNotIn("1500.00", disclosed)

    def test_recorded_reserves_cannot_be_rewritten(self):
        self.report()
        with closing(store.open_store()) as db, self.assertRaisesRegex(sqlite3.IntegrityError, "final"):
            db.execute("UPDATE claim_reserves SET amount = '1'")


class ReserveRuleTests(unittest.TestCase):
    ITEM = {"decision": None, "outcome": "insured", "damage_kind": "personal_injury", "coverage_limit": "5000", "currency": "EUR",
            "paid": "0.00"}

    def test_estimate_never_exceeds_the_limit(self):
        self.assertEqual(reserves.required(DEMO_VERSION.reserve_rules, self.ITEM)["amount"], "5000.00")
        self.assertEqual(reserves.required(DEMO_VERSION.reserve_rules, dict(self.ITEM, coverage_limit=None))["amount"], "10000.00")

    def test_every_method_is_implemented(self):
        self.assertEqual(set(METHODS), set(reserves.ESTIMATORS))

    def test_invalid_rules(self):
        rules, line = DEMO_VERSION.reserve_rules, DEMO_VERSION.reserve_rules.line
        for action in (lambda: replace(rules, method="model"), lambda: replace(rules, overrides=(("fire", D(1)),)),
                       lambda: LineReserves("x", "v", ()), lambda: LineReserves("x", "v", (("a", D(-1)),)),
                       lambda: LineReserves("x", "v", (("a", D("0.001")),)), lambda: LineReserves("x", "v", (("a", D(1)), ("a", D(2)))),
                       lambda: replace(DEMO_VERSION, reserve_rules=None),
                       lambda: replace(DEMO_VERSION, reserve_rules=replace(rules, line=replace(line, amounts=line.amounts[:1]))),
                       lambda: replace(EXTENDED_DEMO_VERSION, reserve_rules=replace(rules, line=replace(line, line_id="andere")))):
            with self.assertRaises(ValueError):
                action()


if __name__ == "__main__":
    unittest.main()
