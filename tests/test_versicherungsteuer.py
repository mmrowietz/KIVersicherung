"""Versicherungsteuer auf Rechnungen, Nachbelastungen und Gutschriften."""
import os
import random
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal as D
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.billing.service import _one_year_later
from backend.modules.products import catalog
from backend.modules.products.demo_tariff import DEMO_VERSION, calculate_demo
from backend.modules.products.insurance_tax import LineTax, TaxRate, included

SINGLE = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}


def tax_rules(*rates, version="v2"):
    """Alle Produktversionen mit anderer Steuerregel."""
    line = LineTax("privathaftpflicht", version, tuple(TaxRate(day, D(percent)) for day, percent in rates)) if rates else None
    return patch.dict(catalog.VERSIONS, {key: replace(value, tax_rules=line) for key, value in catalog.VERSIONS.items()})


class RuleTests(unittest.TestCase):
    def test_tax_is_taken_out_of_the_gross_amount(self):
        for gross, percent, tax in (("119.00", "19", "19.00"), ("50.00", "19", "7.98"), ("0.01", "19", "0.00"), ("0.04", "19", "0.01"),
                                    ("100.00", "0", "0.00"), ("0", "19", "0.00")):
            with self.subTest(gross=gross, percent=percent):
                self.assertEqual(str(included(gross, D(percent))), tax)

    def test_rate_follows_its_start_day(self):
        line = LineTax("x", "v", (TaxRate(date(2020, 1, 1), D(16)), TaxRate(date(2027, 1, 1), D(19))))
        self.assertEqual([line.percent_at(date(2026, 12, 31)), line.percent_at(date(2027, 1, 1))], [16, 19])
        with self.assertRaisesRegex(ValueError, "kein Versicherungsteuersatz"):
            line.percent_at(date(2019, 12, 31))

    def test_rules_are_validated(self):
        rate = TaxRate(date(2020, 1, 1), D(19))
        for broken in (lambda: TaxRate("2020-01-01", D(19)), lambda: TaxRate(date(2020, 1, 1), 19), lambda: TaxRate(date(2020, 1, 1), D(-1)),
                       lambda: TaxRate(date(2020, 1, 1), D(100)), lambda: TaxRate(date(2020, 1, 1), D("NaN")), lambda: LineTax("x", "v", ()),
                       lambda: LineTax("x", "v", (rate, rate)), lambda: LineTax("x", "v", (rate, TaxRate(date(2019, 1, 1), D(16)))),
                       lambda: LineTax("", "v", (rate,)), lambda: replace(DEMO_VERSION, tax_rules=LineTax("andere", "v", (rate,)))):
            with self.assertRaises(ValueError):
                broken()

    def test_every_product_version_has_a_tax_rule(self):
        for key, version in catalog.VERSIONS.items():
            self.assertEqual(version.tax_rules.percent_at(today()), 19, key)


class InvoiceTaxTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()
        self.start = today() + timedelta(days=30)
        self.second = _one_year_later(self.start)

    def policy(self, frequency="yearly"):
        app = store.submit(SINGLE, calculate_demo(SINGLE), str(self.start), customer=DEMO_CUSTOMER, payment_frequency=frequency)
        self.customer = app["customer_id"]
        return store.issue(app["id"])["policy_id"]

    def change(self, pid, family, offset):
        store.change_policy(pid, {"family": family}, str(self.start + timedelta(days=offset)), "Test")

    def rows(self, sql, *params):
        with closing(store.open_store()) as db:
            return [dict(row) for row in db.execute(sql, params)]

    def invoices(self):
        return self.rows("SELECT * FROM invoices ORDER BY number")

    def check(self, invoices):
        for i in invoices:
            self.assertEqual(D(i["net_amount"]) + D(i["tax_amount"]), D(i["amount"]), i)
        gross, tax = (sum((D(i[key]) for i in invoices), D(0)) for key in ("amount", "tax_amount"))
        self.assertEqual(tax, included(gross, D(invoices[0]["tax_rate"])))

    def test_first_invoice_and_document_state_the_tax(self):
        self.policy()
        [invoice] = self.invoices()
        self.assertEqual((invoice["amount"], invoice["tax_rate"], invoice["tax_ruleset"]), (calculate_demo(SINGLE)["premium"], "19", "phv-steuer-v1"))
        self.check([invoice])
        texts = {row["kind"]: row["content"] for row in self.rows("SELECT kind, content FROM documents")}
        self.assertIn(f"{invoice['net_amount']} EUR ohne Steuer und {invoice['tax_amount']} EUR Versicherungsteuer (19 %)", texts["invoice"])
        self.assertIn("einschließlich Versicherungsteuer", texts["policy"])

    def test_corrections_add_up_to_the_tax_on_the_owed_premium(self):
        pid, chance = self.policy(), random.Random(14)
        for step in range(8):
            self.change(pid, "Couple" if step % 2 == 0 else "Single", chance.randrange(1, 360))
            self.check(self.invoices())
        self.assertEqual({i["kind"] for i in self.invoices()}, {"premium", "adjustment", "credit"})

    def test_withdrawal_returns_the_whole_tax(self):
        app = store.submit(SINGLE, calculate_demo(SINGLE), str(self.start), customer=DEMO_CUSTOMER)
        store.issue(app["id"])
        store.revoke_application(app["id"], reason="customer_request")
        first, credit = self.invoices()
        self.assertEqual(D(credit["tax_amount"]), -D(first["tax_amount"]))
        self.check([first, credit])

    def test_installments_do_not_change_the_statement(self):
        self.policy("monthly")
        self.check(self.invoices())
        self.assertEqual(sum(D(r["amount"]) for r in self.rows("SELECT amount FROM invoice_installments")), D(self.invoices()[0]["amount"]))

    def test_rate_change_affects_later_years_but_not_corrections(self):
        pid = self.policy()
        with tax_rules((date(2007, 1, 1), "19"), (self.second, "21")):
            self.assertEqual(daily.run(str(self.second - timedelta(days=5)))["failed"], 0)
            self.change(pid, "Couple", 100)
        rows = [(i["kind"], i["period_from"] == str(self.second), i["tax_rate"], i["tax_ruleset"]) for i in self.invoices()]
        self.assertEqual(sorted(rows), [("adjustment", False, "19", "phv-steuer-v1"), ("adjustment", True, "21", "v2"),
                                        ("premium", False, "19", "phv-steuer-v1"), ("premium", True, "21", "v2")])
        for later in (False, True):
            self.check([i for i in self.invoices() if (i["period_from"] == str(self.second)) == later])

    def test_without_a_valid_rate_nothing_is_issued(self):
        for rates in ((), ((date(2099, 1, 1), "19"),)):
            app = store.submit(SINGLE, calculate_demo(SINGLE), str(self.start), customer=DEMO_CUSTOMER)
            with self.subTest(rates=rates), tax_rules(*rates), self.assertRaisesRegex(ValueError, "teuer"):
                store.issue(app["id"])
        self.assertEqual((self.invoices(), self.rows("SELECT * FROM issued_policies"), self.rows("SELECT * FROM documents")), ([], [], []))

    def test_database_rejects_missing_wrong_or_changed_statements(self):
        self.policy()
        with closing(store.open_store()) as db:
            columns = [row[1] for row in db.execute("PRAGMA table_info(invoices)")]
            base = dict(self.invoices()[0], id="x", number="x", period_from="2001-01-01")
            for wrong in ({"tax_amount": None}, {"net_amount": None}, {"tax_rate": None}, {"tax_ruleset": None}, {"tax_amount": "0.01"}):
                row = {**base, **wrong}
                with self.subTest(wrong=wrong), self.assertRaisesRegex(sqlite3.IntegrityError, "tax statement"):
                    db.execute(f"INSERT INTO invoices ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})", [row[c] for c in columns])
            for column in ("amount", "net_amount", "tax_amount", "tax_rate"):
                with self.subTest(column=column), self.assertRaisesRegex(sqlite3.IntegrityError, "final"):
                    db.execute(f"UPDATE invoices SET {column} = '1'")

    def test_older_invoices_stay_unchanged_and_corrections_state_the_tax(self):
        pid = self.policy()
        with closing(store.open_store()) as db, db:
            db.executescript("DROP TRIGGER invoice_states_tax; DROP TRIGGER invoice_tax_is_final;")
            for column in ("net_amount", "tax_rate", "tax_amount", "tax_ruleset"):
                db.execute(f"ALTER TABLE invoices DROP COLUMN {column}")
            db.execute("PRAGMA user_version = 21")
        old = self.invoices()[0]
        self.assertEqual((old["tax_rate"], old["tax_amount"], old["amount"]), (None, None, calculate_demo(SINGLE)["premium"]))
        self.change(pid, "Couple", 100)
        self.assertEqual(self.invoices()[0], old)
        added = self.invoices()[1]
        self.assertEqual((added["kind"], added["tax_rate"]), ("adjustment", "19"))
        owed = D(old["amount"]) + D(added["amount"])
        self.assertEqual(D(added["tax_amount"]), included(owed, D(19)) - included(old["amount"], D(19)))

    def test_api_shows_the_tax_to_staff_and_customer(self):
        pid = self.policy()
        for area, user in (("internal", USERS["internal"]), ("customer", dict(USERS["customer"], customer_id=self.customer))):
            for part in ("invoices", "account"):
                answer = request(f"/api/{area}/policies/{pid}/{part}", user=user)
                self.assertEqual(answer.status, 200)
                body = answer.json()
                invoice = body.get("account", body)["invoices"][0]
                self.assertEqual((invoice["tax_rate"], D(invoice["net_amount"]) + D(invoice["tax_amount"])), ("19", D(invoice["amount"])))


if __name__ == "__main__":
    unittest.main()
