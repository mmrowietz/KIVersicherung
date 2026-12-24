import unittest

from backend.modules.catalog import module_catalog
from backend.modules.profiles import PROFILES
from backend.modules.registry import MODULES
from backend.processes.catalog import process_catalog


class ModuleProfileTests(unittest.TestCase):
    def test_profiles_cover_catalog(self):
        self.assertEqual(set(PROFILES), {module["id"] for module in MODULES})
        for module in module_catalog():
            with self.subTest(module=module["id"]):
                self.assertTrue(module["objects"])
                self.assertTrue(module["restrictions"])
                for obj in module["objects"]:
                    self.assertIn(obj["state"], ("implemented", "proposed"))
                    self.assertTrue(obj["properties"])
                    self.assertTrue(all(p["name"] and p["description"] for p in obj["properties"]))
                for rule in module["restrictions"]:
                    self.assertTrue(rule["role"] and rule["description"])

    def test_process_usage_matches_steps(self):
        processes = process_catalog()
        for module in module_catalog():
            expected = {(p["id"], s["id"]) for p in processes for s in p["steps"] if module["id"] in s["modules"]}
            actual = {(p["id"], s["id"]) for p in module["processes"] for s in p["steps"]}
            self.assertEqual(actual, expected)
