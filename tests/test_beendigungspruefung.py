"""Prüfaufträge zu allen Beendigungen: Vorschriften im Vorgangskatalog, Anlage und Stand."""
import unittest

from test_pruefauftraege import WORDING, ReviewCase as Case
from backend.database import clock
from backend.modules.law_compliance_reporting.legal import reviews
from backend.modules.products.line_events import PRIVATE_LIABILITY_EVENTS as LINE
from backend.modules.products.states import SUBJECTS
from backend.processes import termination_reviews

ENDS = {"cancelled_customer", "cancelled_insurer", "ended_death", "revoked", "expiring"}


class CatalogTests(unittest.TestCase):
    def test_every_event_that_ends_a_contract_names_readable_provisions(self):
        self.assertLessEqual(ENDS, {state.code for state in SUBJECTS["contract"].states})
        for event in LINE.events:
            moved = {path["to"] for path in event.paths() if path["subject"] == "contract" and path["from"] != path["to"]}
            if event.category in ("termination", "term") and moved & ENDS:
                self.assertTrue(event.legal_basis, event.code)
            if event.legal_basis:
                reviews.check_review({"kind": "event", "code": "x", "question": termination_reviews.QUESTION,
                                      "provisions": event.legal_basis, "on_date": clock.today()})


class TerminationReviewTests(Case):
    """Die Beispielgesetze enthalten nur § 28 VVG. Die übrigen Vorschriften ersetzt der Test."""
    def setUp(self):
        super().setUp()
        self.items = [item | {"legal_basis": "§ 28 VVG"} for item in termination_reviews.overview([])]

    def terminations(self):
        return {item["code"]: item for item in self.send("reviews")[1]["terminations"]}

    def test_missing_provisions_create_nothing(self):
        status, answer = self.send("termination-reviews", {})
        self.assertEqual(status, 400, answer)
        self.assertIn("nicht im Bestand", str(answer))
        self.assertEqual(self.send("reviews")[1]["reviews"], [])

    def test_orders_once_and_follows_the_finding(self):
        def basis():
            for code, event in original():
                yield code, event | {"legal_basis": "§ 28 VVG"}
        original = termination_reviews._events
        termination_reviews._events = basis
        self.addCleanup(setattr, termination_reviews, "_events", original)
        self.assertEqual({item["state"] for item in self.terminations().values()}, {"missing"})
        self.assertEqual(self.send("termination-reviews", {"x": 1})[0], 400)
        status, answer = self.send("termination-reviews", {})
        self.assertEqual((status, len(answer["created"])), (200, len(self.items)))
        self.assertEqual(self.send("termination-reviews", {})[1], {"created": []})
        code = next(code for code in self.terminations() if code.endswith(":payment_default"))
        number = self.terminations()[code]["review_id"]
        self.assertEqual(self.terminations()[code]["state"], "open")
        self.approved(number, point="", provisions=[{"act": "vvg", "key": "p28", "quote": WORDING}])
        self.assertEqual(self.terminations()[code]["state"], "released")
        self.change(("event", code), points=(("effective", "Wirksamkeit", "Andere Frist"),))
        self.assertEqual((self.terminations()[code]["state"], self.terminations()[code]["orderable"]), ("recheck", True))
        self.assertEqual(len(self.send("termination-reviews", {})[1]["created"]), 1)


if __name__ == "__main__":
    unittest.main()
