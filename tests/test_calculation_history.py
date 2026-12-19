import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.database.calculation_history import record_calculation
from backend.modules.products.demo_tariff import calculate_demo


class HistoryTests(unittest.TestCase):
    def test_each_calculation_is_preserved(self):
        inputs = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
        result = calculate_demo(inputs)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.db"
            first = record_calculation(inputs, result, path)
            second = record_calculation(inputs, result, path)
            self.assertNotEqual(first, second)
            with sqlite3.connect(path) as connection:
                rows = connection.execute(
                    "SELECT postal_code, age, product_version, premium FROM premium_calculations ORDER BY id"
                ).fetchall()
            self.assertEqual(rows, [("10115", 35, "demo-1", "50.38")] * 2)
