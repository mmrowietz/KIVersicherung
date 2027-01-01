"""Gemeinsame Ausgangslage für Tests zum Zahlungsverkehr: laufender Vertrag von Ada und erfundene Kontoauszüge."""
from contextlib import closing
from datetime import date, timedelta
from unittest.mock import patch

from business_time import today
from demo_customers import DEMO_CUSTOMER
from holder_case import RISK, HolderCase
from backend.auth import service as auth
from backend.database import applications as store
from backend.jobs import bank_sample
from backend.modules.products.demo_tariff import calculate_demo

TODAY = today().isoformat()
IBAN, OTHER_IBAN = bank_sample.PAYERS[0], bank_sample.PAYERS[1]
ADA = f"{DEMO_CUSTOMER['first_name']} {DEMO_CUSTOMER['last_name']}"
LISTED = "Zarkon Testowitsch"  # Steht auf der erfundenen Liste


class BankCase(HolderCase):
    begins_in = -40

    def setUp(self):
        super().setUp()
        self.balance = "1000.00"
        self.invoice = store.policy_account(self.pid)["invoices"][0]

    def entry(self, amount, purpose=None, name=ADA, iban=IBAN, **more):
        return {"amount": str(amount), "purpose": purpose, "name": name, "iban": iban, **more}

    def load(self, *items, day=None, **more):
        """Liest einen Auszug ein, der an den vorigen anschließt."""
        content = bank_sample.statement(items, day or TODAY, self.balance, **more)
        result = store.import_statement(content, "tester")
        self.balance = store.bank_overview()["statements"][0]["closing"]
        return result

    def account(self, policy=None, day=None):
        return store.policy_account(policy or self.pid, day)

    def contract(self, first, last, start=-40, **more):
        """Weiterer Kunde mit eigenem Vertrag."""
        begin = str(today() + timedelta(days=start))
        with self.at(min(begin, TODAY)):
            app = store.submit(RISK, calculate_demo(RISK), begin, customer=dict(DEMO_CUSTOMER, first_name=first, last_name=last, street=last, email=last.lower() + "@example.invalid", **more))
            return store.issue(app["id"])["policy_id"], app["customer_id"]

    def waiting(self):
        return store.bank_overview()["waiting"]

    def recent(self):
        return store.bank_overview()["recent"]

    def rows(self, sql, *values):
        with closing(store.open_store()) as db:
            return [dict(row) for row in db.execute(sql, values)]

    def documents(self, kind, policy=None):
        return [row for row in self.rows("SELECT * FROM documents WHERE policy_id = ? AND kind = ?", policy or self.pid, kind)]

    def portal(self, name, customer):
        auth.create_user(name, "Ein-langes-Testwort-1", ["customer"], customer)

    def later(self, days):
        return str(date.fromisoformat(TODAY) + timedelta(days=days))

    def no_list(self):
        return patch("backend.database.sanctions_store._read", side_effect=OSError("nicht erreichbar"))
