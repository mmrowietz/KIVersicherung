"""Marktkatalog: Quellen, Angaben, Abrufe und Vergleich, getrennt vom eigenen Bestand."""
import io
import os
import sqlite3
import tempfile
import unittest
import urllib.error
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from api_client import USERS, request
from backend.database import clock, market_store
from backend.database.paths import contracts_path, market_path
from backend.jobs import market_fetch
from backend.modules.market import models, topics
from backend.modules.products.catalog import VERSIONS

URL = "https://markt.example/tarif"
STAFF = USERS["internal"]
LEGAL = {"username": "berta", "roles": ["internal", "legal"], "customer_id": None}
REVIEW = {"robots": "allowed", "terms": "silent", "decision": "approved", "reason": "Geprüft.", "max_per_day": 2, "min_interval": 10}


class MarketCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = patch.dict(os.environ, {"KIV_DATA_DIR": folder.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def source(self, **review):
        source = market_store.add_source({"name": "Beispiel", "kind": "product_page", "url": URL}, "anna")
        if review:
            market_store.review_source(source, {**REVIEW, **review}, "berta")
        return source

    def rows(self, table):
        with closing(sqlite3.connect(market_path())) as db:
            return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


class SourceTests(MarketCase):
    def test_forbidden_or_unread_sources_cannot_be_approved(self):
        source = self.source()
        for change in ({"terms": "forbidden"}, {"terms": "unread"}, {"robots": "unread"}, {"max_per_day": 51}, {"min_interval": 9}, {"max_per_day": True}, {"max_per_day": None}):
            with self.subTest(change), self.assertRaises(ValueError):
                market_store.review_source(source, {**REVIEW, **change}, "berta")
        with market_store.writing() as db, self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO market_source_reviews (source_id, robots, terms, decision, reason, max_per_day, min_interval, recorded_by, recorded_at) "
                       "VALUES (?, 'allowed', 'forbidden', 'approved', 'x', 1, 10, 'a', 'b')", (source,))
        market_store.review_source(source, {"robots": "disallowed", "terms": "forbidden", "decision": "rejected", "reason": "Untersagt."}, "berta")

    def test_only_encrypted_public_addresses(self):
        for url in ("http://markt.example/", "https://user:pw@markt.example/", "https://localhost/", "https://markt.example:8443/", "file:///etc/passwd", "", None):
            with self.subTest(url), self.assertRaises(ValueError):
                market_store.add_source({"name": "x", "kind": "product_page", "url": url}, "anna")

    def test_entries_are_never_changed(self):
        self.source(decision="approved")
        with market_store.writing() as db:
            for statement in ("UPDATE market_sources SET name = 'x'", "DELETE FROM market_source_reviews"):
                with self.subTest(statement), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(statement)


class FetchTests(MarketCase):
    def fetch(self, source, answer=(b"Inhalt", "text/html"), url=URL):
        self.calls = []

        def load(*args):
            self.calls.append(args)
            if isinstance(answer, Exception):
                raise answer
            return answer
        return market_fetch.fetch(source, url, "anna", load)

    def later(self, seconds):
        stamp = (datetime.fromisoformat(clock.utc_now()) + timedelta(seconds=seconds)).isoformat(timespec="microseconds")
        return patch.object(clock, "utc_now", lambda: stamp)

    def test_without_approval_nothing_is_fetched(self):
        source = self.source()
        for decision in (None, "manual", "rejected", "approved"):
            if decision:
                market_store.review_source(source, {**REVIEW, "decision": decision}, "berta")
            with self.subTest(decision):
                if decision == "approved":
                    self.assertEqual(self.fetch(source), "new")
                else:
                    with self.assertRaises(ValueError):
                        self.fetch(source)
                    self.assertEqual((self.calls, self.rows("market_fetches")), ([], 0))
        market_store.review_source(source, {**REVIEW, "decision": "manual"}, "berta")
        with market_store.writing() as db, self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO market_fetches (source_id, review_id, url, started_by, started_at) SELECT ?, MIN(id) + 2, ?, 'a', 'b' FROM market_source_reviews", (source, URL))

    def test_other_hosts_are_refused_also_after_a_redirect(self):
        source = self.source(decision="approved")
        with self.assertRaises(ValueError):
            self.fetch(source, url="https://andere.example/")
        self.assertEqual(self.calls, [])
        redirect = market_fetch._SameHost("markt.example")
        for target in ("https://andere.example/", "http://markt.example/"):
            with self.subTest(target), self.assertRaises(ValueError):
                redirect.redirect_request(None, None, 302, "", {}, target)

    def test_interval_and_daily_limit(self):
        source = self.source(decision="approved")
        noon = datetime.fromisoformat(clock.day_start("2026-06-01")) + timedelta(hours=12)
        outcomes = []
        for seconds in (0, 5, 11, 60, 86400):
            stamp = (noon + timedelta(seconds=seconds)).isoformat(timespec="microseconds")
            with patch.object(clock, "utc_now", lambda: stamp):
                try:
                    outcomes.append(self.fetch(source))
                except ValueError as error:
                    outcomes.append(str(error)[:8])
        self.assertEqual(outcomes, ["new", "Zwischen", "unchanged", "Die Zahl", "unchanged"])
        self.assertEqual((self.rows("market_fetches"), self.rows("market_snapshots")), (3, 1))

    def test_refusal_blocks_until_a_new_review(self):
        refused = lambda code: urllib.error.HTTPError(URL, code, "", {}, io.BytesIO())
        for number, answer in enumerate((refused(403), refused(429), (b"<html>Please solve the CAPTCHA</html>", "text/html"))):
            with self.subTest(number):
                source = market_store.add_source({"name": "x", "kind": "product_page", "url": f"{URL}/{number}"}, "anna")
                market_store.review_source(source, REVIEW, "berta")
                self.assertEqual(self.fetch(source, answer), "blocked")
                with self.later(60):
                    with self.assertRaises(ValueError):
                        self.fetch(source)
                    self.assertEqual(self.calls, [])
                    market_store.review_source(source, REVIEW, "berta")
                    self.assertEqual(self.fetch(source), "new")

    def test_failures_are_recorded(self):
        source = self.source(decision="approved")
        self.assertEqual(self.fetch(source, OSError()), "failed")
        self.assertEqual((self.rows("market_fetch_results"), self.rows("market_snapshots")), (1, 0))


class ValueTests(MarketCase):
    def setUp(self):
        super().setUp()
        self.source_id = self.source()
        self.product = market_store.add_product({"provider": "Beispiel AG", "name": "Basis"}, "anna")

    def add(self, **changes):
        return market_store.add_value(self.product, {"source_id": self.source_id, "topic": "borrowed", "state": "insured", "url": URL, "location": "Tabelle, Zeile 3",
                                                     "read_on": clock.today(), **changes}, "anna")

    def test_every_value_names_source_day_and_place(self):
        for change in ({"url": ""}, {"url": "https://andere.example/"}, {"location": " "}, {"read_on": ""}, {"read_on": "2999-01-01"}, {"source_id": 99}, {"source_id": True}, {"topic": "x"},
                       {"state": "x"}, {"state": []}, {"limit": "0"}, {"limit": 5}, {"state": "unknown", "limit": "5"}, {"more": 1}):
            with self.subTest(change), self.assertRaises((ValueError, LookupError)):
                self.add(**change)
        self.add(limit="20000", deductible="150.50")
        value = market_store.overview()["products"][0]["values"]["borrowed"]
        self.assertEqual((value["limit"], value["deductible"], value["source"], value["location"], value["read_on"]), ("20000", "150.50", "Beispiel", "Tabelle, Zeile 3", clock.today()))

    def test_new_value_keeps_the_old_one(self):
        self.add(state="unknown")
        with self.assertRaises(ValueError):
            self.add(state="unknown")
        self.add(state="not_insured")
        with self.assertRaises(ValueError):
            self.add(read_on="2026-01-01")
        self.assertEqual([item["state"] for item in market_store.product_history(self.product)["history"]], ["not_insured", "unknown"])


class CaptureTests(MarketCase):
    def test_import_is_complete_and_repeatable(self):
        self.assertGreater(market_store.import_captures("anna"), 0)
        self.assertEqual(market_store.import_captures("anna"), 0)
        state = market_store.overview()
        self.assertEqual(len(state["products"]), 5)
        for product in state["products"]:
            self.assertEqual(set(product["values"]), set(topics.TOPICS))
            for value in product["values"].values():
                self.assertTrue(value["source"] and value["url"].startswith("https://") and value["location"] and value["read_on"])
        self.assertNotIn("approved", {source["review"]["decision"] for source in state["sources"]})

    def test_later_own_entry_wins_over_the_import(self):
        market_store.import_captures("anna")
        state = market_store.overview()
        product, source = next(p for p in state["products"] if p["provider"] == "HUK-COBURG"), next(s for s in state["sources"] if s["name"].startswith("HUK"))
        with patch.object(clock, "today", lambda: "2027-01-05"):
            market_store.add_value(product["id"], {"source_id": source["id"], "topic": "abroad", "state": "unknown", "url": source["url"], "location": "Tabelle", "read_on": "2027-01-05"}, "anna")
            self.assertEqual(market_store.import_captures("anna"), 0)
        found = next(p for p in market_store.overview()["products"] if p["id"] == product["id"])
        self.assertEqual(found["values"]["abroad"]["state"], "unknown")


class ComparisonTests(MarketCase):
    def test_own_tariffs_answer_with_their_rule(self):
        known = {version: topics.own_answers(item) for (_, version), item in VERSIONS.items()}
        self.assertEqual([version for version, answers in known.items() if answers is None], [v for v in known if v != "demo-4"])
        answers = known["demo-4"]
        self.assertEqual(set(answers), set(topics.TOPICS))
        self.assertEqual((answers["borrowed"]["limit"], answers["borrowed"]["deductible"]), ("50000", "150"))
        self.assertEqual(answers["rented_room"]["limit"], "5000000")

    def test_market_data_stays_apart_from_contracts_and_customers(self):
        market_store.import_captures("anna")
        self.assertFalse(contracts_path().exists())
        with market_store.reading() as db:
            columns = {row["name"] for table in market_store._TABLES for row in db.execute(f"PRAGMA table_info({table})")}
        self.assertFalse({name for name in columns if "customer" in name or "policy" in name or "claim" in name})
        for path in Path(models.__file__).parent.glob("*.py"):
            text = path.read_text(encoding="utf-8")
            self.assertFalse("customers" in text or "policies" in text, path.name)


class RouteTests(MarketCase):
    def test_flow_and_roles(self):
        base = "/api/internal/market"
        empty = request(base, user=STAFF).json()
        self.assertEqual((empty["products"], empty["sources"], empty["can_review"]), ([], [], False))
        self.assertFalse(market_path().exists())
        self.assertEqual(request(base, user=USERS["customer"]).status, 403)
        source = request(f"{base}/sources", {"name": "Beispiel", "kind": "ipid", "url": URL}, STAFF).json()["id"]
        self.assertEqual(request(f"{base}/sources/{source}/reviews", REVIEW, STAFF).status, 403)
        self.assertEqual(request(f"{base}/sources/{source}/reviews", REVIEW, LEGAL).status, 200)
        self.assertEqual(request(f"{base}/sources/99/reviews", REVIEW, LEGAL).status, 404)
        product = request(f"{base}/products", {"provider": "Beispiel AG", "name": "Basis"}, STAFF).json()["id"]
        value = {"source_id": source, "topic": "abroad", "state": "not_insured", "url": URL, "location": "Seite 2", "read_on": clock.today()}
        self.assertEqual(request(f"{base}/products/{product}/values", value, STAFF).status, 200)
        self.assertEqual(request(f"{base}/products/{product}/values", [], STAFF).status, 400)
        self.assertEqual(request(f"{base}/products/{product}", user=STAFF).json()["product"]["history"][0]["state_label"], "Nicht versichert")
        self.assertEqual(request(f"{base}/products/99", user=STAFF).status, 404)
        self.assertGreater(request(f"{base}/captures", {}, STAFF).json()["added"], 0)


if __name__ == "__main__":
    unittest.main()
