"""Interner Quartalsbericht, siehe Abnahmekriterien in docs/recht/quartalsbericht.md."""
import csv
import io
import sqlite3
import unittest
from contextlib import closing
from datetime import date, timedelta
from unittest.mock import patch

from api_client import USERS, request
from holder_case import BERTA, RISK
from test_schadenzahlung import PaymentCase
from backend.database import applications as store, oversight_store, report_store, worklist_store
from backend.database.paths import contracts_path
from backend.jobs import daily, rulesets
from backend.modules.law_compliance_reporting.reports import draft, export, figures, quarters
from backend.modules.oversight.register import QUARTERLY_REPORTS
from backend.modules.products.demo_tariff import calculate_demo

BASE = "/api/internal/reports"
LEADER = {"username": "chefin", "roles": ["internal", "management"], "customer_id": None}
ANNA = USERS["internal"]


class QuarterTests(unittest.TestCase):
    def test_boundaries_and_order(self):
        last = quarters.parse("2026-Q4")
        self.assertEqual((last.start, last.end, last.next().code, last.previous().code), ("2026-10-01", "2027-01-01", "2027-Q1", "2026-Q3"))
        self.assertEqual([quarters.of_day(day).code for day in ("2026-03-31", "2026-04-01", "2026-12-31")], ["2026-Q1", "2026-Q2", "2026-Q4"])
        self.assertEqual([item.code for item in quarters.between(last, quarters.parse("2027-Q2"))], ["2026-Q4", "2027-Q1", "2027-Q2"])
        self.assertEqual(quarters.between(last, last.previous()), [])

    def test_days_are_german_days(self):
        span = quarters.parse("2026-Q3").span("x")
        self.assertEqual((span["start_stamp"], span["end_stamp"]), ("2026-06-30T22:00:00.000000+00:00", "2026-09-30T22:00:00.000000+00:00"))

    def test_other_codes_are_refused(self):
        for value in ("2026-Q5", "2026", "1999-Q1", "2026-Q1 ", None, 20261, ["2026-Q1"]):
            with self.subTest(value), self.assertRaisesRegex(ValueError, "JJJJ-Q1"):
                quarters.parse(value)


class ExportTests(unittest.TestCase):
    def test_amounts_keep_sign_and_cents(self):
        self.assertEqual([export.decimal(value, "amount") for value in (0, 5, -5, 123456, -100)], ["0,00", "0,05", "-0,05", "1234,56", "-1,00"])
        self.assertEqual(export.decimal(1234, "count"), "1234")


class ReportCase(PaymentCase):
    def setUp(self):
        super().setUp()
        self.first = quarters.of_day(str(self.start))

    def after(self, quarter, days=0):
        return str(date.fromisoformat(quarter.end) + timedelta(days=days))

    def drafted(self, quarter=None, days=0):
        """Entwurf des Tageslaufs nach dem Ende des Quartals."""
        with self.at(self.after(quarter or self.first, days)):
            self.assertEqual(report_store.draft_due()[2], 0)
            return self.latest()

    def latest(self):
        return report_store.details(report_store.overview()["reports"][0]["id"])

    def totals(self, report, key="value"):
        return {row["code"]: row[key] for row in report["totals"]}

    def cents(self, amount):
        return int(amount * 100)


class DraftTests(ReportCase):
    def test_the_daily_run_drafts_each_quarter_once(self):
        with self.at(self.after(self.first, -1)):
            self.assertEqual(daily.run_reports()["created"], 0)
        with self.at(self.after(self.first)):
            result = daily.run_reports()
            self.assertEqual((result["checked"], result["created"], result["failed"]), (1, 1, 0))
            self.assertIn("1 Entwürfe erstellt", daily.summary(result))
            self.assertEqual(daily.run_reports()["checked"], 0)
            report = self.latest()
        self.assertEqual((report["quarter"], report["version"], report["state"], report["recorded_by"], report["ruleset"]), (self.first.code, 1, "draft", "system", figures.RULESET))
        self.assertEqual((self.totals(report)["contracts_new"], self.totals(report)["contracts_active"], self.totals(report)["annual_premium"]), (1, 1, self.cents(self.premium)))

    def test_missing_quarters_are_made_up(self):
        self.drafted()
        third = self.first.next().next()
        with self.at(self.after(third)):
            self.assertEqual(report_store.draft_due(), (2, 2, 0))
        self.assertEqual([item["quarter"] for item in report_store.overview()["reports"]], [third.code, self.first.next().code, self.first.code])
        self.assertIn("nicht freigegeben", " ".join(self.latest()["content"]["open_points"]))

    def test_no_report_without_a_contract(self):
        with self.at(self.first.start):
            self.assertEqual(report_store.draft_due(), (0, 0, 0))
        with self.at(self.after(self.first)), self.assertRaisesRegex(ValueError, "keinen Vertrag"):
            report_store.create(self.first.previous().code, "anna")
        with self.at(self.after(self.first, -1)), self.assertRaisesRegex(ValueError, "noch nicht beendet"):
            report_store.create(self.first.code, "anna")

    def test_a_paused_process_catches_up_later(self):
        switch = lambda state: oversight_store.switch(QUARTERLY_REPORTS, state, "Test", "chefin", True, rulesets.current())
        with self.at(self.after(self.first)):
            switch("paused")
            self.assertEqual(report_store.draft_due(), (1, 0, 0))
        with self.at(self.after(self.first, 1)):
            switch("running")
            self.assertEqual(report_store.draft_due(), (1, 1, 0))

    def test_a_failed_report_stops_the_later_ones(self):
        third = self.first.next().next()
        self.drafted()
        with self.at(self.after(third)), patch.object(draft, "build", side_effect=RuntimeError("x")), patch("builtins.print") as printed:
            self.assertEqual(report_store.draft_due(), (2, 0, 1))
        self.assertIn("RuntimeError", printed.call_args[0][0])
        self.assertEqual(len(report_store.overview()["reports"]), 1)


