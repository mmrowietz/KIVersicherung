"""Gemeinsame Ausgangslage für Tests zu Versicherungsnehmern: ein Vertrag von Ada, zweite Person Berta."""
import os
import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch

from business_time import today
from demo_customers import DEMO_CUSTOMER
from backend.database import applications as store
from backend.database.paths import contracts_path
from backend.modules.policies import holders, renewals
from backend.modules.products.demo_tariff import calculate_demo

RISK = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
BERTA = {"first_name": "Berta", "last_name": "Muster", "street": "Anderer Weg", "house_number": "2",
         "postal_code": "80331", "city": "Musterstadt", "email": "berta@example.invalid"}


_empty = {}


def empty_store():
    """Leerer, migrierter Bestand. Er wird je Testlauf einmal aufgebaut und dann kopiert."""
    if "data" not in _empty:
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "leer.db"
            store.open_store(path).close()
            _empty["data"] = path.read_bytes()
    return _empty["data"]


def use_empty_store(path=None):
    """Legt den leeren Bestand für den Test ab, ohne Angabe im Datenordner, statt ihn neu zu migrieren."""
    (path or contracts_path()).write_bytes(empty_store())


def formerly_rejected(policy_id):
    """Ablehnung der Verlängerung, wie sie bis zur Regel ``renewal-run-demo-v1`` ohne eine Person entstand."""
    with closing(store.open_store()) as db, db:
        end, now = renewals.agreed_end(db, policy_id), store.clock.utc_now()
        renewals.record(db, policy_id, holders.holder_at(db, policy_id, end), "rejected", end, {
            "reason": "Annahmeregel", "ruleset": "phv-renewal-demo-v1", "acceptance_ruleset": "phv-acceptance-demo-v2", "details": {}}, now)


class HolderCase(unittest.TestCase):
    risk, term_days = RISK, None  # Tarifmerkmale und Laufzeit, ohne Laufzeit unbefristet
    begins_in = 1  # Tage bis zum Versicherungsbeginn, negativ für einen laufenden Vertrag

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for item in (patch.dict(os.environ, {"KIV_DATA_DIR": temp.name}),):
            item.start()
            self.addCleanup(item.stop)
        contracts_path().write_bytes(empty_store())
        self.start = today() + timedelta(days=self.begins_in)
        with self.at(str(min(self.start, today()))):
            self.term_end = str(self.start + timedelta(days=self.term_days)) if self.term_days else None
            app = store.submit(self.risk, calculate_demo(self.risk), str(self.start), customer=DEMO_CUSTOMER, end=self.term_end)
            self.app, self.ada = app["id"], app["customer_id"]
            self.pid = store.issue(app["id"])["policy_id"]
        self.premium = D(calculate_demo(self.risk)["premium"])
        self.switch = self.day(100)

    def day(self, offset):
        return str(self.start + timedelta(days=offset))

    def at(self, day):
        """Stellt die Uhr aller Schreibwege auf den Beginn eines fachlichen Tages, mit weiterlaufenden Mikrosekunden."""
        ticks, start = iter(range(1, 999999)), store.clock.day_start(str(day))
        now = lambda: start.replace(".000000", f".{next(ticks):06d}")
        stack = [patch(name + ".utc_now", now) for name in (
            "backend.database.clock", "backend.modules.policies.endorsements", "backend.modules.customers.identity",
            "backend.modules.customers.repository")]
        outer = unittest.mock.MagicMock()
        outer.__enter__ = lambda _: [p.start() for p in stack]
        outer.__exit__ = lambda *_: [p.stop() for p in stack] and False
        return outer

    def change(self, day=None, person=BERTA, **options):
        values = dict(family="Couple", children=1, reason="Trennung", actor="tester", birth_date="1980-05-05")
        values.update({"customer": person} if "customer_id" not in options else {}, **options)
        return store.change_holder(self.pid, day or self.switch, **values)["customer_id"]

    def rows(self, sql, *params):
        with closing(store.open_store()) as db:
            return [dict(r) for r in db.execute(sql, params)]

    def account(self, customer=None, today=None):
        return store.policy_account(self.pid, today, customer_id=customer)

    def holder(self, day):
        return store.policy_at(self.pid, day)["customer_id"]

    def assert_consistent(self):
        """Zu jedem Zeitpunkt genau ein vorhandener Kunde, und jeder schuldet genau seine Zeit."""
        spans = store.policy_holders(self.pid)["holders"]
        for left, right in zip(spans, spans[1:]):
            self.assertEqual(left["to"], right["from"])
        self.assertIsNone(spans[-1]["to"])
        known = {r["id"] for r in self.rows("SELECT id FROM customers")}
        self.assertLessEqual({s["customer_id"] for s in spans}, known)
        for table in ("invoices", "payments", "documents", "dunning_cases"):
            self.assertLessEqual({r["customer_id"] for r in self.rows(f"SELECT customer_id FROM {table}")}, known)
