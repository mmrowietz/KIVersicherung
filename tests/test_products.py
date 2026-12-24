import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal as D

from backend.modules.products.demo_tariff import DEMO_VERSION
from backend.modules.products.models import (
    Coverage, FactorTable, PremiumModel, PremiumTerm, Product, ProductVersion,
)


class ProductTests(unittest.TestCase):
    def test_premium_adds_both_products(self):
        model = PremiumModel(
            PremiumTerm(D("40"), (FactorTable("family", (("Single", D("1")), ("Couple", D("1.5")))),)),
            PremiumTerm(D("10"), (FactorTable("children", ((0, D("1")), (2, D("1.2")))),)),
            "EUR", "year",
        )
        self.assertEqual(model.calculate({"family": "Couple", "children": 2}), D("72"))
        with self.assertRaises(ValueError):
            model.calculate({"family": "Unknown", "children": 2})

    def test_version_binds_contents_and_model(self):
        model = PremiumModel(PremiumTerm(D("40")), PremiumTerm(D("10")), "EUR", "year")
        version = ProductVersion(Product("p1", "Privathaftpflicht", "Beispiel"), "1", date(2027, 1, 1),
                                 (Coverage("c1", "Beispielleistung", "Fiktiver Umfang"),), model, DEMO_VERSION.acceptance_rules, DEMO_VERSION.change_pricing_rules, DEMO_VERSION.termination_terms,
                                 replace(DEMO_VERSION.termination_reasons, product_id="p1"))
        self.assertEqual(version.premium_model.calculate({}), D("50"))
        with self.assertRaises(ValueError):
            ProductVersion(version.product, "2", date(2027, 1, 1), (), model, DEMO_VERSION.acceptance_rules, DEMO_VERSION.change_pricing_rules, DEMO_VERSION.termination_terms, version.termination_reasons)
