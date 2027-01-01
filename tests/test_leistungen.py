"""Gegliederte Leistungen: Merkmale, Texte, Bedingungen am Vertrag und Schadenarten älterer Tarife."""
import re
import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D

from api_client import USERS, agree, request
from demo_customers import DEMO_CUSTOMER
from test_angebote import INPUTS, OfferCase, START, TODAY
from backend.database import applications as store
from backend.modules.documents import pre_contract
from backend.modules.products import catalog, conditions
from backend.modules.products.coverage_features import FEATURES, Condition, Exclusion
from backend.modules.products.demo_tariff import DEMO_VERSION, DETAILED_DEMO_VERSION, EXTENDED_DEMO_VERSION, LEGACY_DEMO_VERSION, calculate_demo
from backend.modules.products.models import Coverage
from backend.modules.products.tariff_change import differences
from backend.processes.policy_issuance import service as issuance

NEW = DETAILED_DEMO_VERSION
RISK = {"postal_code": "10115", "age": 36, "family": "Single", "children": 1}


def without(index, **changes):
    return tuple(replace(item, **changes) if number == index else item for number, item in enumerate(NEW.contents))


class CatalogTests(unittest.TestCase):
    def test_every_version_but_the_first_three_describes_its_benefits(self):
        plain = {key[1] for key, version in catalog.VERSIONS.items() if version.general_exclusions is None}
        self.assertEqual(plain, {"demo-1", "demo-2", "demo-3"})

    def test_gaps_and_unknown_keys_are_rejected(self):
        for changes in ({"terms": ()}, {"terms": ("",)}, {"requires": ()}):
            with self.subTest(changes), self.assertRaisesRegex(ValueError, "property-damage"):
                replace(NEW, contents=without(0, **changes))
        for feature, values in (("unknown", ("yes",)), ("intent", ("maybe",)), ("intent", ()), ("intent", ("yes", "yes"))):
            with self.subTest(feature), self.assertRaises(ValueError):
                Condition(feature, values)
        with self.assertRaisesRegex(ValueError, "nur einmal"):
            replace(NEW.contents[0], requires=(Condition("intent", ("no",)),) * 2)
        with self.assertRaisesRegex(ValueError, "unbekannte Leistung"):
            replace(NEW, general_exclusions=(Exclusion("x", "Text", (Condition("intent", ("yes",)),), ("missing",)),))
        with self.assertRaisesRegex(ValueError, "Schadenart"):
            replace(NEW, contents=NEW.contents[:-1])
        with self.assertRaisesRegex(ValueError, "Selbstbeteiligung"):
            Coverage("a", "A", "Text", D("100"), deductible=D("100"))

    def test_feature_keys_and_values_are_well_formed(self):
        for key, feature in FEATURES.items():
            self.assertRegex(key, r"^[a-z_]+$")
            self.assertEqual(len(dict(feature.values)), len(feature.values))
            self.assertTrue(all(re.match(r"^[a-z_]+$", code) and label for code, label in feature.values))

    def test_two_benefits_never_require_the_same(self):
        self.assertEqual(len({item.requires for item in NEW.contents}), len(NEW.contents))

    def test_premiums_of_existing_versions_are_unchanged(self):
        self.assertEqual([calculate_demo(RISK, version)["premium"] for version in (LEGACY_DEMO_VERSION, DEMO_VERSION, EXTENDED_DEMO_VERSION, NEW)],
                         ["55.23", "55.23", "73.10", "82.15"])

    def test_existing_versions_keep_their_short_description(self):
        self.assertEqual([item.detail() for item in EXTENDED_DEMO_VERSION.contents], [
            {"id": "private-liability", "title": "Private Haftpflicht", "description": "Fiktiver Leistungsumfang für die Demo.", "limit": "20000000"},
            {"id": "key-loss", "title": "Schlüsselverlust", "description": "Fiktive Zusatzleistung für die Demo.", "limit": "50000"}])
        self.assertEqual(conditions.benefit_lines(EXTENDED_DEMO_VERSION), [])

    def test_split_benefits_are_neither_new_nor_removed(self):
        for source, target in ((EXTENDED_DEMO_VERSION, NEW), (NEW, EXTENDED_DEMO_VERSION)):
            texts = differences(source, target)
            self.assertEqual(len([text for text in texts if "aufgeteilt in Sachschäden" in text]), 1)
            self.assertFalse([text for text in texts if text.startswith(("Neu: Sachschäden", "Entfällt: Sachschäden", "Entfällt: Private", "Neu: Private"))])

    def test_older_versions_check_the_general_kind(self):
        for version, kind, coverage in ((DEMO_VERSION, "rental_damage", "private-liability"), (EXTENDED_DEMO_VERSION, "work_key_loss", "key-loss"),
                                        (DEMO_VERSION, "bad_debt", "bad-debt"), (NEW, "rental_damage", "rental-damage")):
            self.assertEqual(version.claim_rules.kind(kind).coverage_id, coverage)
        self.assertEqual(DEMO_VERSION.claim_rules.kind("rental_damage").label, "Schaden an gemieteten Räumen")
        self.assertEqual((DEMO_VERSION.reserve_rules.amount("child_damage"), NEW.reserve_rules.amount("child_damage")), (D("1500"), D("800")))
        with self.assertRaises(ValueError):
            DEMO_VERSION.claim_rules.kind("unknown")


