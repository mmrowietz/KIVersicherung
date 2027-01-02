"""Auskunft, Einschränkung, Fristen und Löschlauf."""
import json
import os
import re
import sqlite3
import time
import unittest
from contextlib import closing
from datetime import date, timedelta
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from holder_case import BERTA, RISK, HolderCase
from backend.auth import service as auth
from backend.database import applications as store
from backend.database.calculation_history import record_calculation
from backend.database.paths import calculations_path, contracts_path, data_dir
from backend.jobs import daily, erasure, rulesets
from backend.modules.customers.privacy import inventory, retention
from backend.modules.products.demo_tariff import calculate_demo

IBAN = "DE89370400440532013000"  # Beispiel-IBAN
CONTACT = {"first_name": "Carla", "last_name": "Kontaktperson", "street": "Briefweg", "house_number": "9",
           "postal_code": "50667", "city": "Briefstadt"}
PASSWORD = "nur-ein-test-kennwort"
ADMIN = {"username": "chefin", "roles": ["admin"], "customer_id": None}
TODAY = today()


class PrivacyCase(HolderCase):
    """Vertrag von Ada, vor zwölf Jahren begonnen."""
    begins_in = -12 * 365

    def later(self, day):
        """Uhr aller Schreibwege, auch der Vertragsprüfungen, auf den Tag stellen."""
        return self.at(str(day))

    def pay(self, customer=None):
        account = self.account(customer)
        if float(account["balance"]) > 0:
            store.record_payment(self.pid, account["balance"], str(TODAY), "tester", reference="Adas Verwendungszweck",
                                 customer_id=account["customer_id"])
        elif float(account["credit"]) > 0:
            store.record_payout(self.pid, account["credit"], str(TODAY), "tester", "Adas Auszahlung",
                                customer_id=account["customer_id"])

    def end(self, day=None):
        day = str(day or self.start + timedelta(days=200))
        with self.later(date.fromisoformat(day) - timedelta(days=60)):
            store.cancel(self.pid, day, reason="customer_request")

    def settle_at(self, day):
        """Gleicht das Konto an einem früheren Tag aus."""
        with self.later(day):
            account = store.policy_account(self.pid, str(day), customer_id=self.ada)
            if float(account["balance"]) > 0:
                store.record_payment(self.pid, account["balance"], str(day), "tester", reference="Adas Verwendungszweck",
                                     customer_id=self.ada)
            elif float(account["credit"]) > 0:
                store.record_payout(self.pid, account["credit"], str(day), "tester", "Adas Auszahlung", customer_id=self.ada)

    def expired(self):
        """Beendeter und ausgeglichener Vertrag, dessen Frist abgelaufen ist."""
        self.end()
        self.settle_at(self.start + timedelta(days=201))

    def run_erasure(self):
        return erasure.approve(erasure.preview("chefin")["run_id"], "chefin")

    def items(self):
        run = erasure.preview("chefin")["run_id"]
        return [(row["kind"], row["customer_id"]) for row in self.rows(
            "SELECT kind, customer_id FROM erasure_items WHERE run_id = ? ORDER BY id", run)]

    def due(self, kind, customer=None):
        return next(d for d in store.privacy_overview(customer or self.ada)["deadlines"] if d["kind"] == kind)

    def found(self, *words):
        """Sucht im Rohinhalt aller Datenbankdateien, also auch in freigegebenen Seiten."""
        hits = set()
        for path in data_dir().rglob("*.db*"):
            content = path.read_bytes()
            hits |= {word for word in words if word.encode() in content}
        return hits


