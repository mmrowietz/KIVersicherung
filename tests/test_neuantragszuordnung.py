import tempfile
import unittest
from pathlib import Path

from demo_customers import DEMO_CUSTOMER
from backend.database import applications as store
from backend.modules.products.demo_tariff import calculate_demo
from backend.processes.policy_issuance import service


class ApplicationAssignmentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "assignment.db"
        self.inputs = dict(postal_code="10115", age=35, family="Single", children=0)

    def submit(self, customer=DEMO_CUSTOMER):
        return store.submit(self.inputs, calculate_demo(self.inputs), "2027-01-01", self.path, customer=customer)

    def test_exact_match_is_assigned_without_reason(self):
        first, second = self.submit(), self.submit()
        self.assertEqual(second["customer_id"], first["customer_id"])
        self.assertEqual(second["status"], "accepted")
        decisions = store.identity_details(second["id"], self.path)["decisions"]
        self.assertEqual(decisions[0]["outcome"], "automatic_existing")

    def test_partial_match_can_be_resolved_without_reason_or_customer_id(self):
        first = self.submit()
        review = self.submit(dict(DEMO_CUSTOMER, last_name="Neuername"))
        self.assertEqual(review["status"], "identity_review")
        candidate = store.identity_details(review["id"], self.path)["candidates"][0]
        result = store.resolve_identity_choice(review["id"], candidate["candidate_index"], path=self.path)
        self.assertEqual(result["customer_id"], first["customer_id"])
        self.assertEqual(result["status"], "accepted")

    def test_new_business_rejects_customer_identifiers_and_reasons(self):
        payload = {"inputs": self.inputs, "customer": DEMO_CUSTOMER, "effective_at": "2027-01-01"}
        for field in ("customer_id", "policy_reference", "reason"):
            with self.assertRaises(ValueError):
                service.submit(dict(payload, **{field: "vorgegeben"}))
        with self.assertRaises(ValueError):
            service.submit(dict(payload, customer=dict(DEMO_CUSTOMER, id="vorgegeben")))
