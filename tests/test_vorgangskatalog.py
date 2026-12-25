"""Zentraler Katalog der Geschäftsvorfälle je Sparte und Produkt."""
import unittest
from dataclasses import replace
from unittest.mock import patch

from backend.database.consequences import HANDLERS
from backend.modules.products.business_events import CONSEQUENCES, BusinessEvent, Consequence, ProductEventCatalog
from backend.modules.products.catalog import VERSIONS
from backend.modules.products.demo_tariff import DEMO_VERSION
from backend.modules.products.line_events import PRIVATE_LIABILITY_EVENTS as LINE
from backend.modules.products.presentation import product_details

LINE_EVENTS = {event.code: event for event in LINE.events}


class EventCatalogTests(unittest.TestCase):
    def test_every_implemented_consequence_has_exactly_one_handler(self):
        self.assertEqual({c.code for c in CONSEQUENCES.values() if c.state == "implemented"}, set(HANDLERS))

    def test_every_product_version_defines_its_events(self):
        for version in VERSIONS.values():
            self.assertTrue(version.business_events.events(), version.version)

    def test_product_selects_and_overrides_line_events(self):
        original = LINE_EVENTS["insurer_ordinary"]
        shorter = replace(original, notice_days=30)
        catalog = ProductEventCatalog("p", "1", LINE, (original.code,), (shorter,))
        self.assertEqual(catalog.resolve(original.code, "insurer").notice_days, 30)
        self.assertEqual(original.notice_days, 90)
        with self.assertRaisesRegex(ValueError, "nicht vorgesehen"):
            catalog.resolve("payment_default", "insurer")
        for codes, overrides in ((("unknown",), ()), ((original.code,) * 2, ()), (("payment_default",), (shorter,))):
            with self.assertRaises(ValueError):
                ProductEventCatalog("p", "1", LINE, codes, overrides)

    def test_wrong_initiator_and_planned_events_cannot_be_executed(self):
        catalog = DEMO_VERSION.business_events
        for code, initiator in (("payment_default", "customer"), ("customer_cancellation", "insurer"),
                                ("policyholder_death", "customer"), (None, "insurer")):
            with self.assertRaises(ValueError):
                catalog.resolve(code, initiator)
        draft = replace(LINE_EVENTS["customer_cancellation"], state="planned")
        with self.assertRaises(ValueError):
            ProductEventCatalog("p", "1", LINE, (draft.code,), (draft,)).resolve(draft.code, "customer")

    def test_invalid_definitions_are_rejected(self):
        with patch.dict(CONSEQUENCES, {"later": Consequence("later", "Später.", "planned")}), self.assertRaises(ValueError):
            BusinessEvent("a", "A", "insurer", ("later",))
        for values in ({"consequences": ("unknown",)}, {"consequences": ()}, {"initiator": "nobody"},
                       {"notice_days": -1}, {"effective_rule": "x"}, {"notice_months": -1}, {"delivery_days": 13}):
            with self.assertRaises(ValueError, msg=values):
                BusinessEvent(**{"code": "a", "label": "A", "initiator": "insurer", "consequences": ("end_contract",), **values})
        with self.assertRaises(ValueError):
            replace(DEMO_VERSION, business_events=replace(DEMO_VERSION.business_events, product_id="other"))

    def test_technical_catalog_explains_events_and_consequences(self):
        events = {e["code"]: e for e in product_details("privathaftpflicht", "phv-demo", "demo-2")["business_events"]["events"]}
        self.assertEqual(events["policyholder_death"]["state"], "implemented")
        self.assertIn("taggenau", events["payment_default"]["consequences"][3]["description"])
        self.assertEqual((events["insurer_ordinary"]["notice_months"], events["insurer_after_claim"]["notice_months"],
                          events["payment_default"]["delivery_days"]), (3, 1, 4))


if __name__ == "__main__":
    unittest.main()
