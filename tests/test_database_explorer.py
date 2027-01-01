import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from backend.database import ai_store, analysis_store, explorer, legal_store, market_store
from backend.database.applications import open_store
from backend.database.calculation_history import record_calculation
from backend.modules.products.demo_tariff import calculate_demo
from api_client import USERS, request


class DatabaseExplorerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "demo.db"
        self.missing = Path(self.temp.name) / "missing.db"
        self.databases = {"demo": ("Demo", self.path), "missing": ("Fehlt", self.missing)}
        with sqlite3.connect(self.path) as db:
            db.executescript("""
                CREATE TABLE parents (id INTEGER PRIMARY KEY, name TEXT);
                CREATE TABLE children (id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES parents(id), payload TEXT);
                INSERT INTO parents VALUES (1, 'Alpha'), (2, 'Beta'), (3, 'Gamma');
                INSERT INTO children VALUES (1, 1, '{"status":"active"}');
                CREATE TABLE "quoted""name" (id INTEGER PRIMARY KEY);
            """)

    def test_catalog_schema_and_missing_files(self):
        self.assertEqual([d["available"] for d in explorer.catalog(self.databases)], [True, False])
        tables = {t["name"]: t for t in explorer.tables("demo", self.databases)}
        self.assertEqual(tables["parents"]["count"], 3)
        self.assertEqual(tables["children"]["references"], [{"column": "parent_id", "table": "parents", "target": "id"}])
        self.assertEqual(tables["parents"]["columns"][0]["primary_key"], 1)
        self.assertIn('quoted"name', tables)
        with self.assertRaises(ValueError):
            explorer.tables("missing", self.databases)
        self.assertFalse(self.missing.exists())

    def test_tables_are_grouped_and_unknown_ones_stay_visible(self):
        result = explorer.grouped([{"name": name} for name in ("claims", "customers", "claim_reserves", "event_outbox", "neu")])
        self.assertEqual({t["name"]: (t["area"], t["dataset"]) for t in result["tables"]},
                         {"claims": ("claims", "claims"), "customers": ("customers", "customers"),
                          "claim_reserves": ("claims", "claim_reserves"), "event_outbox": ("operations", "events"),
                          "neu": ("other", "other")})
        self.assertEqual([(a["id"], [d["id"] for d in a["datasets"]]) for a in result["areas"]],
                         [("customers", ["customers"]), ("claims", ["claims", "claim_reserves"]),
                          ("operations", ["events"]), ("other", ["other"])])
        self.assertEqual(explorer.grouped([]), {"tables": [], "areas": []})

    def test_every_real_table_has_an_area(self):
        path = Path(self.temp.name) / "contracts.db"
        inputs = dict(postal_code="10115", age=35, family="Single", children=0)
        prices = Path(self.temp.name) / "prices.db"
        record_calculation(inputs, calculate_demo(inputs), prices)
        with closing(open_store(path)):
            pass
        with patch.dict(os.environ, {"KIV_DATA_DIR": self.temp.name}), legal_store.writing(), market_store.writing(), analysis_store.writing(), ai_store.writing():
            models = ai_store.ai_path()
            laws, market, analysis = legal_store.legal_path(), market_store.market_path(), analysis_store.analysis_path()
        databases = {"contracts": ("Verträge", path), "calculations": ("Beiträge", prices), "legal": ("Recht", laws), "market": ("Markt", market), "analysis": ("Produktentwicklung", analysis), "ai": ("KI-Modelle", models)}
        for key in databases:
            result = explorer.grouped(explorer.tables(key, databases))
            self.assertTrue(result["tables"])
            self.assertEqual([t["name"] for t in result["tables"] if t["area"] == "other"], [])

    def test_accounts_are_named_but_never_opened(self):
        response = request("/api/technical/database", user=USERS["technical"]).json()
        self.assertEqual([item["file"] for item in response["closed"]], ["auth.db", "health.db", "experiments.db"])
        self.assertNotIn("accounts", [item["id"] for item in response["databases"]])
        self.assertEqual(request("/api/technical/database/accounts/tables", user=USERS["technical"]).status, 400)

    def test_pagination_filter_and_readonly(self):
        result = explorer.records("demo", "parents", 2, 2, databases=self.databases)
        self.assertEqual(result["rows"], [{"id": 3, "name": "Gamma"}])
        filtered = explorer.records("demo", "parents", query="bet", databases=self.databases)
        self.assertEqual(filtered["total"], 1)
        self.assertEqual(filtered["rows"][0]["name"], "Beta")
        self.assertEqual(explorer.records("demo", 'quoted"name', databases=self.databases)["total"], 0)
        with self.assertRaises(ValueError):
            explorer.records("demo", "unknown", databases=self.databases)
        with self.assertRaises(ValueError):
            explorer.records("demo", "parents", size=101, databases=self.databases)
        with closing(explorer.connect_readonly("demo", self.databases)) as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("INSERT INTO parents VALUES (4, 'Delta')")

    def test_api_routes(self):
        with patch.object(explorer, "default_databases", lambda: self.databases), \
             patch.object(explorer, "catalog", lambda: [{"id": "demo", "available": True}]), \
             patch.object(explorer, "tables", lambda key: explorer_tables(key, self.databases)), \
             patch.object(explorer, "records", lambda *args: explorer_records(*args, databases=self.databases)):
            handler = request("/api/technical/database/demo/tables/parents?page=2&size=2", user=USERS["technical"])
            self.assertEqual(handler.status, 200)
            self.assertEqual(handler.json()["rows"][0]["name"], "Gamma")
            tables = request("/api/technical/database/demo/tables", user=USERS["technical"]).json()
            self.assertEqual({t["area"] for t in tables["tables"]}, {"other"})
            invalid = request("/api/technical/database/demo/tables/parents?page=bad", user=USERS["technical"])
            self.assertEqual(invalid.status, 400)


explorer_tables = explorer.tables
explorer_records = explorer.records
