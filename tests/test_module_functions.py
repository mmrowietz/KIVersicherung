import unittest

from backend.modules.registry import MODULES


class ModuleFunctionTests(unittest.TestCase):
    def test_every_module_has_function_descriptions(self):
        for module in MODULES:
            with self.subTest(module=module["id"]):
                self.assertTrue(module["functions"])
                self.assertTrue(all(isinstance(text, str) and text.strip() for text in module["functions"]))