class FigureTests(ReportCase):
    def test_money_and_claims_of_a_quarter(self):
        second = self.first.next()
        inside = lambda days: str(date.fromisoformat(second.start) + timedelta(days=days))
        with self.at(inside(5)):
            store.record_payment(self.pid, str(self.premium), inside(4), "anna")
            payment = self.rows("SELECT MAX(id) AS id FROM payments")[0]["id"]
        with self.at(inside(6)):
            store.reverse_payment(self.pid, payment, "chargeback", inside(6), "anna", "Rückgabe")
        with self.at(inside(10)):
            claim = self.reviewed("property_damage", "property_damage", day=(date.fromisoformat(inside(2)) - self.start).days, estimated_amount="200")
            claim = self.decide(claim, self.entry(claim, amount="80.50"))
            self.approve(self.propose(claim))
        report = self.drafted(second)
        found = self.totals(report)
        self.assertEqual((found["premium_received"], found["premium_reversed"], found["premium_open"], found["customer_credit"]),
                         (self.cents(self.premium), -self.cents(self.premium), self.cents(self.premium), 0))
        self.assertEqual((found["claims_reported"], found["items_reported"], found["items_paid"], found["items_refused"], found["items_open"], found["claims_paid"]), (1, 2, 1, 0, 1, 8050))
        reserves = sum(self.cents(float(row["amount"])) for row in self.rows("SELECT amount FROM claim_reserves WHERE id IN (SELECT MAX(id) FROM claim_reserves GROUP BY item_id)"))
        self.assertEqual((found["claims_reserve"], found["claims_expense"]), (reserves, 8050 + reserves))
        self.assertTrue(all(check["passed"] for check in report["content"]["checks"]), report["content"]["checks"])

    def test_earned_premium_adds_up_to_the_invoice(self):
        net = sum(self.cents(float(row["net_amount"])) for row in self.rows("SELECT net_amount FROM invoices"))
        self.assertGreater(net, 0)
        end = self.rows("SELECT MAX(period_to) AS day FROM invoices")[0]["day"]
        earned, now = 0, "2999-01-01T00:00:00.000000+00:00"
        with closing(store.open_store()) as db:
            for quarter in quarters.between(self.first, quarters.of_day(end)):
                values = figures.measure(db, quarter, now)
                earned += sum(values["premium_earned"].values())
                self.assertEqual(sum(values["premium_unearned"].values()), net - earned)
        self.assertEqual(earned, net)

    def test_a_change_of_the_contract_is_no_new_contract(self):
        with self.at(self.day(50)):
            self.change()
        quarter = quarters.of_day(self.switch)
        with self.at(self.after(quarter)):
            report_store.create(quarter.code, "anna")
            found = self.totals(self.latest())
        self.assertEqual((found["contracts_new"], found["contracts_ended"], found["contracts_active"]), (int(quarter == self.first), 0, 1))

    def test_an_ended_contract_counts_on_its_last_day(self):
        end = self.first.next().next().start
        with self.at(self.day(1)):
            store.cancel(self.pid, end, reason="customer_request")
        with self.at(self.after(quarters.of_day(end))):
            for quarter in (self.first.next(), quarters.of_day(end)):
                report_store.create(quarter.code, "anna")
            reports = {item["quarter"]: self.totals(report_store.details(item["id"])) for item in report_store.overview()["reports"]}
        self.assertEqual([(found["contracts_ended"], found["contracts_active"]) for _, found in sorted(reports.items())], [(0, 1), (1, 0)])

    def test_credit_of_one_customer_covers_no_debt_of_another(self):
        risk = dict(RISK, postal_code=BERTA["postal_code"])
        with self.at(self.day(2)):
            other = store.submit(risk, calculate_demo(risk), str(self.start + timedelta(days=5)), customer=BERTA)["id"]
            second = store.issue(other)["policy_id"]
            store.record_payment(second, "1000", self.day(2), "anna")
        found = self.totals(self.drafted())
        self.assertEqual(found["premium_open"], self.cents(self.premium))
        self.assertGreater(found["customer_credit"], 0)

    def test_gaps_become_open_points(self):
        with self.at(self.day(3)):
            self.report(1)
        with closing(sqlite3.connect(contracts_path())) as db, db:
            for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'claim_reserves'").fetchall():
                db.execute(f"DROP TRIGGER {name}")
            db.execute("DELETE FROM claim_reserves")
        self.assertIn("1 Teilschäden ohne Reserve. Die Schadenreserve ist zu niedrig.", self.drafted()["content"]["open_points"])


