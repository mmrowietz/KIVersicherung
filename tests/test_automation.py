import tempfile
import unittest
from pathlib import Path

from backend.automation.store import history, record_policy_event
from backend.automation.worker import process_next


class AutomationTests(unittest.TestCase):
    def test_import_preserved_and_reviewed_once(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "automation.db"
            args = ("event-1", "demo-policy", {"status": "cancelled"}, "PolicyCancelled", "import", "2026-12-19")
            first = record_policy_event(*args, path)
            self.assertEqual(first, record_policy_event(*args, path))
            self.assertTrue(process_next(path))
            self.assertFalse(process_next(path))
            self.assertEqual(history(path)[0]["outcome"], "review")
            self.assertEqual(len(history(path)), 1)

    def test_unknown_event_is_reviewed_and_conflicting_event_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "automation.db"
            record_policy_event("e2", "p2", {"status": "active"}, "InvoiceDue", "regular", "2026-12-19", path)
            with self.assertRaises(ValueError):
                record_policy_event("e2", "p2", {}, "InvoiceDue", "regular", "2026-12-19", path)
            process_next(path)
            self.assertEqual(history(path)[0]["outcome"], "review")
