import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

from demo_customers import DEMO_CUSTOMER
from backend.database import applications
from backend.modules.products.demo_tariff import DEMO_VERSION, LEGACY_DEMO_VERSION, calculate_demo
from backend.modules.products.models import ProductVersion
from backend.modules.products.underwriting import AcceptanceRules, DecisionRule
from backend.processes.policy_issuance import service


class UnderwritingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "contracts.db"
        self.inputs = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}

    def test_product_requires_acceptance_and_rejection_rules(self):
        with self.assertRaises(ValueError):
            ProductVersion(DEMO_VERSION.product, "bad", date(2027, 1, 1), DEMO_VERSION.contents,
                           DEMO_VERSION.premium_model, None, DEMO_VERSION.change_pricing_rules, DEMO_VERSION.termination_terms,
                           DEMO_VERSION.termination_reasons)
        with self.assertRaises(ValueError):
            AcceptanceRules("v1", "line", 1, (DecisionRule("yes", "age", "gte", 18, "accepted", "Ja"),),
                            "accepted", "Standard")
        with self.assertRaises(ValueError):
            DecisionRule("bad", "age", "gte", "90", "rejected", "Nein")

    def test_product_rule_precedence_and_version(self):
        rules = DEMO_VERSION.acceptance_rules
        self.assertEqual(rules.evaluate(dict(self.inputs, age=89))[0], "accepted")
        outcome, reason, checks = rules.evaluate(dict(self.inputs, age=90))
        self.assertEqual(outcome, "rejected")
        self.assertEqual(checks, [{"rule_id": "age-limit", "matched": True}])
        self.assertEqual(LEGACY_DEMO_VERSION.acceptance_rules.evaluate(dict(self.inputs, age=90))[0], "accepted")
        with self.assertRaises(ValueError):
            service.submit({"inputs": self.inputs, "customer": DEMO_CUSTOMER, "effective_at": "2027-01-01",
                            "version": "demo-1"})

    def test_submitted_accepted_rejected_and_issued_history(self):
        app = applications.submit(self.inputs, calculate_demo(self.inputs), "2027-01-01", self.path,
                                  customer=DEMO_CUSTOMER)
        history = applications.decision_history(app["id"], self.path)
        self.assertEqual([d["outcome"] for d in history], ["submitted", "accepted"])
        self.assertEqual(history[0]["technical_valid_to"], history[1]["technical_valid_from"])
        self.assertEqual(history[1]["ruleset"], DEMO_VERSION.acceptance_rules.version)
        self.assertTrue(history[1]["details"]["checks"])
        applications.issue(app["id"], self.path)
        self.assertEqual(applications.decision_history(app["id"], self.path)[-1]["outcome"], "issued")
        older = dict(self.inputs, age=90)
        rejected = applications.submit(older, calculate_demo(older), "2027-01-01", self.path,
                                       customer=dict(DEMO_CUSTOMER, email="other@example.invalid"))
        self.assertEqual(rejected["status"], "identity_review")
        resolved = applications.resolve_identity(rejected["id"], None, True, "Fiktiver separater Kunde.", self.path)
        self.assertEqual(resolved["status"], "rejected")
        self.assertEqual([d["outcome"] for d in applications.decision_history(rejected["id"], self.path)],
                         ["submitted", "identity_review", "rejected"])
        with self.assertRaises(ValueError):
            applications.issue(rejected["id"], self.path)
