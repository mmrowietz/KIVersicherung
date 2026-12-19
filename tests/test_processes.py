import unittest

from backend.modules.registry import MODULES
from backend.processes.catalog import PROCESSES, process_catalog
from backend.processes.service import run_step, validate_process
from backend.processes.types import Process, Step


class ProcessTests(unittest.TestCase):
    def test_catalog_references_valid_modules_and_dependencies(self):
        catalog = process_catalog()
        self.assertEqual(len(catalog), 6)
        for process in PROCESSES:
            validate_process(process, {module["id"] for module in MODULES})

    def test_rejects_cycles_unknown_modules_and_missing_dependencies(self):
        cases = (
            (Step("a", "A", "", ("customers",), ("b",)), Step("b", "B", "", ("customers",), ("a",))),
            (Step("a", "A", "", ("missing",)),),
            (Step("a", "A", "", ("customers",), ("missing",)),),
        )
        for steps in cases:
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                validate_process(Process("test", "Test", "", steps), {"customers"})

    def test_runner_requires_prerequisites_and_handler(self):
        process = Process("test", "Test", "", (
            Step("first", "Erster Schritt", "", ("customers",)),
            Step("next", "Nächster Schritt", "", ("offers",), ("first",)),
        ))
        handlers = {"first": lambda step, context: context["value"], "next": lambda step, context: "done"}
        with self.assertRaises(ValueError):
            run_step(process, "next", frozenset(), handlers, {})
        with self.assertRaises(ValueError):
            run_step(process, "first", frozenset(), {}, {})
        completed, result = run_step(process, "first", frozenset(), handlers, {"value": 42})
        self.assertEqual(completed, frozenset({"first"}))
        self.assertEqual(result, 42)
        self.assertEqual(run_step(process, "next", completed, handlers, {})[0], frozenset({"first", "next"}))

    def test_failed_handler_does_not_complete_step(self):
        process = PROCESSES[0]
        completed = frozenset()

        def fail(step, context):
            raise RuntimeError("Beispiel")

        with self.assertRaises(RuntimeError):
            run_step(process, "customer", completed, {"customer": fail}, None)
        self.assertEqual(completed, frozenset())
