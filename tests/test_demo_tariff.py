import unittest
from decimal import Decimal

from backend.modules.products.demo_tariff import calculate_demo


class DemoTariffTests(unittest.TestCase):
    def test_calculates_annual_premium(self):
        result = calculate_demo({"postal_code": "10115", "age": 35, "family": "Single", "children": 0})
        self.assertEqual(Decimal(result["premium"]), Decimal("50.38"))
        self.assertTrue(result["example"])

    def test_rejects_invalid_inputs(self):
        valid = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
        for field, value in (("postal_code", "123"), ("age", 17), ("children", -1), ("family", "Other")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                calculate_demo({**valid, field: value})
