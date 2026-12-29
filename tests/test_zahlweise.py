"""Zahlweise mit Raten, Mahnung je Rate und Lastschriftmandate."""
import json
import os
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
from portal_confirmation import confirm
from backend.database import applications as store
from backend.database import explorer
from backend.jobs import daily
from backend.modules.billing import installments, mandates
from backend.modules.policies.periods import one_year_later
from backend.modules.products import catalog
from backend.modules.products.demo_tariff import DEMO_VERSION, calculate_demo
from backend.modules.products.payment_plan import PaymentPlanRules

SINGLE = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
# Öffentlich bekannte Beispiel-IBANs, keine echten Konten.
IBAN, OTHER = "DE89 3704 0044 0532 0130 00", "AT61 1904 3002 3457 3201"
RAW = IBAN.replace(" ", "")


class PlanTests(unittest.TestCase):
    def test_installments_always_sum_to_the_cent(self):
        start = date(2028, 1, 31)
        for amount in ("0.01", "0.11", "50.38", "99.99", "1234.57"):
            for frequency in ("yearly", "quarterly", "monthly"):
                for days in (1, 45, 200, 366):
                    parts = installments.plan(amount, start, start + timedelta(days=days), frequency, start)
                    self.assertEqual(sum(D(a) for _, a in parts), D(amount), (amount, frequency, days))
                    self.assertTrue(all(D(a) > 0 for _, a in parts))

    def test_due_dates_follow_the_start_day_and_never_precede_the_first_due_date(self):
        start = date(2028, 1, 31)
        dues = [due for due, _ in installments.plan("120.00", start, date(2029, 1, 31), "monthly", start)]
        self.assertEqual((len(dues), dues[1], dues[2]), (12, "2028-02-29", "2028-03-31"))
        late = installments.plan("120.00", start, date(2029, 1, 31), "quarterly", date(2028, 6, 1))
        self.assertEqual([due for due, _ in late], ["2028-06-01", "2028-06-01", "2028-07-31", "2028-10-31"])

    def test_rules_are_validated(self):
        for options in ((), (("monthly", D(0)),), (("yearly", D(0)),) * 2, (("yearly", D(-1)),), (("yearly", D(0)), ("weekly", D(0)))):
            with self.assertRaises(ValueError):
                PaymentPlanRules("v1", options)

    def test_iban_check_and_mask(self):
        self.assertEqual(mandates.normalize_iban(IBAN.lower()), RAW)
        for value in ("DE88370400440532013000", RAW[:-1], RAW + "0", "US89370400440532013000", "", None, 5, "DE٨٩" + RAW[4:]):
            with self.assertRaises(ValueError) as caught:
                mandates.normalize_iban(value)
            if value:
                self.assertNotIn(str(value), str(caught.exception))
        self.assertEqual(mandates.mask_iban(RAW), "DE** **** 3000")


class PaymentTermsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()
        self.start = today() + timedelta(days=30)
        self.second = one_year_later(self.start)
        self.premium = D(calculate_demo(SINGLE)["premium"])

    def policy(self, frequency="monthly", end=None):
        app = store.submit(SINGLE, calculate_demo(SINGLE), str(self.start), customer=DEMO_CUSTOMER, end=end,
                           payment_frequency=frequency)
        self.app, self.customer = app["id"], app["customer_id"]
        return store.issue(app["id"])["policy_id"]

    def day(self, offset):
        return str(self.start + timedelta(days=offset))

    def on(self, day):
        return patch.object(store.clock, "utc_now", return_value=str(day) + "T12:00:00.000000+00:00")

    def account(self, policy, today=None):
        current = store.policy_account(policy, today)
        opened = sum(D(e["open"]) for e in current["invoices"] + current["payments"])
        self.assertEqual(opened, D(current["balance"]))
        for invoice in current["invoices"]:
            if invoice["installments"]:
                self.assertEqual(sum(D(r["amount"]) for r in invoice["installments"]), D(invoice["amount"]))
                self.assertEqual(sum(D(r["open"]) for r in invoice["installments"]), D(invoice["open"]))
        return current

    def rows(self, sql, *params):
        with closing(store.open_store()) as db:
            return [dict(r) for r in db.execute(sql, params)]

    def letters(self, kind):
        return [r["content"] for r in self.rows("SELECT content FROM documents WHERE kind = ? ORDER BY rowid", kind)]

    def pay(self, policy, amount, invoice=None):
        store.record_payment(policy, str(amount), today().isoformat(), "tester", invoice)

    def test_monthly_policy_is_billed_once_with_twelve_installments(self):
        invoice, = self.account(self.policy())["invoices"]
        self.assertEqual((D(invoice["amount"]), len(invoice["installments"])), (self.premium, 12))
        self.assertEqual(invoice["installments"][0]["due_date"], self.day(0))
        self.assertIn("Zahlbar in 12 Raten:", self.letters("invoice")[0])

    def test_yearly_stays_a_single_due_amount(self):
        invoice, = self.account(self.policy("yearly"))["invoices"]
        self.assertEqual(invoice["installments"], [])
        self.assertIn("Fällig am:", self.letters("invoice")[0])

    def test_payment_settles_the_oldest_installment_and_only_due_ones_are_overdue(self):
        policy = self.policy()
        parts = self.account(policy)["invoices"][0]["installments"]
        self.pay(policy, parts[0]["amount"], self.account(policy)["invoices"][0]["id"])
        self.assertEqual(self.account(policy, self.day(5))["overdue"], "0.00")
        later = self.account(policy, str(date.fromisoformat(parts[1]["due_date"]) + timedelta(days=1)))
        self.assertEqual((later["overdue"], later["invoices"][0]["status"]), (parts[1]["amount"], "overdue"))
        self.assertEqual([r["status"] for r in later["invoices"][0]["installments"][:3]], ["settled", "overdue", "open"])

    def test_cancellation_credit_removes_the_last_installments_first(self):
        policy = self.policy()
        store.cancel(policy, self.day(100), reason="customer_request")
        premium, credit = self.account(policy)["invoices"]
        opened = [D(r["open"]) for r in premium["installments"]]
        self.assertEqual(opened[:3], [D(r["amount"]) for r in premium["installments"][:3]])
        self.assertEqual(opened[4:], [D(0)] * 8)
        self.assertEqual(sum(opened), self.premium + D(credit["amount"]))

    def test_each_overdue_installment_gets_its_own_dunning_case(self):
        policy = self.policy()
        parts = self.account(policy)["invoices"][0]["installments"]
        days = [str(date.fromisoformat(r["due_date"]) + timedelta(days=1)) for r in parts[:2]]
        self.assertEqual([daily.run_dunning(day)["failed"] for day in days], [0, 0])
        first, second = self.account(policy, days[1])["dunning"]["cases"]
        self.assertEqual((first["items"], second["items"]), ([parts[0]["id"]], [parts[1]["id"]]))
        self.assertEqual(first["notices"][0]["amount"], parts[0]["amount"])
        self.assertIn("Rate 1 von 12", self.letters("dunning")[0])
        self.pay(policy, parts[0]["amount"])
        cases = self.account(policy, days[1])["dunning"]["cases"]
        self.assertEqual([bool(c["ended_at"]) for c in cases], [True, False])

    def test_change_applies_to_the_next_unbilled_year_only(self):
        policy = self.policy("yearly")
        changed = store.change_payment_frequency(policy, "quarterly", "tester", "Wunsch")
        self.assertEqual(changed["effective_at"], str(self.second))
        with self.assertRaisesRegex(ValueError, "bereits vereinbart"):
            store.change_payment_frequency(policy, "quarterly", "tester")
        self.assertEqual(self.account(policy)["payment_terms"]["next"], {"frequency": "quarterly", "effective_at": str(self.second)})
        self.assertEqual(daily.run(str(self.second - timedelta(days=10)))["created"], 1)
        first, second = self.account(policy)["invoices"]
        self.assertEqual((len(first["installments"]), len(second["installments"])), (0, 4))
        self.assertEqual(self.account(policy, str(self.second))["payment_terms"]["frequency"], "quarterly")
        self.assertIn("vierteljährlich", self.letters("payment_terms")[0])
        # Nach der Folgerechnung wirkt die nächste Änderung erst ein Jahr später.
        again = store.change_payment_frequency(policy, "yearly", "tester")
        self.assertEqual(again["effective_at"], str(one_year_later(self.second)))
        self.assertEqual([r["frequency"] for r in self.rows("SELECT frequency FROM payment_frequencies ORDER BY id")],
                         ["yearly", "quarterly", "yearly"])

    def test_change_needs_a_following_period_and_an_offered_frequency(self):
        policy = self.policy("yearly", end=self.day(100))
        with self.assertRaisesRegex(ValueError, "kein weiterer"):
            store.change_payment_frequency(policy, "monthly", "tester")
        for value in ("weekly", None, []):
            with self.assertRaisesRegex(ValueError, "nicht an"):
                store.change_payment_frequency(policy, value, "tester")
        with self.assertRaisesRegex(ValueError, "nicht an"):
            store.submit(SINGLE, calculate_demo(SINGLE), str(self.start), customer=DEMO_CUSTOMER, payment_frequency="weekly")

    def test_surcharge_is_part_of_the_premium_and_stays_out_of_later_settlements(self):
        rules = PaymentPlanRules("surcharge-v1", (("yearly", D(0)), ("monthly", D(5))))
        key = (DEMO_VERSION.product.id, DEMO_VERSION.version)
        with patch.dict(catalog.VERSIONS, {key: replace(DEMO_VERSION, payment_plan_rules=rules)}):
            policy = self.policy()
        invoice, = self.account(policy)["invoices"]
        self.assertEqual(D(invoice["amount"]), (self.premium * D("1.05")).quantize(D("0.01")))
        self.assertIn("5 % Zuschlag", self.letters("invoice")[0])
        # Eine Anschriftsänderung ohne Beitragswirkung darf den Zuschlag nicht gutschreiben.
        store.change_customer(self.customer, {"street": "Neuer Weg"}, self.day(10), "Umzug")
        self.assertEqual(len(self.account(policy)["invoices"]), 1)

    def test_mandate_is_granted_replaced_and_revoked_with_history(self):
        policy = self.policy()
        first = store.grant_mandate(policy, "Ada Beispiel", IBAN, "tester")
        self.assertEqual(first["iban"], "DE** **** 3000")
        with self.assertRaisesRegex(ValueError, "bereits ein Mandat"):
            store.grant_mandate(policy, "Ada Beispiel", RAW, "tester")
        second = store.grant_mandate(policy, "Ada Beispiel", OTHER, "tester")
        self.assertNotEqual(first["reference"], second["reference"])
        store.revoke_mandate(policy, "tester")
        with self.assertRaisesRegex(ValueError, "kein Mandat"):
            store.revoke_mandate(policy, "tester")
        state = self.account(policy)["mandate"]
        self.assertIsNone(state["active"])
        self.assertEqual([m["ended_kind"] for m in state["ended"]], ["replaced", "revoked"])
        self.assertEqual(len(self.letters("mandate")), 3)

    def test_mandate_needs_a_running_contract_and_failures_leave_no_trace(self):
        policy = self.policy(end=self.day(10))
        store.grant_mandate(policy, "Ada Beispiel", IBAN, "tester")
        for holder, iban in (("", OTHER), ("Ada", "DE00"), (None, OTHER)):
            with self.assertRaises(ValueError):
                store.grant_mandate(policy, holder, iban, "tester")
        with self.on(self.day(10)), self.assertRaisesRegex(ValueError, "bestehenden Vertrag"):
            store.grant_mandate(policy, "Ada", OTHER, "tester")
        with patch("backend.modules.documents.service.create_mandate_document", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                store.grant_mandate(policy, "Ada", OTHER, "tester")
        self.assertEqual(len(self.rows("SELECT * FROM sepa_mandates")), 1)
        self.assertEqual(self.rows("SELECT * FROM sepa_mandate_endings"), [])

    def test_full_iban_appears_only_in_its_own_column(self):
        policy = self.policy()
        store.grant_mandate(policy, "Ada Beispiel", IBAN, "tester")
        store.revoke_mandate(policy, "tester")
        for table in explorer.tables("contracts"):
            page = explorer.records("contracts", table["name"], size=100)
            self.assertNotIn(RAW, json.dumps(page), table["name"])
            for row in self.rows(f'SELECT * FROM "{table["name"]}"'):
                self.assertNotIn(RAW, json.dumps({k: v for k, v in row.items() if k != "iban"}), table["name"])
        self.assertEqual(explorer.records("contracts", "sepa_mandates")["rows"][0]["iban"], "DE** **** 3000")
        self.assertEqual(explorer.records("contracts", "sepa_mandates", query=RAW[4:12])["total"], 0)

    def test_customers_manage_only_their_own_contracts(self):
        policy = self.policy()
        own, stranger = (dict(USERS["customer"], customer_id=c) for c in (self.customer, "someone-else"))
        base = f"/api/customer/policies/{policy}/"
        calls = (("payment-frequency", {"frequency": "yearly"}), ("mandate", {"account_holder": "Ada", "iban": IBAN}),
                 ("mandate/revoke", {}))
        for path, body in calls:
            self.assertEqual(request(base + path, body, stranger).status, 404, path)
        confirm(user=own)
        for path, body in calls:
            done = request(base + path, body, own)
            self.assertEqual(done.status, 200, path)
            self.assertNotIn(RAW, json.dumps(done.json()))
        account = request(base + "account", None, own)
        self.assertNotIn("recorded_by", json.dumps(account.json()))
        self.assertEqual(request(base + "mandate", {"account_holder": "Ada", "iban": IBAN, "x": 1}, own).status, 400)
        self.assertEqual(request(f"/api/internal/policies/{policy}/mandate", {"account_holder": "Ada", "iban": IBAN},
                                 USERS["internal"]).status, 200)

    def test_existing_contracts_stay_yearly_after_the_migration(self):
        policy = self.policy("yearly")
        path = os.path.join(os.environ["KIV_DATA_DIR"], "automation.db")
        with closing(sqlite3.connect(path)) as db, db:
            for table in ("payment_frequencies", "sepa_mandate_endings", "sepa_mandates"):
                db.execute(f"DROP TABLE {table}")
            db.execute("ALTER TABLE dunning_case_items DROP COLUMN installment_id")
            db.execute("DROP TABLE invoice_installments")
            db.execute("ALTER TABLE applications DROP COLUMN payment_frequency")
            for column in ("payment_frequency", "surcharge_percent", "payment_ruleset"):
                db.execute(f"ALTER TABLE invoices DROP COLUMN {column}")
            db.execute("PRAGMA user_version = 10")
        current = self.account(policy)
        self.assertEqual((current["payment_terms"]["frequency"], current["payment_terms"]["next"]["frequency"]), ("yearly", "yearly"))
        self.assertEqual(store.list_applications()[0]["payment_frequency"], "yearly")
        store.change_policy(policy, {"family": "Couple"}, self.day(5), "Heirat")
        self.assertEqual(daily.run(str(self.second))["failed"], 0)


if __name__ == "__main__":
    unittest.main()
