import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import os

from backend.database import applications
from backend.modules.products.age import age_on, with_age
from backend.processes.policy_issuance import service
from demo_customers import DEMO_CUSTOMER

INPUTS = {"postal_code": "10115", "birth_date": "1997-06-01", "family": "Single", "children": 0}


class BirthDateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        self.path = Path(temp.name) / "automation.db"

    def test_age_changes_on_the_birthday(self):
        self.assertEqual(age_on("1997-06-01", "2027-05-31"), 29)
        self.assertEqual(age_on("1997-06-01", "2027-06-01"), 30)
        for invalid in (None, "1997-6-1", "3000-01-01"):
            with self.assertRaises(ValueError):
                with_age({"birth_date": invalid}, "2027-01-01")

    def test_application_uses_age_at_start_and_ignores_sent_age(self):
        app = service.submit({"inputs": dict(INPUTS, age=80), "effective_at": "2027-01-01",
                              "customer": DEMO_CUSTOMER})
        self.assertEqual(app["inputs"]["age"], 29)
        self.assertEqual(applications.list_applications()[0]["inputs"]["birth_date"], "1997-06-01")

    def test_later_repricing_uses_the_age_at_its_effective_date(self):
        app = service.submit({"inputs": INPUTS, "effective_at": "2027-01-01", "customer": DEMO_CUSTOMER})
        policy = applications.issue(app["id"])
        applications.change_policy(policy["policy_id"], {"children": 1}, "2027-07-01", "Geburt")
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT age, birth_date FROM policy_premium_calculations").fetchone()
        self.assertEqual(row, (30, "1997-06-01"))