class InventoryTests(PrivacyCase):
    def test_every_table_is_classified(self):
        tables = {r["name"] for r in self.rows("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}
        known = {table.name for table in inventory.TABLES}
        self.assertEqual(tables, known | set(inventory.WITHOUT_PERSON))
        self.assertFalse(known & set(inventory.WITHOUT_PERSON))

    def test_columns_that_can_name_a_person_are_erased(self):
        personal = {}
        for table in inventory.TABLES:
            personal.setdefault(table.name, set()).update(table.personal)
        # Regeltexte des Systems, das eigene Konto und die veröffentlichte Sanktionsliste, keine Eingaben zu Kunden.
        rule_texts = {("application_decisions", "reason"), ("application_decisions", "details"), ("identity_decisions", "reason"),
                      ("change_reviews", "decision_reason"), ("disclosure_results", "reason"), ("risk_end_reports", "reason"), ("change_reviews", "details"),
                      ("policy_change_evaluations", "reason"), ("dunning_closures", "reason"), ("cancellation_cure_results", "reason"),
                      ("termination_proposals", "reason"), ("termination_proposals", "details"),
                      ("withdrawal_results", "reason"), ("refund_results", "reason"),
                      ("premium_adjustments", "reason"), ("premium_adjustment_decisions", "reason"),
                      ("claim_item_assessments", "decision_reason"), ("claim_item_coverages", "title"),
                      ("customer_privacy_requests", "details"), ("action_decisions", "reason"), ("erasure_results", "reason"),
                      ("erasure_run_decisions", "reason"), ("sepa_mandates", "reference"), ("documents", "title"),
                      ("application_information", "content"), ("decision_reasons", "title"), ("automation_switches", "reason"), ("automation_reports", "content"),
                      ("supervisory_reports", "content"), ("supervisory_reports", "content_sha256"), ("supervisory_report_decisions", "reason"), ("portal_letters", "title"), ("customer_letters", "title"), ("attachment_checks", "reason"),
                      ("bank_reviews", "reason"), ("bank_clearances", "reason"), ("bank_statements", "reference"), ("bank_statements", "iban"), ("bank_entries", "bank_reference"),
                      ("bank_entries", "mandate_reference")} | {("sanctions_hits", "matched_name"), *(("sanctions_entries", name) for name in ("reference", "names", "birth_dates"))}
        # Beschlüsse nennen Mitarbeitende, Vorfälle laut Formular keine Namen. Empfänger stehen einzeln in incident_recipients.
        rule_texts |= {(f"governance_{table}", name) for table, name in (("resolutions", "title"), ("resolutions", "content"), ("resolutions", "details"),
                                                                         ("votes", "reason"), ("notices", "reference"))}
        # Datenschutz-Nachweise beschreiben Verarbeitungen und laut Formular keine Kunden.
        rule_texts |= {("privacy_documents", "content"), ("privacy_documents", "sha256"), ("privacy_advice", "text"),
                       *(("product_dossiers", name) for name in ("content", "facts", "tariff", "metrics", "sha256")), ("product_opinions", "text"), ("product_stops", "reason"), ("product_metrics", "content")}
        rule_texts |= {("incidents", "title"), ("incident_assessments", "reason"), ("incident_notices", "reason"), ("incident_notices", "content"),
                       *(("incident_submissions", name) for name in ("content", "reference", "late_reason"))}
        # Zugelassene Stellen sind Geschäftspartner, der Grund zu einer Rechnung ist ein fester Satz der Regel.
        rule_texts |= {("experts", "name"), ("experts", "iban"), ("expert_endings", "reason"), ("expert_invoices", "reason")}
        # Der Beschluss über eine Tatsache der Regel nennt Zahlen und laut Formular keine Kunden.
        rule_texts |= {("claim_hint_switches", "reason")}
        # Systemverzeichnis und Dienstleister beschreiben das Unternehmen, die beauftragte Person ist ein Konto.
        rule_texts |= {("system_registers", "content"), ("service_providers", "title"), ("service_providers", "reason")}
        pattern = re.compile(r"name|street|house|postal|city|email|birth|holder$|iban|evidence|reason$|reference|content$|snapshot$|details?$|title")
        with closing(store.open_store()) as db:
            for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall():
                for column in db.execute(f"PRAGMA table_info({name})"):
                    if pattern.search(column[1]) and (name, column[1]) not in rule_texts and column[1] != "file_name":
                        self.assertIn(column[1], personal.get(name, ()), f"{name}.{column[1]}")


class DisclosureTests(PrivacyCase):
    begins_in = -100

    def disclose(self, customer=None, usernames=()):
        return store.disclose(customer or self.ada, "Anfrage per Brief", "tester", usernames)

    def test_holds_all_own_data_and_nothing_about_others(self):
        store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester")
        store.place_dunning_hold(self.pid, "Ratenvereinbarung", "tester")
        berta = self.change(str(TODAY), reason="Trennung von Berta Muster")
        store.record_payment(self.pid, "5.00", str(TODAY), "tester", reference="Ada zahlt", customer_id=self.ada)
        store.report_death(self.ada, str(TODAY), "Anruf von Carla", CONTACT, "tester")
        result = self.disclose()
        text = json.dumps(result, ensure_ascii=False)
        for word in ("Beispiel", "Testweg", "ada@example.invalid", "Ada zahlt", "Ratenvereinbarung", "RE-", "DE** **** 3000"):
            self.assertIn(word, text)
        for word in ("Muster", "Anderer Weg", "berta@", berta, "Kontaktperson", "Briefweg", "Carla", IBAN, '"tester"', "Trennung"):
            self.assertNotIn(word, text)
        other = json.dumps(self.disclose(berta), ensure_ascii=False)
        self.assertIn("Berta", other)
        for word in ("Beispiel", "Testweg", "ada@", self.ada, "Ada zahlt", "Ratenvereinbarung"):
            self.assertNotIn(word, other)

    def test_entries_belong_to_the_holder_at_their_recording(self):
        berta = store.report_death(self.ada, str(TODAY - timedelta(days=1)), "Anruf", CONTACT, "tester", continuation={
            "policy_id": self.pid, "customer": BERTA, "family": "Single", "children": 0, "birth_date": "1980-05-05"}) and \
            store.policy_holders(self.pid)["holders"][-1]["customer_id"]
        store.place_dunning_hold(self.pid, "Bertas Ratenplan", "tester")
        store.release_dunning_hold(self.pid, "Bertas Ratenplan", "tester")
        store.retract_death(self.ada, "Verwechslung", "tester")
        store.place_dunning_hold(self.pid, "Adas Ratenplan", "tester")
        for customer, own, other in ((self.ada, "Adas", "Bertas"), (berta, "Bertas", "Adas")):
            text = json.dumps(self.disclose(customer), ensure_ascii=False)
            self.assertIn(own + " Ratenplan", text)
            self.assertNotIn(other + " Ratenplan", text)

    def test_names_every_table_with_own_rows(self):
        names = {table["name"] for table in self.disclose()["tables"]}
        self.assertLessEqual({"customers", "customer_versions", "identity_requests", "applications", "application_calculations",
                              "issued_policies", "policy_versions", "invoices", "documents"}, names)

    def test_includes_merged_records(self):
        other = store.submit(dict(RISK, postal_code="20095"), calculate_demo(dict(RISK, postal_code="20095")), str(self.start),
                             customer=dict(DEMO_CUSTOMER, first_name="Adele", street="Altweg", postal_code="20095",
                                           email="alt@example.invalid"))
        source = other["customer_id"] or store.resolve_identity(other["id"], None, True)["customer_id"]
        store.merge_customers(source, self.ada, "Dublette")
        self.assertIn("Altweg", json.dumps(self.disclose(), ensure_ascii=False))

    def test_is_logged_without_its_content(self):
        self.disclose()
        row = self.rows("SELECT * FROM customer_privacy_requests")[0]
        self.assertEqual((row["kind"], row["outcome"], row["recorded_by"], row["details"]), ("disclosure", "provided", "tester", "{}"))


class RestrictionTests(PrivacyCase):
    def test_request_is_rejected_and_stored_while_a_contract_runs(self):
        result = store.request_erasure(self.ada, "Bitte löschen", "tester")
        self.assertEqual(result, {"outcome": "rejected", "running": [self.pid]})
        overview = store.privacy_overview(self.ada)
        self.assertEqual([r["outcome"] for r in overview["requests"]], ["rejected"])
        self.assertEqual(overview["measures"], [])
        with self.assertRaisesRegex(ValueError, "laufenden Vertrag"):
            store.place_measure(self.ada, "restriction", "Test", "tester")

    def test_restriction_locks_changes_and_portal_until_lifted(self):
        self.end(TODAY - timedelta(days=30))
        result = store.request_erasure(self.ada, "Bitte löschen", "tester")
        self.assertEqual(result["outcome"], "restricted")
        self.assertGreater(result["erasable_from"], str(TODAY + timedelta(days=9 * 365)))
        self.assertTrue(store.portal_locked(self.ada))
        for action in (lambda: store.change_customer(self.ada, {"city": "Neustadt"}, str(TODAY), "Umzug"),
                       lambda: store.withdraw_cancellation(self.pid),
                       lambda: store.customer_versions(self.ada)):
            with self.assertRaisesRegex(ValueError, "eingeschränkt"):
                action()
        shown = request("/api/internal/customers", user=USERS["internal"]).json()["customers"][0]
        self.assertEqual((shown["last_name"], shown["street"], shown["email"], shown["birth_date"]), ("Beispiel", None, None, None))
        store.lift_measure(self.ada, "restriction", "Ersuchen zurückgezogen", "tester")
        self.assertFalse(store.portal_locked(self.ada))
        store.change_customer(self.ada, {"city": "Neustadt"}, str(TODAY), "Umzug")

    def test_restriction_blocks_a_new_contract(self):
        self.end(TODAY - timedelta(days=30))
        store.request_erasure(self.ada, "Bitte löschen", "tester")
        app = store.submit(RISK, calculate_demo(RISK), str(TODAY + timedelta(days=5)), customer=DEMO_CUSTOMER)
        with self.assertRaisesRegex(ValueError, "eingeschränkt"):
            store.issue(app["id"])


class DeadlineTests(PrivacyCase):
    def test_whole_years_after_the_last_event(self):
        self.assertEqual(retention.erasable_from("2020-01-01", 10), "2031-01-01")
        self.assertEqual(retention.erasable_from("2020-12-31", 10), "2031-01-01")

    def test_running_contract_and_open_amount_block(self):
        self.assertEqual((self.due("contract")["blocked"], self.due("contract")["erasable_from"]), (retention.RUNNING, None))
        self.end()
        self.assertEqual(self.due("contract")["blocked"], retention.OPEN_AMOUNT)
        self.assertEqual(self.items(), [])

    def test_late_payment_extends_the_deadline(self):
        self.end()
        self.pay()
        self.assertEqual(self.due("contract")["erasable_from"], f"{TODAY.year + 11}-01-01")

    def test_expired_contract_and_customer_are_due_together(self):
        self.expired()
        self.assertEqual(self.items(), [("contract", self.ada), ("customer", self.ada)])

    def test_hold_blocks_everything(self):
        self.expired()
        store.place_measure(self.ada, "hold", "Rechtsstreit", "tester")
        self.assertEqual(self.items(), [])
        store.lift_measure(self.ada, "hold", "Beendet", "tester")
        self.assertEqual(len(self.items()), 2)

    def test_application_without_contract(self):
        with self.at(str(TODAY - timedelta(days=5 * 365))):
            app = store.submit(dict(RISK, postal_code="80331"), calculate_demo(dict(RISK, postal_code="80331")),
                               str(TODAY - timedelta(days=5 * 365)), customer=BERTA)
        self.assertEqual(self.items(), [("application", app["customer_id"]), ("customer", app["customer_id"])])
        self.assertEqual(self.run_erasure()["erased"], 2)
        self.assertEqual(self.found("Berta", "berta@example.invalid", "Anderer Weg"), set())
        with self.assertRaisesRegex(ValueError, "gelöscht"):
            store.issue(app["id"])


class ErasureTests(PrivacyCase):
    WORDS = ("Beispiel", "Testweg", "Teststadt", "ada@example.invalid", IBAN, "Adas Verwendungszweck",
             "Umzugsgrund", "ada-konto", "Kontaktperson", "Briefweg", "Rechtsstreit", "Ratenvereinbarung")

    def fill(self):
        """Ein Eintrag in jeder Tabelle, die Angaben zur Person aufnehmen kann."""
        auth.create_user("ada-konto", PASSWORD, ["customer"], self.ada)
        auth.login("ada-konto", PASSWORD)
        with self.at(self.day(20)):
            store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "ada-konto")
            store.change_payment_frequency(self.pid, "monthly", "ada-konto", "Ratenvereinbarung")
            store.place_dunning_hold(self.pid, "Ratenvereinbarung", "tester")
            store.release_dunning_hold(self.pid, "Ratenvereinbarung", "tester")
            store.change_customer(self.ada, {"street": "Neuer Testweg"}, self.day(20), "Umzugsgrund")
            store.change_policy(self.pid, {"children": 1}, self.day(25), "Umzugsgrund")
            store.report_death(self.ada, self.day(15), "Rechtsstreit", CONTACT, "tester")
            store.retract_death(self.ada, "Rechtsstreit", "tester")
        self.expired()
        store.place_measure(self.ada, "hold", "Rechtsstreit", "tester")
        store.lift_measure(self.ada, "hold", "Rechtsstreit", "tester")
        store.disclose(self.ada, "Rechtsstreit", "tester")

    def test_nothing_personal_remains_and_the_figures_stay(self):
        self.fill()
        self.assertEqual(self.found(*self.WORDS), set(self.WORDS))
        amounts = ("SELECT id, customer_id, amount, period_from, period_to FROM invoices ORDER BY id",
                   "SELECT id, amount, effective_at FROM payments ORDER BY id",
                   "SELECT id, premium, age, family, children FROM policy_premium_calculations ORDER BY id",
                   "SELECT policy_id, version_id, technical_valid_from, business_valid_from, business_valid_to FROM policy_time_intervals ORDER BY id",
                   "SELECT id, outcome FROM application_decisions ORDER BY id")
        before = [self.rows(sql) for sql in amounts]
        policies = store.list_policies()
        self.assertEqual(self.run_erasure(), {"erased": 2, "skipped": 0, "failed": 0, "run_id": 1})
        self.assertEqual(self.found(*self.WORDS), set())
        self.assertEqual([self.rows(sql) for sql in amounts], before)
        with closing(store.open_store()) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        after = store.list_policies()
        self.assertEqual([(p["id"], p["status"], p["quote"]["premium"]) for p in after],
                         [(p["id"], p["status"], p["quote"]["premium"]) for p in policies])
        self.assertEqual(self.account()["balance"], "0.00")
        self.assertEqual(request("/api/internal/customers", user=USERS["internal"]).json()["customers"], [])
        self.assertEqual(auth.list_users(), [])
        self.assertEqual(self.items(), [])

    def test_erased_customer_and_contract_are_closed(self):
        self.expired()
        self.run_erasure()
        self.assertTrue(store.portal_locked(self.ada))
        for action in (lambda: store.change_customer(self.ada, {"city": "Neustadt"}, str(TODAY), "Umzug"),
                       lambda: store.correct_birth_date(self.ada, "1980-01-01", "Korrektur"),
                       lambda: store.report_death(self.ada, str(TODAY), "Anruf", CONTACT, "tester"),
                       lambda: store.withdraw_cancellation(self.pid),
                       lambda: store.record_payment(self.pid, "5.00", str(TODAY), "tester", reference="Ada", customer_id=self.ada),
                       lambda: store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester"),
                       lambda: store.disclose(self.ada, "Anfrage", "tester"),
                       lambda: store.privacy_overview(self.ada)):
            with self.assertRaisesRegex(ValueError, "gelöscht"):
                action()
        self.assertEqual(self.found("Neustadt", "Ada Beispiel"), set())
        daily.run_all()

    def test_same_person_becomes_a_new_customer(self):
        self.expired()
        self.run_erasure()
        app = store.submit(RISK, calculate_demo(RISK), str(TODAY + timedelta(days=5)), customer=DEMO_CUSTOMER)
        self.assertEqual(app["status"], "accepted")
        self.assertNotEqual(app["customer_id"], self.ada)
        store.issue(app["id"])

    def test_merged_records_are_erased_together(self):
        with self.at(str(self.start)):
            app = store.submit(dict(RISK, postal_code="20095"), calculate_demo(dict(RISK, postal_code="20095")), str(self.start),
                               customer=dict(DEMO_CUSTOMER, first_name="Adele", street="Altweg", postal_code="20095",
                                             email="alt@example.invalid"))
            source = app["customer_id"] or store.resolve_identity(app["id"], None, True)["customer_id"]
            store.merge_customers(source, self.ada, "Dublette")
        self.expired()
        self.assertEqual(self.run_erasure()["erased"], 3)
        self.assertEqual(self.found("Altweg", "alt@example.invalid", "Dublette", "Beispiel"), set())


class TransferredContractTests(PrivacyCase):
    """Ada hat den Vertrag vor über zehn Jahren an Berta übertragen, er läuft weiter."""

    def setUp(self):
        super().setUp()
        self.moved = self.day(200)
        with self.at(self.day(100)):
            store.change_customer(self.ada, {"street": "Alte Gasse"}, self.day(100), "Umzug")
            self.berta = self.change(self.moved, reason="Trennung von Ada Beispiel")
        self.settle_at(self.day(201))

    def test_only_the_previous_customer_is_erased(self):
        before = store.policy_at(self.pid, str(TODAY))
        self.assertEqual(self.items(), [("contract", self.ada), ("customer", self.ada)])
        self.run_erasure()
        self.assertEqual(self.found("Ada Beispiel", "Testweg", "Alte Gasse", "ada@example.invalid"), set())
        self.assertEqual(store.policy_at(self.pid, str(TODAY)), before)
        self.assertEqual(self.found("Anderer Weg"), {"Anderer Weg"})
        self.assertIn("Berta", json.dumps(store.disclose(self.berta, "Anfrage", "tester"), ensure_ascii=False))

    def test_the_running_contract_can_still_change(self):
        self.run_erasure()
        frozen = "SELECT id, snapshot FROM policy_versions WHERE json_extract(snapshot, '$.erased') ORDER BY id"
        before, holders = self.rows(frozen), store.policy_holders(self.pid)["holders"]
        documents = len(self.rows("SELECT 1 FROM documents WHERE customer_id = ?", self.ada))
        store.change_policy(self.pid, {"children": 3}, str(TODAY), "Geburt")
        store.change_customer(self.berta, {"street": "Neue Allee"}, str(TODAY), "Umzug")
        store.correct_birth_date(self.berta, "1981-05-05", "Schreibfehler")
        self.assertEqual(self.rows(frozen), before)
        self.assertEqual(store.policy_holders(self.pid)["holders"], holders)
        self.assertEqual(len(self.rows("SELECT 1 FROM documents WHERE customer_id = ?", self.ada)), documents)
        current = store.policy_at(self.pid, str(TODAY))
        self.assertEqual((current["inputs"]["children"], current["address_street"], current["birth_date"]), (3, "Neue Allee", "1981-05-05"))
        self.assertEqual(self.account(self.ada)["balance"], "0.00")
        with self.assertRaisesRegex(ValueError, "gelöscht"):
            store.change_policy(self.pid, {"children": 1}, self.day(50), "Rückwirkend")
        self.assertEqual(self.found("Testweg", "ada@example.invalid"), set())

    def test_old_billing_texts_of_the_running_contract_expire(self):
        with self.at(self.day(210)):
            daily.run(self.day(210))
        self.assertNotIn("billing", [kind for kind, _ in self.items()])
        with patch("backend.modules.customers.privacy.retention._account", return_value=(0, 0)), \
                patch("backend.modules.customers.privacy.retention.year_cutoff", return_value=str(TODAY)):
            self.assertIn(("billing", self.berta), self.items())
            self.run_erasure()
        rows = self.rows("SELECT kind, invoice_id, content FROM documents WHERE customer_id = ?", self.berta)
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(row["content"] == "gelöscht", row["invoice_id"] is not None or row["kind"] == "dunning", row["kind"])


class RunTests(PrivacyCase):
    def test_general_data_expires_by_age(self):
        old = str(TODAY - timedelta(days=100)) + "T00:00:00.000000+00:00"
        for stamp in (old, None):
            with patch("backend.database.calculation_history.utc_now", return_value=stamp or f"{TODAY}T00:00:00.000000+00:00"):
                record_calculation(RISK, calculate_demo(RISK))
        auth.create_user("intern", PASSWORD, ["internal"])
        auth.login("intern", PASSWORD)
        with closing(sqlite3.connect(auth.auth_path())) as db, db:
            db.execute("INSERT INTO login_attempts VALUES ('jemand', ?, 0)", (old,))
        folder = data_dir() / "backups" / "alt"
        folder.mkdir(parents=True)
        for name, age in (("alt.db", 92), ("neu.db", 10), ("notiz.txt", 200)):
            (folder / name).write_bytes(b"x")
            os.utime(folder / name, (time.time() - age * 86400,) * 2)
        outside = data_dir() / "fremd.db"
        outside.write_bytes(b"x")
        os.utime(outside, (time.time() - 200 * 86400,) * 2)
        (folder / "verweis.db").symlink_to(outside)
        run = erasure.preview("chefin")["run_id"]
        self.assertTrue((folder / "alt.db").exists())
        self.assertEqual([(i["kind"], i["expected"], i["file_name"]) for i in erasure.runs()[0]["items"]],
                         [("calculations", 1, None), ("security", 1, None), ("backup", None, "alt/alt.db")])
        self.assertEqual(erasure.approve(run, "chefin")["erased"], 3)
        self.assertEqual({p.name for p in folder.iterdir()}, {"neu.db", "notiz.txt", "verweis.db"})
        self.assertTrue(outside.exists())
        with closing(sqlite3.connect(calculations_path())) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM premium_calculations").fetchone()[0], 1)
        self.assertEqual(len(auth.list_users()), 1)

    def test_preview_erases_nothing_and_items_are_checked_again(self):
        self.expired()
        content = self.rows("SELECT content FROM documents")
        run = erasure.preview("chefin")["run_id"]
        self.assertEqual(self.rows("SELECT content FROM documents"), content)
        store.place_measure(self.ada, "hold", "Streitfall", "tester")
        self.assertEqual(erasure.approve(run, "chefin"), {"erased": 0, "skipped": 2, "failed": 0, "run_id": run})
        self.assertEqual({i["reason"] for i in erasure.runs()[0]["items"]}, {retention.HOLD})
        self.assertEqual(self.rows("SELECT content FROM documents"), content)

    def test_new_cases_are_not_part_of_an_approved_run(self):
        run = erasure.preview("chefin")["run_id"]
        self.expired()
        self.assertEqual(erasure.approve(run, "chefin")["erased"], 0)
        self.assertEqual(self.found("Testweg"), {"Testweg"})

    def test_each_run_is_decided_once_and_only_the_latest(self):
        first, second = (erasure.preview("chefin")["run_id"] for _ in range(2))
        with self.assertRaisesRegex(ValueError, "neuere Vorschau"):
            erasure.approve(first, "chefin")
        erasure.reject(second, "Falscher Zeitpunkt", "chefin")
        for action in (lambda: erasure.approve(second, "chefin"), lambda: erasure.reject(second, "Nochmal", "chefin")):
            with self.assertRaisesRegex(ValueError, "bereits entschieden"):
                action()
        with self.assertRaisesRegex(ValueError, "nicht gefunden"):
            erasure.approve(99, "chefin")

    def test_interrupted_run_continues(self):
        self.expired()
        run = erasure.preview("chefin")["run_id"]
        original, calls = inventory.erase, []

        def fail_once(*args):
            calls.append(1)
            if len(calls) == 1:
                original(*args)
                raise sqlite3.OperationalError("disk I/O error")
            return original(*args)
        with patch.object(inventory, "erase", fail_once), patch("builtins.print"):
            self.assertEqual(erasure.approve(run, "chefin"), {"erased": 0, "skipped": 1, "failed": 1, "run_id": run})
        self.assertEqual(self.found("Testweg"), {"Testweg"})
        self.assertEqual(erasure.approve(run, "chefin")["erased"], 1)
        self.assertEqual(self.run_erasure()["erased"], 1)
        self.assertEqual(self.found("Testweg", "Beispiel"), set())

    def test_daily_job_erases_only_by_a_released_rule(self):
        self.expired()
        with patch("backend.jobs.rulesets.current", return_value=rulesets.current() | {"erasure-runs": "nicht-freigegeben"}):
            daily.run_all()
        self.assertEqual(self.rows("SELECT * FROM erasure_runs"), [])
        daily.run_all()
        self.assertEqual([run["recorded_by"] for run in self.rows("SELECT * FROM erasure_runs")], ["Regel"])
        self.assertTrue(self.rows("SELECT 1 FROM erasure_results WHERE outcome = 'erased'"))
        self.assertTrue(list((data_dir() / "backups").glob("automation-loeschlauf-*.db")))


class PrivacyApiTests(PrivacyCase):
    def test_internal_routes(self):
        base = f"/api/internal/customers/{self.ada}/privacy"
        auth.create_user("ada-konto", PASSWORD, ["customer"], self.ada)
        answer = request(base + "/disclosure", {"reason": "Anfrage"}, USERS["internal"])
        self.assertEqual(answer.status, 200)
        account = answer.json()["disclosure"]["accounts"][0]
        self.assertEqual(account["username"], "ada-konto")
        self.assertFalse({"salt", "password_hash"} & set(account))
        self.assertEqual(request(base + "/erasure", {"reason": "Bitte"}, USERS["internal"]).json()["outcome"], "rejected")
        self.assertEqual(request(base + "/measures", {"kind": "hold", "reason": "Streit"}, USERS["internal"]).status, 200)
        self.assertEqual(request(base + "/measures/lift", {"kind": "hold", "reason": "Ende"}, USERS["internal"]).status, 200)
        self.assertEqual(request(base, user=USERS["internal"]).json()["running"], [self.pid])
        for path, body in (("/measures", {"kind": "x", "reason": "a"}), ("/measures", {"kind": ["hold"], "reason": "a"}),
                           ("/erasure", {"reason": " "}), ("/erasure", {}), ("/disclosure", {"reason": "a", "x": 1})):
            self.assertEqual(request(base + path, body, USERS["internal"]).status, 400, (path, body))
        for area in ("customer", "technical"):
            self.assertEqual(request(base, user=USERS[area]).status, 403)

    def test_only_an_admin_controls_runs(self):
        self.expired()
        self.assertEqual(request("/api/admin/erasure-runs", {}, USERS["internal"]).status, 403)
        run = request("/api/admin/erasure-runs", {"start": True}, ADMIN).json()["run_id"]
        path = f"/api/admin/erasure-runs/{run}/approve"
        self.assertEqual(request(path, {"confirm": True}, USERS["internal"]).status, 403)
        for body in ({"confirm": False}, {"confirm": "ja"}, {}):
            self.assertEqual(request(path, body, ADMIN).status, 400)
        self.assertEqual(self.found("Testweg"), {"Testweg"})
        self.assertEqual(request(path, {"confirm": True}, ADMIN).json()["erased"], 2)
        shown = request("/api/admin/erasure-runs", user=ADMIN).json()["runs"][0]
        self.assertEqual({i["outcome"] for i in shown["items"]}, {"erased"})
        self.assertEqual(request("/api/admin/erasure-runs/x/approve", {"confirm": True}, ADMIN).status, 400)

    def test_restricted_portal_login_is_refused(self):
        self.end(TODAY - timedelta(days=30))
        auth.create_user("ada-konto", PASSWORD, ["customer"], self.ada)
        login = lambda: request("/api/auth/login", {"username": "ada-konto", "password": PASSWORD}).status
        self.assertEqual(login(), 200)
        store.request_erasure(self.ada, "Bitte löschen", "tester")
        self.assertEqual(login(), 401)


if __name__ == "__main__":
    unittest.main()
