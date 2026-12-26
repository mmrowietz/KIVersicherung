"""Privathaftpflicht im Überblick: Teilnehmer, Fundstellen und bekannte Leistungen aus dem Marktkatalog."""
import json
import unittest

from backend.database import clock, market_store
from backend.modules.market import landscape, providers
from backend.modules.market.topics import TOPICS
from test_marktkatalog import MarketCase, URL

ALL = list(TOPICS)


def directory(*entries, places=()):
    return json.dumps({"read_on": "2026-12-26", "sources": [], "providers": [
        {"entry": entry, "name": name, "website": website, "lines": lines.split()} for entry, name, website, lines in entries],
        "places": list(places)})


class BenefitTests(unittest.TestCase):
    def test_states_decide_how_complete_a_product_is(self):
        self.assertEqual(landscape.benefits({}), "none")
        self.assertEqual(landscape.benefits({topic: "insured" for topic in ALL}), "complete")
        self.assertEqual(landscape.benefits({topic: "not_insured" for topic in ALL[:-1]} | {ALL[-1]: "insured"}), "complete")
        self.assertEqual(landscape.benefits({topic: "insured" for topic in ALL[:-1]}), "partial")
        self.assertEqual(landscape.benefits({topic: "insured" for topic in ALL[:-1]} | {ALL[-1]: "unknown"}), "partial")

    def test_empty_overview_has_the_same_shape(self):
        empty = landscape.build_empty()
        self.assertEqual(empty["total"], 0)
        self.assertEqual(set(empty["counts"]["info"]), set(landscape.INFO))
        self.assertEqual(len(empty["topics"]), len(TOPICS))


class OverviewTests(MarketCase):
    def setUp(self):
        super().setUp()
        self.source_id = self.source()
        places = [
            {"site": "www.alpha.example", "url": "https://www.alpha.example/bedingungen", "kind": "documents", "line": None, "title": "Bedingungen", "documents": 2, "method": "visit"},
            {"site": "www.beta.example", "url": "https://www.beta.example/privat", "kind": "product", "line": "privathaftpflicht", "title": "Privat", "documents": 0, "method": "visit"},
        ]
        content = directory(("a", "Alpha Versicherung AG", "https://www.alpha.example", " privathaftpflicht hausrat "),
                            ("b", "Beta Forsikring", "https://www.beta.example", " privathaftpflicht "),
                            ("c", "Gamma Assurance", "https://www.gamma.example", " hausrat "), places=places)
        with market_store.writing() as db:
            providers.import_file(db, "anbieter-test.json", content, "anna", clock.utc_now())
        self.complete = market_store.add_product({"provider": "Alpha Versicherung AG", "name": "Basis", "line": "privathaftpflicht"}, "anna")
        for topic in ALL:
            market_store.add_value(self.complete, self.value(topic, "insured"), "anna")
        self.partial = market_store.add_product({"provider": "Eigener Anbieter", "name": "Start", "line": "privathaftpflicht"}, "anna")
        market_store.add_value(self.partial, self.value(ALL[0], "insured"), "anna")

    def value(self, topic, state):
        return {"source_id": self.source_id, "topic": topic, "state": state, "url": URL, "location": "Tabelle", "read_on": "2026-12-26"}

    def overview(self):
        with market_store.reading() as db:
            return landscape.build(db)

    def test_participants_and_their_information(self):
        view = self.overview()
        by_name = {item["name"]: item for item in view["participants"]}
        self.assertNotIn("Gamma Assurance", by_name, "Ohne Privathaftpflicht im Verzeichnis gehört der Anbieter nicht zum Überblick")
        self.assertEqual(by_name["Alpha Versicherung AG"]["info"], "documents")
        self.assertEqual(by_name["Alpha Versicherung AG"]["benefits"], "complete")
        self.assertEqual(by_name["Beta Forsikring"]["info"], "product")
        self.assertEqual(by_name["Beta Forsikring"]["benefits"], "none")
        self.assertEqual(by_name["Beta Forsikring"]["products"], [])

    def test_products_without_matching_provider_stay_visible(self):
        view = self.overview()
        own = next(item for item in view["participants"] if item["name"] == "Eigener Anbieter")
        self.assertFalse(own["declared"])
        self.assertEqual(own["products"][0]["recorded"], 1)
        self.assertEqual(own["products"][0]["benefits"], "partial")
        self.assertEqual(own["info"], "product", "Die Quelle eines erfassten Tarifs zählt als Produktseite")

    def test_counts_add_up(self):
        view = self.overview()
        self.assertEqual(view["total"], len(view["participants"]))
        self.assertEqual(sum(view["counts"]["info"].values()), view["total"])
        self.assertEqual(sum(view["counts"]["benefits"].values()), view["total"])
        self.assertEqual(view["read_on"], "2026-12-26")
        self.assertEqual(view["declared"], 2)

    def test_only_current_values_count(self):
        market_store.add_value(self.partial, self.value(ALL[1], "unknown"), "anna")
        partial = next(item for item in self.overview()["participants"] if item["name"] == "Eigener Anbieter")
        self.assertEqual(partial["products"][0]["recorded"], 2)
        self.assertEqual(partial["products"][0]["states"][ALL[1]], "unknown")



class EmptyTests(MarketCase):
    def test_without_database_the_overview_is_empty(self):
        self.assertEqual(market_store.privathaftpflicht_landscape()["total"], 0)


if __name__ == "__main__":
    unittest.main()
