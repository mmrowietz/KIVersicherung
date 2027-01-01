import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from backend.auth import service as auth

from backend.database import ai_store, analysis_store, cross_test_store, experiment_store, health_store, legal_store, market_store
from backend.database.applications import open_store
from backend.database.calculation_history import record_calculation
from backend.database.specifications.areas import AREAS
from backend.database.specifications.catalog import WORKFLOWS, specification_catalog, validate_specifications
from backend.database.specifications.datasets import DATASETS
from backend.database.specifications.types import Access
from backend.modules.products.demo_tariff import calculate_demo


class DatabaseSpecificationTests(unittest.TestCase):
    def test_catalog_covers_process_steps_and_physical_tables(self):
        catalog = specification_catalog()
        self.assertTrue(catalog["workflows"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            with closing(open_store(path / "contracts.db")) as db:
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            inputs = dict(postal_code="10115", age=35, family="Single", children=0)
            record_calculation(inputs, calculate_demo(inputs), path / "prices.db")
            with closing(sqlite3.connect(path / "prices.db")) as db:
                tables.update(r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'"))
            with patch.dict(os.environ, {"KIV_DATA_DIR": directory}):
                auth.create_user("spec", "nur-ein-test-kennwort", ["internal"])
                with closing(sqlite3.connect(auth.auth_path())) as db:
                    tables.update(r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'"))
                for own in (legal_store, market_store, experiment_store, analysis_store, ai_store, cross_test_store, health_store):
                    with own.writing() as db:
                        tables.update(r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'"))
            for dataset in DATASETS:
                self.assertTrue(set(dataset.tables) <= tables, dataset.id)

    def test_missing_steps_and_unknown_data_are_rejected(self):
        original = WORKFLOWS[0]
        with self.assertRaises(ValueError):
            validate_specifications((replace(original, steps=original.steps[:-1]), *WORKFLOWS[1:]))
        first = replace(original.steps[0], accesses=(Access("unknown", "read"),))
        with self.assertRaises(ValueError):
            validate_specifications((replace(original, steps=(first, *original.steps[1:])), *WORKFLOWS[1:]))

    def test_each_dataset_belongs_to_exactly_one_area(self):
        first, second = AREAS[:2]
        for areas in (AREAS[1:], (*AREAS, first), (first, replace(second, datasets=(*second.datasets, first.datasets[0])), *AREAS[2:]),
                      (replace(first, datasets=(*first.datasets, "unbekannt")), *AREAS[1:])):
            with self.assertRaises(ValueError):
                validate_specifications(areas=areas)

    def test_read_only_steps_cannot_write(self):
        original = WORKFLOWS[0]
        first = replace(original.steps[0], transaction="read_only", accesses=(Access("customers", "append"),))
        with self.assertRaises(ValueError):
            validate_specifications((replace(original, steps=(first, *original.steps[1:])), *WORKFLOWS[1:]))
