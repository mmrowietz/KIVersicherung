import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

from business_time import today
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store
from backend.modules.products.demo_tariff import DEMO_VERSION, calculate_demo


class ReasonTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "reasons.db"
        use_empty_store(self.path)
        inputs = dict(postal_code="10115", age=35, family="Single", children=0)
        self.app = store.submit(inputs, calculate_demo(inputs), today().isoformat(),
                                self.path, customer=DEMO_CUSTOMER)
        self.pid = store.issue(self.app["id"], self.path)["policy_id"]
        self.target = (today() + timedelta(days=30)).isoformat()

    def test_only_product_and_operation_specific_codes_are_accepted(self):
        for reason in (None, "", "Freitext", "duplicate_application", "incorrect_application"):
            with self.assertRaises(ValueError):
                store.cancel(self.pid, self.target, self.path, reason=reason)
        for reason in (None, "Freitext", "replacement_contract", "incorrect_application"):
            with self.assertRaises(ValueError):
                store.revoke_application(self.app["id"], reason, self.path)
        self.assertEqual(store.termination_history(self.app["id"], self.path), [])

    def test_history_keeps_code_label_and_catalog_versions(self):
        store.cancel(self.pid, self.target, self.path, reason="replacement_contract")
        entry = store.termination_history(self.app["id"], self.path)[0]
        self.assertEqual(entry["reason_code"], "replacement_contract")
        self.assertEqual(entry["request_reason"], "Ersatzvertrag")
        self.assertEqual(entry["reason_catalog_version"], DEMO_VERSION.termination_reasons.version)
        self.assertEqual(entry["line_reason_catalog_version"], DEMO_VERSION.termination_reasons.line.version)
        self.assertEqual(store.policy_at(self.pid, self.target, path=self.path)["cancellation_reason_code"],
                         "replacement_contract")

    def test_product_catalog_cannot_use_another_line_or_undefined_codes(self):
        catalog = DEMO_VERSION.termination_reasons
        with self.assertRaises(ValueError):
            replace(catalog, withdrawal_codes=("unknown",))
        with self.assertRaises(ValueError):
            replace(DEMO_VERSION, termination_reasons=replace(catalog, product_id="other"))
        with self.assertRaises(ValueError):
            replace(DEMO_VERSION, termination_reasons=replace(catalog, line=replace(catalog.line, line_id="other")))
