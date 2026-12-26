"""Von der Fundstelle zum Tarif: Quellen, Abruf, Vorschlag, Entscheidung und Übersicht. Alle Anbieter sind erfunden."""
import json
from unittest.mock import patch

from api_client import USERS, request
from backend.database import clock, market_store
from backend.jobs import market_fetch, market_refresh
from backend.modules.market import providers, tariff_rules
from test_marktkatalog import LEGAL, REVIEW, STAFF
from test_marktprodukte import RegisterCase

A, B = "https://a.example/phv", "https://b.example/phv"


def page(**tariffs):
    """Vergleichstabelle, je Tarif Mietsachschäden, Forderungsausfall und Ausland."""
    rows = zip(("Mietsachschäden", "Forderungsausfall", "Weltweit"), *tariffs.values())
    return ("<table><tr><th></th>" + "".join(f"<th>{name}</th>" for name in tariffs) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows) + "</table>").encode()


PAGE = page(Basis=("nein", "ja", "auf Anfrage"), Komfort=("bis 500 €", "ja", "ja"))


class SuggestionCase(RegisterCase):
    def setUp(self):
        super().setUp()
        self.days = 0
        entry = lambda key, name, site, *lines: {"entry": key, "name": name, "website": f"https://{site}/", "lines": list(lines)}
        place = lambda url, kind="product": {"site": url.split("/")[2], "url": url, "kind": kind, "line": "privathaftpflicht" if kind == "product" else None, "title": "Haftpflicht", "documents": 0, "method": "visit"}
        content = {"read_on": "2026-12-26", "sources": [], "providers": [entry("a1", "Alpha AG", "a.example", "privathaftpflicht"), entry("a2", "Alpha Leben AG", "a.example"), entry("b", "Beta VVaG", "b.example", "privathaftpflicht"),
                                                                       entry("b2", "Beta Direkt AG", "b.example", "privathaftpflicht"), entry("c", "Gamma AG", "c.example", "privathaftpflicht")], "places": [place(A), place(B), place("https://c.example/avb", "documents")]}
        with market_store.writing() as db:
            providers.import_file(db, "test", json.dumps(content), "anna", clock.utc_now())

    def approve(self, source, **change):
        return market_store.review_source(source, {**REVIEW, "max_per_day": 50, **change}, "berta")

    def sources(self):
        return {item["url"].split("/")[2]: item["id"] for item in market_store.overview()["sources"]}

    def fetch(self, url=A, content=PAGE):
        self.days += 1
        with self.later(days=self.days):
            return market_fetch.fetch(self.sources()[url.split("/")[2]], url, "anna", lambda *_: (content, "text/html"))

    def prepared(self, content=PAGE):
        market_store.add_place_sources("anna")
        self.approve(self.sources()["a.example"])
        self.fetch(content=content)
        return market_store.tariff_suggestions()["open"]

    def stages(self):
        return {item["name"]: item["stage"] for item in market_store.privathaftpflicht_landscape()["participants"]}


class SourceTests(SuggestionCase):
    def test_one_source_per_website_without_approval(self):
        own = market_store.add_source({"name": "Schon da", "kind": "terms", "url": "https://a.example/avb"}, "anna")
        market_store.review_source(own, {"robots": "allowed", "terms": "silent", "decision": "manual", "reason": "Geprüft."}, "berta")
        self.assertEqual([market_store.add_place_sources("anna"), market_store.add_place_sources("anna")], [1, 0])
        found = {item["url"]: item["review"] and item["review"]["decision"] for item in market_store.overview()["sources"]}
        self.assertEqual(found, {"https://a.example/avb": "manual", B: None})
        self.assertEqual(market_store.due(), [])
        with self.assertRaises(ValueError):
            market_store.next_address(self.sources()["b.example"])

    def test_approved_places_are_fetched_without_a_tariff(self):
        market_store.add_place_sources("anna")
        self.approve(self.sources()["b.example"])
        run = lambda **span: self.run_due(**span)
        self.assertEqual([run(), run(days=2), run(days=31)], [[(B, "new")], [], [(B, "unchanged")]])
        self.assertEqual({item["url"] for item in market_store.tariff_suggestions()["open"]}, {B})

    def run_due(self, **span):
        with self.later(**span):
            return [(item["url"], item["outcome"]) for item in market_refresh.run_due(lambda *_: (PAGE, "text/html"))]