class ContractCase(OfferCase):
    TERMS = {"product": NEW.product.id, "version": NEW.version}

    def contract(self, version="demo-4", start=START):
        application = issuance.submit({"inputs": INPUTS, "effective_at": start, "customer": DEMO_CUSTOMER, "product": NEW.product.id, "version": version})
        policy, = store.list_policies()
        self.assertEqual(application["status"], "issued")
        return policy["id"], policy["customer_id"]


class ContractTests(ContractCase):
    def conditions(self, policy_id, user=USERS["internal"], area="internal", day=""):
        answer = request(f"/api/{area}/policies/{policy_id}/conditions" + (f"?effective_at={day}" if day else ""), user=user)
        return answer.status, answer.json()

    def test_conditions_belong_to_the_documents_before_consent(self):
        given = issuance.information({"inputs": INPUTS, "effective_at": START, **self.TERMS}, "public")["content"]
        for item in NEW.contents:
            for text in (*item.terms, *(exclusion.text for exclusion in item.exclusions)):
                self.assertIn(text, given)
        for exclusion in NEW.general_exclusions:
            self.assertIn(exclusion.text, given)
        self.assertIn("Selbstbeteiligung 150 EUR", given)
        self.assertNotIn("keine weiteren Ausschlüsse", given)
        self.assertNotIn("Leistung 1:", issuance.information({"inputs": INPUTS, "effective_at": START}, "public")["content"])

    def test_the_contract_shows_the_terms_of_its_version_over_time(self):
        policy_id, customer_id = self.contract("demo-3")
        switch = str(TODAY + timedelta(days=100))
        option = next(o for o in store.tariff_options(policy_id, switch)["options"] if o["version"] == "demo-4")
        self.assertEqual(option["outcome"], "accepted")
        store.change_tariff(policy_id, "demo-4", switch, option["premium"], "anna")
        own = dict(USERS["customer"], customer_id=customer_id)
        for day, version, count in ((START, "demo-3", 2), (switch, "demo-4", len(NEW.contents)), ("", "demo-3", 2)):
            for user, area in ((USERS["internal"], "internal"), (own, "customer")):
                with self.subTest(day=day, area=area):
                    status, answer = self.conditions(policy_id, user, area, day)
                    self.assertEqual((status, answer["conditions"]["version"], len(answer["conditions"]["coverages"])), (200, version, count))

    def test_other_customers_see_no_terms(self):
        policy_id, _ = self.contract()
        status, answer = self.conditions(policy_id, dict(USERS["customer"], customer_id="someone-else"), "customer")
        self.assertNotEqual(status, 200)
        self.assertNotIn("conditions", answer)

    def test_public_catalogue_offers_the_terms(self):
        lines = request("/api/public/product-catalog").json()["lines"]
        version = next(v for v in lines[0]["products"][0]["versions"] if v["version"] == "demo-4")
        self.assertEqual(version["conditions"], conditions.describe(NEW))
        self.assertEqual(version["contents"][0]["requires"][0]["feature"], "damage_type")

    def test_public_application_for_the_new_tariff(self):
        body = {"inputs": INPUTS, "effective_at": START, **self.TERMS}
        documents = request("/api/public/applications/information", body).json()
        answer = request("/api/public/applications", dict(body, customer=DEMO_CUSTOMER, consents=agree(documents)))
        self.assertIn(answer.status, (200, 201))
        policy, = store.list_policies()
        self.assertEqual((policy["quote"]["version"], len(policy["quote"]["contents"])), ("demo-4", len(NEW.contents)))
        self.assertEqual(pre_contract.benefits(policy["quote"])[4][-28:], ", Selbstbeteiligung 150 EUR)")


class ClaimTests(ContractCase):
    def claim(self, version, kind):
        policy_id, _ = self.contract(version, str(TODAY))
        answer = store.report_claim(policy_id, {"occurred_on": str(TODAY), "description": "Testfall",
                                                "items": [{"damage_kind": kind, "description": "Testfall"}]}, "anna")
        return store.claim_details(answer["id"])["items"][0]

    def test_each_benefit_can_be_claimed(self):
        item = self.claim("demo-4", "borrowed_item")
        self.assertEqual((item["outcome"], item["coverage_id"], item["coverage_limit"], item["deductible"], item["reserve"]["amount"]),
                         ("insured", "borrowed-items", "50000", "150", "500.00"))

    def test_older_tariff_accepts_a_later_kind(self):
        item = self.claim("demo-2", "rental_damage")
        self.assertEqual((item["outcome"], item["coverage_id"], item["deductible"], item["reserve"]["amount"], item["damage_label"]),
                         ("insured", "private-liability", None, "1500.00", "Schaden an gemieteten Räumen"))

    def test_older_tariff_does_not_cover_new_benefits(self):
        self.assertEqual(self.claim("demo-2", "bad_debt")["outcome"], "not_insured")


if __name__ == "__main__":
    unittest.main()