class VersionTests(ReportCase):
    def test_later_entries_change_no_version(self):
        before = self.drafted()
        with self.at(self.after(self.first, 5)):
            store.record_payment(self.pid, "10", self.day(3), "anna")
        with self.at(self.after(self.first, 6)):
            check = report_store.recheck(before["id"])
            self.assertEqual((check["intact"], check["reproduced"], check["deviations"]), (True, True, []))
            self.assertEqual({(item["code"], item["now"] - item["stored"]) for item in check["changes"]}, {("premium_received", 1000), ("premium_open", -1000)})
            report_store.create(self.first.code, "anna")
            with self.assertRaisesRegex(ValueError, "keine Zahl geändert"):
                report_store.create(self.first.code, "anna")
        self.assertEqual(report_store.details(before["id"])["content"], before["content"])
        self.assertEqual([(item["version"], item["state"]) for item in report_store.overview()["reports"]], [(2, "draft"), (1, "superseded")])

    def test_the_next_report_names_changed_figures(self):
        self.drafted()
        with self.at(self.after(self.first, 5)):
            store.record_payment(self.pid, "10", self.day(3), "anna")
        report = self.drafted(self.first.next())
        self.assertEqual({(item["code"], item["now"] - item["reported"]) for item in report["content"]["corrections"]}, {("premium_received", 1000), ("premium_open", -1000)})
        self.assertEqual(self.totals(report, "previous")["premium_received"], 1000)

    def test_nothing_can_be_changed_or_deleted(self):
        report = self.drafted()
        report_store.decide(report["id"], "approved", None, "chefin")
        with closing(store.open_store()) as db:
            for statement in ("UPDATE supervisory_reports SET content = '{}'", "DELETE FROM supervisory_reports", "UPDATE supervisory_report_decisions SET outcome = 'returned', reason = 'x'",
                              "DELETE FROM supervisory_report_decisions"):
                with self.subTest(statement), self.assertRaisesRegex(sqlite3.IntegrityError, "Report is final"):
                    db.execute(statement)

    def test_a_manipulated_version_is_noticed(self):
        report = self.drafted()
        with closing(sqlite3.connect(contracts_path())) as db, db:
            for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'supervisory_reports'").fetchall():
                db.execute(f"DROP TRIGGER {name}")
            changed = {**report["content"], "figures": [{**row, "value": row["value"] + 1} for row in report["content"]["figures"]]}
            db.execute("UPDATE supervisory_reports SET content = ?", (draft.encoded(changed),))
        check = report_store.recheck(report["id"])
        self.assertEqual((check["intact"], check["reproduced"], len(check["deviations"])), (False, False, len(figures.FIGURES)))

    def test_no_customer_data(self):
        with self.at(self.day(3)):
            self.report(1)
        text = draft.encoded(self.drafted()["content"])
        for row in self.rows("SELECT id, last_name, street, email FROM customers"):
            for value in row.values():
                self.assertNotIn(str(value), text)
        self.assertNotIn(self.pid, text)