class DecisionTests(SuggestionCase):
    def test_suggestion_names_its_origin(self):
        first, second = self.prepared()
        self.assertEqual((first["name"], first["url"], first["rules"], first["basis"], first["known"], first["gone"]), ("Basis", A, tariff_rules.VERSION, "Vergleichstabelle", 2, False))
        self.assertTrue(first["fetched_at"] and first["excerpt"])
        self.assertEqual([item["name"] for item in second["candidates"]], ["Alpha AG", "Alpha Leben AG"])  # Mit gemeldeter Sparte zuerst
        self.assertEqual((market_store.overview()["products"], self.rows("market_values")), ([], 0))

    def test_accepted_tariff_waits_for_confirmed_benefits(self):
        first, _ = self.prepared()
        product = market_store.decide_tariff(first["id"], {"decision": "new", "name": "Basis", "entry": "a1"}, "anna")
        found = market_store.product_history(product)
        self.assertEqual((found["provider"], found["provider_link"], found["values"]), ("Alpha AG", {"entry": "a1", "name": "Alpha AG"}, []))
        self.assertEqual([(item["url"], item["state"]) for item in found["pages"]], [(A, "to_check")])
        self.assertEqual({topic: item["state"] for topic, item in found["suggested"]["values"].items()}, {"rented_room": "not_insured", "bad_debt": "insured", "abroad": "unknown"})
        values = [{"topic": topic, "state": item["state"], "location": item["location"]} for topic, item in found["suggested"]["values"].items()]
        with self.later(days=self.days):
            self.assertEqual(found["suggested"]["read_on"], clock.today())
        body = {"source_id": found["suggested"]["source_id"], "url": A, "read_on": found["suggested"]["read_on"], "snapshot_id": found["suggested"]["snapshot_id"], "values": values}
        with self.later(days=self.days):
            self.assertEqual(market_store.add_values(product, body, "anna"), 3)
        found = market_store.product_history(product)
        self.assertEqual((len(found["values"]), found["pages"][0]["state"], found["values"][0]["recorded_by"]), (3, "checked", "anna"))
        with self.assertRaisesRegex(ValueError, "schon entschieden"):
            market_store.decide_tariff(first["id"], {"decision": "reject", "reason": "Doch nicht"}, "anna")

    def test_a_failed_value_stores_nothing(self):
        first, _ = self.prepared()
        product = market_store.decide_tariff(first["id"], {"decision": "new", "name": "Basis", "entry": "a1"}, "anna")
        good = {"topic": "abroad", "state": "insured", "location": "Zeile"}
        body = {"source_id": self.sources()["a.example"], "url": A, "read_on": clock.today()}
        for values in ([], [good, good], [good, {**good, "topic": "x"}], [good, {"topic": "favour", "state": "unknown", "location": "Zeile", "limit": "5"}], "x", [1]):
            with self.subTest(values), self.assertRaises(ValueError):
                market_store.add_values(product, {**body, "values": values}, "anna")
        with self.assertRaises(ValueError):
            market_store.add_values(product, {**body, "url": B, "values": [good]}, "anna")
        self.assertEqual(self.rows("market_values"), 0)

    def test_assigned_and_rejected(self):
        product = market_store.add_product({"provider": "Alpha", "name": "Basis 2026"}, "anna")
        first, second = self.prepared()
        self.assertEqual(market_store.decide_tariff(first["id"], {"decision": "assign", "product_id": product, "entry": "a1"}, "anna"), product)
        self.assertIsNone(market_store.decide_tariff(second["id"], {"decision": "reject", "reason": "Kein Tarif"}, "anna"))
        self.fetch(content=PAGE + b"<p>Neu</p>")
        self.assertEqual(market_store.tariff_suggestions()["open"], [])  # Abgelehnte kehren nicht zurück
        self.assertEqual(self.rows("market_tariff_scans"), 2)
        self.assertEqual(self.stages()["Alpha AG"], "recorded")

    def test_invalid_decisions(self):
        first, _ = self.prepared()
        other = market_store.add_product({"provider": "Alpha", "name": "Hausrat", "line": "hausrat"}, "anna")
        for body in ({}, None, {"decision": "accepted"}, {"decision": "new", "name": "Basis"}, {"decision": "new", "name": "", "entry": "a1"}, {"decision": "new", "name": "Basis", "entry": "x"}, {"decision": "reject"},
                     {"decision": "reject", "reason": ""}, {"decision": "assign", "product_id": True}, {"decision": "assign", "product_id": 99}, {"decision": "assign", "product_id": other}):
            with self.subTest(body), self.assertRaises((ValueError, LookupError)):
                market_store.decide_tariff(first["id"], body, "anna")
        self.assertEqual((self.rows("market_tariff_decisions"), self.rows("market_products")), (0, 1))

    def test_changed_and_vanished_tariffs(self):
        first, second = self.prepared()
        product = market_store.decide_tariff(first["id"], {"decision": "new", "name": "Basis", "entry": "a1"}, "anna")
        self.fetch(content=page(Basis=("ja", "ja", "ja"), Premium=("ja", "ja", "ja")))
        self.assertEqual(market_store.product_history(product)["suggested"]["values"]["rented_room"]["state"], "insured")
        self.assertEqual([(item["name"], item["gone"]) for item in market_store.tariff_suggestions()["open"]], [("Komfort", True), ("Premium", False)])
        self.fetch(content=page(Komfort=("ja", "ja", "ja"), Premium=("ja", "ja", "ja")))
        found = market_store.tariff_suggestions()
        self.assertEqual([item["product_id"] for item in found["gone"]], [product])
        self.assertTrue(market_store.product_history(product)["suggested"]["gone"])
        self.assertEqual(len(market_store.overview()["products"]), 1)

    def test_new_rules_read_stored_content(self):
        self.prepared(b"<p>Kein Tarif</p>")
        self.assertEqual((self.stages()["Alpha AG"], market_store.scan_tariffs()), ("nothing", 0))
        with patch.object(tariff_rules, "VERSION", "tariferkennung-v2"), patch.object(tariff_rules, "tariffs", lambda _: tariff_rules_v1(PAGE)):
            self.assertEqual((market_store.scan_tariffs(), market_store.scan_tariffs()), (2, 0))
        self.assertEqual((self.rows("market_fetches"), self.rows("market_tariff_scans")), (1, 2))

    def test_link_can_be_added_and_changed(self):
        product = market_store.add_product({"provider": "Alpha Versicherungen", "name": "Basis"}, "anna")
        self.assertIn("Alpha Versicherungen", self.stages())
        market_store.link_product(product, "a1", "anna")
        self.assertNotIn("Alpha Versicherungen", self.stages())
        self.assertEqual(self.stages()["Alpha AG"], "recorded")
        for entry in ("a1", "x", None, 1):
            with self.subTest(entry), self.assertRaises(ValueError):
                market_store.link_product(product, entry, "anna")
        market_store.link_product(product, "b", "anna")
        self.assertEqual((self.stages()["Beta VVaG"], self.rows("market_product_providers")), ("recorded", 2))


