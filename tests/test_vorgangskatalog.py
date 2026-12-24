"""Zentraler Katalog der Geschäftsvorfälle je Sparte und Produkt."""
import unittest
from dataclasses import replace

from backend.database.consequences import HANDLERS
from backend.modules.products.business_events import CONSEQUENCES, BusinessEvent, ProductEventCatalog
from backend.modules.products.catalog import VERSIONS
from backend.modules.products.demo_tariff import DEMO_VERSION
from backend.modules.products.line_events import PRIVATE_LIABILITY_EVENTS as LINE
from backend.modules.products.presentation import product_details


class EventCatalogTests(unittest.TestCase):
    def test_every_implemented_consequence_has_exactly_one_handler(self):
        self.assertEqual({c.code for c in CONSEQUENCES.values() if c.state == "implemented"}, set(HANDLERS))

    def test_every_product_version_defines_its_events(self):
        for version in VERSIONS.values():
            self.assertTrue(version.business_events.events(), version.version)

    def test_product_selects_and_overrides_line_events(self):
        original = LINE.events[2]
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
                                ("policyholder_death", "third_party"), (None, "insurer")):
            with self.assertRaises(ValueError):
                catalog.resolve(code, initiator)

    def test_invalid_definitions_are_rejected(self):
        for values in ({"consequences": ("unknown",)}, {"consequences": ()}, {"initiator": "nobody"},
                       {"consequences": ("lock_portal_access",)}, {"notice_days": -1}, {"effective_rule": "x"}):
            with self.assertRaises(ValueError, msg=values):
                BusinessEvent(**{"code": "a", "label": "A", "initiator": "insurer", "consequences": ("end_contract",), **values})
        with self.assertRaises(ValueError):
            replace(DEMO_VERSION, business_events=replace(DEMO_VERSION.business_events, product_id="other"))

    def test_technical_catalog_explains_events_and_consequences(self):
        events = {e["code"]: e for e in product_details("privathaftpflicht", "phv-demo", "demo-2")["business_events"]["events"]}
        self.assertEqual(events["policyholder_death"]["state"], "planned")
        self.assertIn("taggenau", events["payment_default"]["consequences"][2]["description"])


if __name__ == "__main__":
    unittest.main()
