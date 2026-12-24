"""Versicherungsnehmerwechsel: Zuordnung, Prüfungen, Abrechnung je Kunde und Sichtbarkeit."""
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal as D
from unittest.mock import patch

from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from backend.database import applications as store
from backend.database.intervals import project_intervals
from backend.jobs import daily
from backend.modules.policies.periods import one_year_later
from backend.modules.products.demo_tariff import calculate_demo

IBAN = "DE89370400440532013000"  # Beispiel-IBAN
RISK = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
BERTA = {"first_name": "Berta", "last_name": "Muster", "street": "Anderer Weg", "house_number": "2",
         "postal_code": "80331", "city": "Musterstadt", "email": "berta@example.invalid"}
CLARA = dict(BERTA, first_name="Clara", last_name="Probe", street="Dritter Weg", email="clara@example.invalid", city="Dorf")


class HolderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for item in (patch.dict(os.environ, {"KIV_DATA_DIR": temp.name}),):
            item.start()
            self.addCleanup(item.stop)
        self.start = date.today() + timedelta(days=1)
        app = store.submit(RISK, calculate_demo(RISK), str(self.start), customer=DEMO_CUSTOMER)
        self.app, self.ada = app["id"], app["customer_id"]
        self.pid = store.issue(app["id"])["policy_id"]
        self.premium = D(calculate_demo(RISK)["premium"])
        self.switch = self.day(100)

    def day(self, offset):
        return str(self.start + timedelta(days=offset))

    def at(self, day):
        """Stellt die Uhr aller Schreibwege auf einen späteren Tag, mit weiterlaufenden Mikrosekunden."""
        ticks = iter(range(1, 999999))
        now = lambda: f"{day}T12:00:00.{next(ticks):06d}+00:00"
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

    # Zuordnung und Beitrag

    def test_contract_has_one_customer_at_every_time_and_keeps_the_history(self):
        berta = self.change()
        self.assertEqual([self.holder(d) for d in (self.day(0), self.day(99), self.switch, self.day(900))],
                         [self.ada, self.ada, berta, berta])
        history = store.policy_holders(self.pid)
        self.assertEqual([(h["name"], h["from"], h["to"]) for h in history["holders"]],
                         [("Ada Beispiel", self.day(0), self.switch), ("Berta Muster", self.switch, None)])
        self.assertEqual((history["requests"][0]["reason"], history["requests"][0]["recorded_by"]), ("Trennung", "tester"))
        self.assert_consistent()

    def test_new_holder_is_priced_with_own_features_and_age(self):
        self.change(birth_date=f"{self.start.year - 65}-01-01")
        stand = store.policy_at(self.pid, self.switch)
        self.assertEqual({k: stand["inputs"][k] for k in ("postal_code", "family", "children")},
                         {"postal_code": "80331", "family": "Couple", "children": 1})
        self.assertGreaterEqual(stand["inputs"]["age"], 64)
        expected = calculate_demo({k: stand["inputs"][k] for k in ("postal_code", "age", "family", "children")})
        self.assertEqual(stand["quote"]["premium"], expected["premium"])
        self.assertEqual(stand["address_street"], "Anderer Weg")

    def test_each_customer_owes_exactly_the_own_time(self):
        berta = self.change()
        year = (one_year_later(self.start) - self.start).days
        old, new = self.account(self.ada), self.account(berta)
        cent = D("0.01")
        self.assertEqual(D(old["billed"]), (self.premium * 100 / year).quantize(cent))
        annual = D(store.policy_at(self.pid, self.switch)["quote"]["premium"])
        self.assertEqual(D(new["billed"]), (annual * (year - 100) / year).quantize(cent))
        self.assertEqual([i["kind"] for i in old["invoices"]], ["premium", "credit"])
        invoice, = new["invoices"]
        self.assertEqual((invoice["kind"], invoice["period_from"], invoice["period_to"], invoice["due_date"]),
                         ("premium", self.switch, str(one_year_later(self.start)), self.switch))
        # Bis zum Wechsel ist Ada das Konto des Vertrags, danach Berta.
        self.assertEqual(self.account()["customer_id"], self.ada)
        self.assertEqual(self.account(today=self.switch)["customer_id"], berta)

    def test_follow_up_year_is_billed_to_the_new_holder_only(self):
        berta = self.change()
        second = one_year_later(self.start)
        self.assertEqual(daily.run(str(second))["created"], 1)
        self.assertEqual([i["period_from"] for i in self.account(berta)["invoices"]], [self.switch, str(second)])
        self.assertEqual(daily.run(str(second))["created"], 0)

    def test_change_planned_for_the_next_year_splits_the_follow_up_invoice(self):
        second = one_year_later(self.start)
        switch = str(second + timedelta(days=50))
        berta = self.change(switch)
        self.assertEqual(self.account(self.ada)["billed"], str(self.premium))
        self.assertEqual(daily.run(str(second))["created"], 2)
        year = (one_year_later(second) - second).days
        self.assertEqual(D(self.account(self.ada)["invoices"][1]["amount"]), (self.premium * 50 / year).quantize(D("0.01")))
        self.assertEqual(self.account(berta)["invoices"][0]["period_from"], switch)

    def test_change_on_the_first_day_of_a_billed_year(self):
        second = one_year_later(self.start)
        daily.run(str(second - timedelta(days=20)))
        berta = self.change(str(second))
        self.assertEqual(self.account(self.ada)["billed"], str(self.premium))
        self.assertEqual(len(self.account(berta)["invoices"]), 1)

    # Offene Posten, Mahnung, Mandat

    def test_open_items_payments_and_dunning_stay_with_the_previous_customer(self):
        berta = self.change()
        due = self.account(self.ada)["invoices"][0]["due_date"]
        late = str(date.fromisoformat(self.switch) + timedelta(days=5))
        self.assertGreater(late, due)
        daily.run_dunning(late)
        cases = self.rows("SELECT customer_id FROM dunning_cases ORDER BY customer_id")
        self.assertEqual({c["customer_id"] for c in cases}, {self.ada, berta})
        letters = self.rows("SELECT customer_id, content FROM documents WHERE kind = 'dunning'")
        self.assertTrue(all(("Ada Beispiel" in d["content"]) == (d["customer_id"] == self.ada) for d in letters))
        old_balance = self.account(self.ada)["balance"]
        store.record_payment(self.pid, old_balance, date.today().isoformat(), "tester", customer_id=self.ada)
        self.assertEqual(self.account(self.ada)["balance"], "0.00")
        self.assertEqual(self.account(berta)["paid"], "0.00")
        self.assertTrue(self.account(self.ada)["dunning"]["cases"][0]["ended_at"])
        self.assertFalse(self.account(berta)["dunning"]["cases"][0]["ended_at"])

    def test_credit_of_one_customer_never_covers_the_other(self):
        store.record_payment(self.pid, str(self.premium), date.today().isoformat(), "tester")
        berta = self.change()
        credit = self.account(self.ada)["credit"]
        self.assertGreater(D(credit), 0)
        self.assertEqual(self.account(berta)["credit"], "0.00")
        self.assertGreater(D(self.account(berta)["balance"]), 0)
        self.assertEqual(daily.run_dunning(self.day(130))["created"], 1)  # Adas Guthaben verdeckt Bertas Rückstand nicht.
        with self.assertRaisesRegex(ValueError, "höchstens"):
            store.record_payout(self.pid, "1", date.today().isoformat(), "tester", "x", customer_id=berta)
        store.record_payout(self.pid, credit, date.today().isoformat(), "tester", "Erstattung", customer_id=self.ada)
        self.assertEqual(self.account(self.ada)["balance"], "0.00")

    def test_payment_follows_the_named_invoice_and_unknown_customers_are_refused(self):
        berta = self.change()
        invoice = self.account(berta)["invoices"][0]["id"]
        store.record_payment(self.pid, "1.00", date.today().isoformat(), "tester", invoice)
        self.assertEqual(self.account(berta)["paid"], "1.00")
        with self.assertRaisesRegex(ValueError, "Vertrag und Kunden"):
            store.record_payment(self.pid, "1.00", date.today().isoformat(), "tester", invoice, customer_id=self.ada)
        for customer in ("fremd", 5):
            with self.assertRaisesRegex(ValueError, "kein Konto"):
                self.account(customer)

    def test_debts_of_the_previous_customer_do_not_allow_cancellation(self):
        berta = self.change()
        for offset in (110, 130, 150):
            daily.run_dunning(self.day(offset))
        store.record_payment(self.pid, self.account(berta)["balance"], date.today().isoformat(), "tester", customer_id=berta)
        self.assertEqual(self.account(self.ada, self.day(170))["dunning"]["cases"][0]["status"], "completed")
        self.assertEqual(daily.run_proposals(self.day(170))["created"], 0)
        self.assertEqual(store.list_proposals(self.day(170)), [])

    def test_mandate_ends_with_the_change_and_is_not_inherited(self):
        store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester")
        berta = self.change()
        self.assertIsNotNone(self.account(self.ada)["mandate"]["active"])
        old = self.account(self.ada, self.switch)["mandate"]
        self.assertIsNone(old["active"])
        self.assertEqual((old["ended"][0]["ended_kind"], old["ended"][0]["ended_at"]), ("holder_change", self.switch))
        self.assertEqual(self.account(berta, self.switch)["mandate"], {"active": None, "ended": []})

    # Prüfungen

    def test_dates_are_checked(self):
        for day in (str(date.today() - timedelta(days=1)), self.day(0), str(date.today() + timedelta(days=10))):
            with self.assertRaises(ValueError):
                self.change(day)
        self.change()
        with self.assertRaisesRegex(ValueError, "bereits ein Wechsel"):
            self.change(self.day(50), CLARA)
        self.assertEqual(len(self.rows("SELECT * FROM policy_holder_requests")), 1)

    def test_cancelled_revoked_and_unknown_contracts_are_refused(self):
        with self.assertRaisesRegex(ValueError, "Police nicht gefunden"):
            store.change_holder("fehlt", self.switch, "Single", 0, "x", "tester", customer_id=self.ada)
        store.cancel(self.pid, self.day(200), reason="customer_request")
        with self.assertRaisesRegex(ValueError, "gekündigt"):
            self.change()

    def test_contract_limit_and_acceptance_rules_apply_and_rejections_are_stored(self):
        other = dict(RISK, postal_code="80331")
        app = store.submit(other, calculate_demo(other), self.day(0), customer=BERTA)
        store.issue(app["id"])
        with self.assertRaisesRegex(ValueError, "Anzahl gleichzeitig"):
            self.change(customer_id=app["customer_id"])
        with self.assertRaisesRegex(ValueError, "Höchstalter"):
            self.change(person=CLARA, birth_date=f"{self.start.year - 95}-01-01", create_new=True)
        with self.assertRaises(ValueError):
            self.change(person=dict(CLARA, first_name="Jung"), birth_date=f"{self.start.year - 10}-01-01", create_new=True)
        requests = store.policy_holders(self.pid)["requests"]
        self.assertEqual([r["outcome"] for r in requests], ["rejected"] * 3)
        self.assertEqual(requests[0]["details"]["contract_limit"], "rejected")
        self.assertEqual(self.holder(self.switch), self.ada)

    def test_transferred_contract_counts_for_the_new_holder_only(self):
        berta = self.change()
        fresh = store.submit(RISK, calculate_demo(RISK), self.switch, customer=DEMO_CUSTOMER)
        self.assertEqual((fresh["customer_id"], fresh["status"]), (self.ada, "accepted"))
        other = dict(RISK, postal_code="80331")
        self.assertEqual(store.submit(other, calculate_demo(other), self.switch, customer=BERTA)["status"], "rejected")
        store.issue(fresh["id"])
        with self.assertRaisesRegex(ValueError, "Vertragsgrenze"):
            store.merge_customers(self.ada, berta, "Dublette")

    def test_person_must_be_identified(self):
        with self.assertRaisesRegex(ValueError, "Geburtsdatum wird|Geburtsdatum benötigt|das Geburtsdatum"):
            self.change(birth_date=None)
        with self.assertRaisesRegex(ValueError, "bereits als Kunde"):
            self.change(person=DEMO_CUSTOMER)
        partner = dict(DEMO_CUSTOMER, first_name="Partner", email="partner@example.invalid")
        with self.assertRaisesRegex(ValueError, "ähnliche Kunden"):
            self.change(person=partner)
        with self.assertRaisesRegex(ValueError, "bereits Versicherungsnehmer"):
            self.change(customer_id=self.ada)
        for wrong in (dict(customer_id=None, person=None), dict(customer_id=self.ada, customer=BERTA), dict(customer_id="fremd")):
            with self.assertRaises(ValueError):
                store.change_holder(self.pid, self.switch, "Single", 0, "x", "tester",
                                    **{k: v for k, v in wrong.items() if k != "person"})
        self.assertEqual(len(self.rows("SELECT * FROM customers")), 1)
        self.assertNotEqual(self.change(person=partner, create_new=True), self.ada)

    def test_failure_leaves_nothing_behind(self):
        tables = ("customers", "policy_changes", "policy_versions", "invoices", "documents", "policy_holder_requests")
        count = lambda: [self.rows(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"] for t in tables]
        before = count()
        with patch("backend.modules.documents.service.create_invoice_document", side_effect=RuntimeError), \
                self.assertRaises(RuntimeError):
            self.change()
        self.assertEqual(count(), before)

    def test_database_keeps_the_customer_of_every_record(self):
        self.change()
        with closing(sqlite3.connect(os.path.join(os.environ["KIV_DATA_DIR"], "automation.db"))) as db:
            for statement in ("UPDATE invoices SET customer_id = NULL", "UPDATE documents SET customer_id = 'x'",
                              "UPDATE policy_changes SET customer_id = NULL", "DELETE FROM customers"):
                with self.assertRaises(sqlite3.IntegrityError, msg=statement):
                    db.execute(statement)

    # Zusammenspiel mit anderen Vorgängen

    def test_planned_change_can_be_replaced_or_taken_back_on_the_same_day(self):
        berta = self.change()
        clara = self.change(person=CLARA, create_new=True)
        self.assertEqual(self.holder(self.switch), clara)
        self.assertEqual(self.account(berta)["billed"], "0.00")
        self.change(customer_id=self.ada, family="Single", children=0, birth_date="1991-01-01")
        self.assertEqual(len(store.policy_holders(self.pid)["holders"]), 1)
        self.assertEqual(self.account(clara)["billed"], "0.00")
        self.assertEqual({i["period_from"] for i in self.account(self.ada)["invoices"]}, {self.day(0)})
        self.change(customer_id=berta)
        self.assertGreater(D(self.account(berta)["billed"]), 0)
        self.assert_consistent()

    def test_customer_can_take_the_contract_back_later(self):
        berta = self.change()
        self.change(self.day(200), customer_id=self.ada, family="Single", children=0, birth_date="1991-01-01")
        self.assertEqual([self.holder(self.day(n)) for n in (50, 150, 250)], [self.ada, berta, self.ada])
        self.assertEqual([i["period_from"] for i in self.account(self.ada)["invoices"]],
                         [self.day(0), self.day(0), self.day(200)])
        self.assert_consistent()

    def test_cancellation_before_the_change_cancels_it_and_withdrawal_restores_it(self):
        berta = self.change()
        store.cancel(self.pid, self.day(60), reason="customer_request")
        self.assertEqual([h["customer_id"] for h in store.policy_holders(self.pid)["holders"]], [self.ada])
        self.assertEqual(self.account(berta)["billed"], "0.00")
        store.withdraw_cancellation(self.pid)
        self.assertEqual(self.holder(self.switch), berta)
        self.assertGreater(D(self.account(berta)["billed"]), 0)
        self.assert_consistent()

    def test_revocation_of_the_application_ends_a_planned_change(self):
        berta = self.change()
        store.revoke_application(self.app, "customer_request")
        self.assertEqual([self.account(c)["billed"] for c in (self.ada, berta)], ["0.00", "0.00"])
        self.assertEqual(self.holder(self.switch), self.ada)

    def test_retroactive_change_of_the_previous_customer_stops_at_the_change(self):
        berta = self.change()
        before = store.policy_at(self.pid, self.switch)
        store.change_policy(self.pid, {"children": 3}, self.day(20), "Zuwachs")
        store.change_customer(self.ada, {"street": "Neuer Weg", "postal_code": "20095"}, self.day(30), "Umzug")
        after = store.policy_at(self.pid, self.switch)
        for key in ("inputs", "address_street", "customer_id", "quote"):
            self.assertEqual(after[key], before[key], key)
        self.assertEqual(store.policy_at(self.pid, self.day(40))["address_street"], "Neuer Weg")
        letters = self.rows("SELECT customer_id FROM documents WHERE kind = 'endorsement'")
        self.assertEqual({d["customer_id"] for d in letters}, {self.ada})
        store.change_customer(berta, {"street": "Bertas Weg"}, self.day(120), "Umzug")
        self.assertEqual(store.policy_at(self.pid, self.day(130))["address_street"], "Bertas Weg")
        self.assertEqual(store.policy_at(self.pid, self.day(90))["address_street"], "Neuer Weg")

    def test_plans_of_the_previous_customer_do_not_reach_the_new_one(self):
        store.change_policy(self.pid, {"children": 5}, self.day(150), "Geplant")
        self.change()
        self.assertEqual(store.policy_at(self.pid, self.day(160))["inputs"]["children"], 1)

    def test_birth_date_correction_affects_only_the_own_time(self):
        berta = self.change(birth_date="1980-05-05")
        old = store.policy_at(self.pid, self.day(10))["quote"]["premium"]
        result = store.correct_birth_date(berta, "1950-05-05", "Tippfehler")
        self.assertEqual(result["policies"], [self.pid])
        stand = store.policy_at(self.pid, self.switch)
        self.assertEqual((stand["customer_id"], stand["birth_date"]), (berta, "1950-05-05"))
        self.assertEqual(store.policy_at(self.pid, self.day(10))["quote"]["premium"], old)
        store.correct_birth_date(self.ada, "1999-09-09", "Tippfehler")
        self.assertEqual(store.policy_at(self.pid, self.switch)["birth_date"], "1950-05-05")
        self.assertEqual(store.policy_at(self.pid, self.day(10))["birth_date"], "1999-09-09")

    def test_same_day_change_keeps_its_order_after_a_revision(self):
        row = lambda id, key, recorded, effective, value: {"id": id, "change_key": key, "recorded_at": recorded,
            "effective_at": effective, "operation": "upsert", "snapshot": json.dumps({"status": "active", "v": value})}
        rows = [row(1, "issue", "t1", "2026-01-01", 0), row(2, "a", "t2", "2026-02-01", "a"),
                row(3, "b", "t3", "2026-02-01", "b"), row(4, "a", "t4", "2026-02-01", "a neu")]
        current = [i for i in project_intervals(rows) if i["technical_valid_to"] is None]
        self.assertEqual(current[-1]["version_id"], 3)

    # Sichtbarkeit

    def test_documents_go_to_both_and_name_nobody_else(self):
        store.record_payment(self.pid, "1.00", date.today().isoformat(), "tester")
        berta = self.change()
        docs = self.rows("SELECT customer_id, kind, content FROM documents")
        mine = lambda c: [d for d in docs if d["customer_id"] == c]
        self.assertIn("holder_change", {d["kind"] for d in mine(self.ada)})
        self.assertEqual({d["kind"] for d in mine(berta)}, {"policy", "invoice"})
        self.assertFalse([d for d in mine(self.ada) if "Berta" in d["content"] or "Anderer Weg" in d["content"]])
        self.assertFalse([d for d in mine(berta) if "Ada" in d["content"] or "Testweg" in d["content"]])

    def test_portal_shows_each_customer_only_the_own_time(self):
        store.change_policy(self.pid, {"children": 2}, self.day(10), "Adas Kinder")
        store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester")
        berta = self.change(reason="Interne Notiz")
        base = f"/api/customer/policies/{self.pid}"
        user = lambda c: dict(USERS["customer"], customer_id=c)
        get = lambda path, c: request(path, None, user(c))
        reads = ("history", "intervals", "changes", f"at?effective_at={self.day(20)}", f"at?effective_at={self.day(300)}",
                 "invoices", "documents", "account")
        self.assertEqual(get("/api/customer/policies", berta).json()["policies"], [])
        self.assertEqual(get(base + "/account", berta).status, 404)
        with self.at(self.day(105)):
            seen = {c: "".join(json.dumps(get(f"{base}/{part}", c).json(), ensure_ascii=False) for part in reads)
                    + json.dumps(get("/api/customer/policies", c).json(), ensure_ascii=False) for c in (self.ada, berta)}
            for secret in ("Ada", "Testweg", "1 Beispiel", self.ada, "Adas Kinder", "Interne Notiz", "3000"):
                self.assertNotIn(secret, seen[berta], secret)
            for secret in ("Berta", "Anderer Weg", "80331", berta, "1980-05-05", "Interne Notiz"):
                self.assertNotIn(secret, seen[self.ada], secret)
            old, = get("/api/customer/policies", self.ada).json()["policies"]
            new, = get("/api/customer/policies", berta).json()["policies"]
            self.assertEqual((old["status"], old["transferred_at"], old["inputs"]["children"]), ("transferred", self.switch, 2))
            self.assertEqual((new["status"], new["customer_id"]), ("active", berta))
            for path, body in (("changes", {"changes": {"children": 4}, "effective_at": self.day(110), "reason": "x"}),
                               ("cancel", {"effective_at": self.day(150), "reason": "customer_request"}),
                               ("withdraw-cancellation", {}), ("mandate", {"account_holder": "Ada", "iban": IBAN}),
                               ("mandate/revoke", {}), ("payment-frequency", {"frequency": "monthly"})):
                refused = request(f"{base}/{path}", body, user(self.ada))
                self.assertEqual(refused.status, 400, path)
                self.assertIn("übertragen", refused.json()["error"])
            early = request(base + "/changes", {"changes": {"children": 4}, "effective_at": self.day(50), "reason": "x"}, user(berta))
            self.assertIn("nicht Versicherungsnehmer", early.json()["error"])
            with self.assertRaisesRegex(ValueError, "nicht vor dem bereits wirksamen"):
                store.cancel(self.pid, self.day(99), reason="customer_request")
            self.assertEqual(request(base + "/changes", {"changes": {"children": 4}, "effective_at": self.day(110),
                                                         "reason": "x"}, user(berta)).status, 200)

    def test_previous_customer_cannot_act_beyond_the_planned_change(self):
        self.change()
        base, user = f"/api/customer/policies/{self.pid}/", dict(USERS["customer"], customer_id=self.ada)
        for path, body in (("cancel", {"effective_at": self.day(150), "reason": "customer_request"}),
                           ("changes", {"changes": {"children": 4}, "effective_at": self.switch, "reason": "x"}),
                           ("payment-frequency", {"frequency": "monthly"})):
            self.assertEqual(request(base + path, body, user).status, 400, path)
        self.assertEqual(request(base + "cancel", {"effective_at": self.day(50), "reason": "customer_request"}, user).status, 200)

    def test_change_is_internal_only(self):
        body = {"effective_at": self.switch, "family": "Single", "children": 0, "reason": "x", "customer": BERTA,
                "birth_date": "1980-05-05"}
        own = dict(USERS["customer"], customer_id=self.ada)
        self.assertEqual(request(f"/api/customer/policies/{self.pid}/holder", body, own).status, 404)
        self.assertEqual(request(f"/api/customer/policies/{self.pid}/holders", None, own).status, 404)
        self.assertEqual(request(f"/api/internal/policies/{self.pid}/holder", dict(body, actor="x"), USERS["internal"]).status, 400)
        done = request(f"/api/internal/policies/{self.pid}/holder", body, USERS["internal"])
        self.assertEqual(done.status, 200, done.json())
        history = request(f"/api/internal/policies/{self.pid}/holders", None, USERS["internal"]).json()
        self.assertEqual(len(history["holders"]), 2)
        with self.at(self.day(105)):
            listed = request("/api/internal/customers", None, USERS["internal"]).json()["customers"]
            self.assertEqual({c["first_name"]: c["policy_ids"] for c in listed}, {"Ada": [], "Berta": [self.pid]})

    def test_existing_records_get_the_customer_of_their_contract(self):
        store.record_payment(self.pid, "1.00", date.today().isoformat(), "tester")
        with closing(sqlite3.connect(os.path.join(os.environ["KIV_DATA_DIR"], "automation.db"))) as db, db:
            for name, in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND (name LIKE '%_need_customer' "
                                    "OR name LIKE '%_keep_customer' OR name LIKE 'holder_%')").fetchall():
                db.execute(f"DROP TRIGGER {name}")
            db.execute("DROP TABLE policy_holder_requests")
            db.execute("DROP INDEX policy_changes_customer")
            db.execute("DROP INDEX invoices_one_premium_per_holder")
            for table in ("invoices", "payments", "documents", "dunning_cases", "policy_changes"):
                db.execute(f"ALTER TABLE {table} DROP COLUMN customer_id")
            db.execute("PRAGMA user_version = 11")
        self.assertEqual(self.account()["paid"], "1.00")
        for table in ("invoices", "payments", "documents"):
            self.assertEqual({r["customer_id"] for r in self.rows(f"SELECT customer_id FROM {table}")}, {self.ada})
        self.change()
        self.assert_consistent()


if __name__ == "__main__":
    unittest.main()