class DecisionTests(ReportCase):
    def decision(self, report, action, body=None, user=LEADER):
        return request(f"{BASE}/{report['id']}/{action}", body or {}, user)

    def test_only_management_decides_and_only_once(self):
        report = self.drafted()
        self.assertEqual([self.decision(report, action, {"reason": "x"} if action == "return" else {}, ANNA).status for action in ("approve", "return")], [403, 403])
        self.assertIn("Begründung", self.decision(report, "return", {"reason": " "}).json()["error"])
        self.assertEqual(self.decision(report, "approve").status, 200)
        self.assertIn("bereits entschieden", self.decision(report, "return", {"reason": "x"}).json()["error"])
        found = request(f"{BASE}/{report['id']}", user=ANNA).json()
        self.assertEqual((found["report"]["state"], found["report"]["decided_by"], found["can_decide"]), ("approved", "chefin", False))

    def test_a_return_allows_a_new_version_with_the_same_figures(self):
        report = self.drafted()
        self.assertEqual(self.decision(report, "return", {"reason": "Reserve klären"}).status, 200)
        with self.at(self.after(self.first, 3)):
            again = request(BASE, {"quarter": self.first.code}, ANNA)
        self.assertEqual((again.status, again.json()["report"]["version"]), (200, 2))
        self.assertIn("neuere Fassung", self.decision(report, "approve").json()["error"])

    def test_an_approved_version_stays_valid_until_the_next_approval(self):
        report = self.drafted()
        self.decision(report, "approve")
        with self.at(self.after(self.first, 2)):
            store.record_payment(self.pid, "10", self.day(3), "anna")
        with self.at(self.after(self.first, 3)):
            second = report_store.create(self.first.code, "anna")
        states = lambda: [item["state"] for item in report_store.overview()["reports"]]
        self.assertEqual(states(), ["draft", "approved"])
        self.decision(second, "approve")
        self.assertEqual(states(), ["approved", "superseded"])

    def test_the_database_refuses_a_decision_on_an_old_version(self):
        report = self.drafted()
        self.decision(report, "return", {"reason": "x"})
        with self.at(self.after(self.first, 3)):
            report_store.create(self.first.code, "anna")
            report_store.decide(self.latest()["id"], "returned", "x", "chefin")
            third = report_store.create(self.first.code, "anna")
        with closing(store.open_store()) as db, self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO supervisory_report_decisions (report_id, outcome, recorded_by, recorded_at, effective_at) SELECT MIN(id), 'approved', 'x', '2027-01-01', '2027-01-01' FROM supervisory_reports")
        self.assertEqual(third["version"], 3)

    def test_open_reports_reach_the_worklist(self):
        cases = lambda: [(case["label"], case["role"], case["href"]) for case in worklist_store.overview()["cases"] if case["kind"] == "report"]
        report = self.drafted()
        self.assertEqual(cases(), [("Quartalsbericht freigeben", "management", f"#/reports/{report['id']}")])
        self.decision(report, "return", {"reason": "x"})
        self.assertEqual(len(cases()), 1)
        with self.at(self.after(self.first, 3)):
            second = report_store.create(self.first.code, "anna")
        self.decision(second, "approve")
        self.assertEqual(cases(), [])


class ApiTests(ReportCase):
    def test_table_and_csv_show_the_same_figures(self):
        report = self.drafted()
        answer = request(f"{BASE}/{report['id']}/csv", user=ANNA)
        self.assertEqual(answer.status, 200)
        sent = {name.lower(): value for name, value in answer.sent}
        self.assertIn("text/csv", sent["content-type"])
        self.assertIn(f"quartalsbericht-{self.first.code}-fassung-1-nicht-freigegeben.csv", sent["content-disposition"])
        raw = answer.wfile.getvalue()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";"))
        lines = report["content"]["lines"]
        shown = {(row["code"], "Gesamt" if row["product"] is None else lines[row["product"]]): (export.decimal(row["value"], row["unit"]), export.decimal(row["previous"], row["unit"]))
                 for row in (*report["totals"], *report["content"]["figures"])}
        self.assertEqual({(row["Kennung"], row["Sparte"]): (row["Wert"], row["Vorquartal"]) for row in rows}, shown)
        self.assertEqual(len(rows), len(shown))
        self.assertIn((export.decimal(self.cents(self.premium), "amount")), {row["Wert"] for row in rows if row["Kennung"] == "premium_billed"})

    def test_access_and_unknown_reports(self):
        report = self.drafted()
        for path in ("", f"/{report['id']}", f"/{report['id']}/check", f"/{report['id']}/csv"):
            with self.subTest(path):
                self.assertEqual(request(BASE + path, user=ANNA).status, 200)
                self.assertEqual(request(BASE + path).status, 401)
                self.assertEqual(request(BASE + path, user=USERS["customer"]).status, 403)
        self.assertEqual([request(f"{BASE}/99{more}", user=ANNA).status for more in ("", "/check", "/csv")], [404] * 3)
        self.assertEqual(request(f"{BASE}/x", user=ANNA).status, 400)
        for body in ({}, {"quarter": "2026"}, {"quarter": self.first.code, "more": 1}):
            self.assertEqual(request(BASE, body, ANNA).status, 400)


if __name__ == "__main__":
    unittest.main()