tariff_rules_v1 = tariff_rules.tariffs


class StageTests(SuggestionCase):
    def test_every_provider_shows_where_it_stands(self):
        self.assertEqual(self.stages(), {"Alpha AG": "missing", "Beta VVaG": "missing", "Beta Direkt AG": "missing", "Gamma AG": "no_page"})
        market_store.add_place_sources("anna")
        self.assertEqual(self.stages()["Alpha AG"], "registered")
        source = self.sources()["a.example"]
        for decision in ("manual", "rejected"):
            market_store.review_source(source, {"robots": "allowed", "terms": "silent", "decision": decision, "reason": "Geprüft."}, "berta")
            self.assertEqual(self.stages()["Alpha AG"], decision)
        self.approve(source)
        self.assertEqual(self.stages()["Alpha AG"], "waiting")
        self.fetch()
        self.assertEqual(self.stages()["Alpha AG"], "suggestion")
        for item in market_store.tariff_suggestions()["open"]:
            market_store.decide_tariff(item["id"], {"decision": "reject", "reason": "Kein Tarif"}, "anna")
        self.assertEqual(self.stages()["Alpha AG"], "decided")
        self.assertEqual(self.fetch(content=b"captcha"), "blocked")
        self.assertEqual(self.stages()["Alpha AG"], "blocked")
        view = market_store.privathaftpflicht_landscape()
        self.assertEqual(sum(view["counts"]["stages"].values()), view["total"])


class RouteTests(SuggestionCase):
    def test_from_place_to_tariff(self):
        base = "/api/internal/market"
        self.assertEqual(request(f"{base}/place-sources", {}, STAFF).json(), {"added": 2})
        source = self.sources()["a.example"]
        self.assertEqual(request(f"{base}/sources/{source}/fetches", {}, STAFF).status, 400)  # Noch nicht freigegeben
        self.assertEqual(request(f"{base}/sources/{source}/reviews", REVIEW, STAFF).status, 403)
        self.assertEqual(request(f"{base}/sources/{source}/reviews", REVIEW, LEGAL).status, 200)
        with patch.object(market_fetch, "load", lambda *_: (PAGE, "text/html")), patch.object(market_fetch.fetch, "__defaults__", (lambda *_: (PAGE, "text/html"),)):
            self.assertEqual(request(f"{base}/sources/{source}/fetches", {}, STAFF).json(), {"url": A, "outcome": "new"})
        first = request(f"{base}/suggestions", user=STAFF).json()["open"][0]
        product = request(f"{base}/suggestions/{first['id']}/decisions", {"decision": "new", "name": "Basis", "entry": "a1"}, STAFF).json()["product_id"]
        value = {"source_id": source, "url": A, "read_on": clock.today(), "values": [{"topic": "abroad", "state": "unknown", "location": "Tabelle"}]}
        self.assertEqual(request(f"{base}/products/{product}/value-sets", value, STAFF).json(), {"added": 1})
        self.assertEqual(request(f"{base}/products/{product}/providers", {"entry": "b"}, STAFF).status, 200)
        for path, body in (("suggestions/99/decisions", {"decision": "reject", "reason": "x"}), ("sources/99/fetches", {}), ("products/99/providers", {"entry": "b"}), ("products/99/value-sets", value)):
            with self.subTest(path):
                self.assertEqual(request(f"{base}/{path}", body, STAFF).status, 404)
        for path, body in (("place-sources", {}), ("suggestions", None), (f"suggestions/{first['id']}/decisions", {}), (f"sources/{source}/fetches", {})):
            with self.subTest(path):
                self.assertEqual(request(f"{base}/{path}", body, USERS["customer"]).status, 403)
