"""Beitragsanpassung im Bestand: Vorschau, Freigabe, Umsetzung und Sonderkündigung."""
import sqlite3
import threading
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal as D
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from holder_case import BERTA, RISK, HolderCase
import reasons
from oversight_case import approve
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.documents import service as documents
from backend.modules.policies.change_reviews import ADJUSTMENT, RENEWAL, TERMINATION
from backend.modules.policies.periods import month_after_receipt, one_year_later
from backend.modules.products.demo_tariff import DEMO_VERSION, EXTENDED_DEMO_VERSION, calculate_demo
from backend.modules.products.premium_adjustment import PremiumAdjustmentRules

CONTACT = {"first_name": "Carla", "last_name": "Kontakt", "street": "Briefweg", "house_number": "9",
           "postal_code": "50667", "city": "Köln"}


def cents(value):
    return value.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def tariff(factor="1", version=DEMO_VERSION, **risk):
    """Unabhängig gerechneter Beitrag: Tarif mal Faktor."""
    quote = calculate_demo(dict(RISK, **risk), version)
    return cents((D(quote["damage_cost"]) + D(quote["fixed_cost"])) * D(factor))


class AdjustmentCase(HolderCase):
    """Vertrag von Ada im ersten Jahr. Bis zum nächsten Versicherungsjahr sind es 95 oder 96 Tage."""
    begins_in = -270

    def setUp(self):
        super().setUp()
        self.year = self.term_end or str(one_year_later(self.start))

    def near(self, days, base=None):
        """Tag relativ zum Beginn des nächsten Versicherungsjahres."""
        return str(date.fromisoformat(base or self.year) + timedelta(days=days))

    def propose(self, percent="5", start=None, version="demo-2"):
        return store.preview_adjustment("phv-demo", version, percent, start or str(today()), "Höhere Schadenkosten", "anna")

    def approved(self, *args, **options):
        adjustment = self.propose(*args, **options)
        return approve(adjustment["id"])

    def run_at(self, day, job=daily.run_adjustments):
        with self.at(day):
            result = job(day)
        self.assertEqual(0, sum(r["failed"] for r in result) if isinstance(result, list) else result["failed"],
                         self.rows("SELECT detail FROM job_run_items WHERE outcome = 'failed'"))
        return result

    def results(self):
        return self.rows(f"SELECT * FROM {ADJUSTMENT.rows} ORDER BY id")

    def letters(self, kind="premium_adjustment"):
        return self.rows("SELECT * FROM documents WHERE policy_id = ? AND kind = ? ORDER BY recorded_at, rowid", self.pid, kind)

    def stand(self, day):
        """Stand nach allen Vorgängen, auch den mit gestellter Uhr erfassten."""
        return store.policy_at(self.pid, day, "2200-01-01T00:00:00+00:00")

    def premium_at(self, day):
        return D(self.stand(day)["quote"]["premium"])

    def known_berta(self):
        """Berta als Kundin ohne Vertrag. Neue Kunden lassen sich mit vorgestellter Uhr nicht anlegen."""
        risk = dict(RISK, postal_code=BERTA["postal_code"], age=36, birth_date="1990-05-05")
        return store.submit(risk, calculate_demo(risk), str(today()), customer=BERTA)["customer_id"]

    def policy(self):
        return next(p for p in store.list_policies() if p["id"] == self.pid)

    def other_contract(self, start, customer=BERTA, end=None):
        risk = dict(RISK, postal_code=customer["postal_code"])
        app = store.submit(risk, calculate_demo(risk), start, customer=customer, end=end)
        return store.issue(app["id"])["policy_id"]


class PreviewTests(AdjustmentCase):
    def test_shows_number_and_effect_without_changing_contracts(self):
        other = self.other_contract(str(today()))
        before = self.rows("SELECT COUNT(*) AS n FROM policy_versions") + self.rows("SELECT COUNT(*) AS n FROM documents")
        result = self.propose(start=str(today() + timedelta(days=1)))
        expected = tariff("1.05") + tariff("1.05", postal_code="80331")
        old = tariff() + tariff(postal_code="80331")
        self.assertEqual((result["policies"], result["increases"], D(result["previous_total"]), D(result["total"]), D(result["difference"])),
                         (2, 2, old, expected, expected - old))
        self.assertEqual({i["policy_id"]: i["effective_at"] for i in store.adjustment_details(result["id"])["items"]},
                         {self.pid: self.year, other: str(one_year_later(today()))})
        self.assertEqual(self.rows("SELECT COUNT(*) AS n FROM policy_versions") + self.rows("SELECT COUNT(*) AS n FROM documents"), before)

    def test_without_approval_nothing_happens(self):
        adjustment = self.propose()
        self.assertEqual(self.run_at(self.near(-40))["checked"], 0)
        store.reject_adjustment(adjustment["id"], "Zu hoch", "anna")
        self.assertEqual(self.run_at(self.near(-39))["checked"], 0)
        self.assertEqual((self.results(), self.premium_at(self.year)), ([], self.premium))

    def test_approval_needs_two_persons_once(self):
        adjustment = self.propose()
        first = store.approve_adjustment(adjustment["id"], "anna")
        self.assertEqual((first["decided_by"], first["approvals"]), (None, ["anna"]))
        with self.assertRaisesRegex(ValueError, "zweite Person"):
            store.approve_adjustment(adjustment["id"], "anna")
        self.assertEqual(self.run_at(self.near(-40))["checked"], 0)
        with closing(store.open_store()) as db, self.assertRaises(sqlite3.IntegrityError):
            db.execute("""INSERT INTO premium_adjustment_decisions (adjustment_id, outcome, recorded_by, recorded_at, effective_at)
                          VALUES (?, 'approved', 'anna', '2027-01-01', '2027-01-01')""", (adjustment["id"],))
        self.assertEqual(store.approve_adjustment(adjustment["id"], "bernd")["approvals"], ["anna", "bernd"])
        for decide in (lambda: store.approve_adjustment(adjustment["id"], "carla"),
                       lambda: store.reject_adjustment(adjustment["id"], "Zu spät", "carla")):
            with self.assertRaisesRegex(ValueError, "bereits entschieden"):
                decide()
        with self.assertRaisesRegex(ValueError, "nicht gefunden"):
            store.approve_adjustment(99, "bernd")

    def test_database_rejects_changes_without_approval(self):
        adjustment = self.propose()
        insert = """INSERT INTO policy_changes (id, policy_id, kind, recorded_at, effective_at, reason, change_code, adjustment_id)
                    VALUES ('x', ?, ?, '2027-01-01', '2027-01-01', 'Test', 'premium_adjustment', ?)"""
        with closing(store.open_store()) as db:
            for kind, number in (("adjustment", adjustment["id"]), ("adjustment", None), ("family", adjustment["id"])):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(insert, (self.pid, kind, number))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE premium_adjustments SET percent = '9'")

    def test_invalid_values_are_refused(self):
        for percent in ("0", "20.01", "-21", "1.005", "x", "", "NaN", "Infinity", "1e9", 5, None):
            with self.assertRaises(ValueError, msg=percent):
                self.propose(percent)
        for start in (str(today() - timedelta(days=1)), str(one_year_later(today()) + timedelta(days=1)), "morgen"):
            with self.assertRaises(ValueError, msg=start):
                self.propose(start=start)
        with self.assertRaisesRegex(ValueError, "Unbekannte Produktversion"):
            self.propose(version="demo-9")
        with self.assertRaisesRegex(ValueError, "Kein Vertrag"):
            self.propose(version="demo-3")
        self.assertEqual(store.list_adjustments(), [])

    def test_one_open_preview_and_one_year_between_adjustments(self):
        first = self.propose()
        with self.assertRaisesRegex(ValueError, "wartet bereits"):
            self.propose()
        store.reject_adjustment(first["id"], "Neu rechnen", "anna")
        self.approved()
        with self.assertRaisesRegex(ValueError, "ein Jahr danach"):
            self.propose(start=str(one_year_later(today()) - timedelta(days=1)))
        self.propose(start=str(one_year_later(today())))

    def test_contracts_from_the_key_date_on_are_not_included(self):
        self.other_contract(str(today()))
        self.assertEqual(self.propose()["policies"], 1)

    def test_rules_keep_the_deadline_before_the_adjustment(self):
        for values in ({"notice_days": 30}, {"lead_days": 30}, {"termination_months": 0}, {"termination_months": 2}, {"max_percent": D(0)}):
            with self.assertRaises(ValueError, msg=values):
                PremiumAdjustmentRules(**{"version": "v", "max_percent": D(10), **values})
        with self.assertRaisesRegex(ValueError, "Vorgänge für Beitragsanpassung"):
            replace(DEMO_VERSION, business_events=replace(DEMO_VERSION.business_events, codes=("tariff_change", "contract_renewal")))


class RunTests(AdjustmentCase):
    def test_applies_once_sixty_days_ahead_and_informs_the_customer(self):
        self.approved()
        self.assertEqual(self.run_at(self.near(-61))["created"], 0)
        self.assertEqual(self.run_at(self.near(-60))["created"], 1)
        for day in (-60, -59, 0, 10):
            self.assertEqual(self.run_at(self.near(day))["checked"], 0)
        new = tariff("1.05")
        self.assertEqual((self.premium_at(self.near(-1)), self.premium_at(self.year)), (self.premium, new))
        result, = self.results()
        until = str(month_after_receipt(date.fromisoformat(self.near(-56))))
        self.assertEqual((result["outcome"], result["effective_at"], result["previous_premium"], result["premium"], result["terminable_until"]),
                         ("adjusted", self.year, str(self.premium), str(new), until))
        letter, = self.letters()
        for text in (f"Zum {self.year}", "um 5.00 %", "Höhere Schadenkosten", f"Bisheriger Jahresbeitrag: {self.premium} EUR",
                     f"{new} EUR", f"bis einschließlich {until}"):
            self.assertIn(text, letter["content"])
        self.assertEqual(self.letters("endorsement"), [])

    def test_next_invoice_uses_the_adjusted_premium(self):
        self.approved()
        self.run_at(self.near(-60), daily.run_all)
        self.run_at(self.near(-30), daily.run_all)
        invoices = self.rows("SELECT * FROM invoices ORDER BY period_from")
        self.assertEqual([(i["kind"], i["period_from"], D(i["amount"])) for i in invoices],
                         [("premium", str(self.start), self.premium), ("premium", self.year, tariff("1.05"))])

    def test_parallel_runs_adjust_once(self):
        self.approved()
        with self.at(self.near(-50)):
            threads = [threading.Thread(target=daily.run_adjustments, args=(self.near(-50),)) for _ in range(4)]
            [t.start() for t in threads]
            [t.join() for t in threads]
        self.assertEqual((len(self.results()), len(self.letters())), (1, 1))
        self.assertEqual(self.premium_at(self.year), tariff("1.05"))

    def test_a_failure_leaves_nothing_behind(self):
        self.approved()
        with patch.object(documents, "create_adjustment_document", side_effect=ValueError("Abbruch")), self.at(self.near(-50)):
            self.assertEqual(daily.run_adjustments(self.near(-50))["failed"], 1)
        self.assertEqual((self.results(), self.premium_at(self.year)), ([], self.premium))
        self.assertEqual(self.run_at(self.near(-49))["created"], 1)

    def test_too_late_for_the_notice_moves_to_the_following_year(self):
        self.approved()
        self.assertEqual(self.run_at(self.near(-30))["created"], 0)
        following = str(one_year_later(date.fromisoformat(self.year)))
        self.assertEqual(self.run_at(self.near(-60, following))["created"], 1)
        self.assertEqual((self.results()[0]["effective_at"], self.premium_at(self.near(-1, following))), (following, self.premium))

    def test_latest_day_with_sufficient_notice(self):
        self.approved()
        self.assertEqual(self.run_at(self.near(-40))["created"], 1)
        self.assertEqual(self.results()[0]["effective_at"], self.year)

    def test_two_adjustments_multiply_and_round_once(self):
        self.approved("3.33")
        self.run_at(self.near(-60))
        second = str(one_year_later(today()))
        self.approved("-1.11", second)
        following = str(one_year_later(date.fromisoformat(self.year)))
        self.run_at(self.near(-60, following))
        self.assertEqual(self.premium_at(self.year), tariff("1.0333"))
        self.assertEqual(self.premium_at(following), tariff(D("1.0333") * D("0.9889")))
        self.assertEqual(len(self.results()), 2)

    def test_ended_contract_is_skipped_with_a_reason(self):
        self.approved()
        store.cancel(self.pid, self.near(-5), reason="customer_request")
        self.run_at(self.near(-60))
        result, = self.results()
        self.assertEqual((result["outcome"], result["premium"], result["change_id"]), ("skipped", None, None))
        self.assertIn("endet vor dem Anpassungstag", result["decision_reason"])
        self.assertEqual(self.letters(), [])
        self.assertEqual({k: store.list_adjustments()[0][k] for k in ("adjusted", "skipped")}, {"adjusted": 0, "skipped": 1})

    def test_other_tariff_on_the_day_is_skipped(self):
        self.approved()
        store.change_tariff(self.pid, "demo-3", str(today()), str(tariff(version=EXTENDED_DEMO_VERSION)), "tester")
        self.run_at(self.near(-60))
        self.assertIn("anderen Tarif", self.results()[0]["decision_reason"])
        self.assertEqual(self.premium_at(self.year), tariff(version=EXTENDED_DEMO_VERSION))

    def test_waits_during_a_restriction(self):
        self.approved()
        with patch("backend.database.adjustment_store.measures.portal_locked", return_value=True):
            self.assertEqual(self.run_at(self.near(-60))["created"], 0)
        self.assertEqual(self.run_at(self.near(-59))["created"], 1)

    def test_adjustment_during_a_reversed_continuation_stays(self):
        berta = self.known_berta()
        self.approved()
        with self.at(self.near(-62)):
            store.report_death(self.ada, self.near(-63), "Anruf", CONTACT, "tester", continuation={
                "policy_id": self.pid, "customer_id": berta, "family": "Couple", "children": 0})
        self.run_at(self.near(-60))
        self.assertEqual(self.premium_at(self.year), tariff("1.05", family="Couple", postal_code="80331"))
        with self.at(self.near(-50)):
            store.retract_death(self.ada, "Verwechslung", "tester")
        self.assertEqual((self.stand(self.year)["customer_id"], self.premium_at(self.year)), (self.ada, tariff("1.05")))
        self.assertEqual([d["customer_id"] for d in self.letters()], [berta, self.ada])

    def test_database_allows_one_result_per_contract(self):
        self.approved()
        self.run_at(self.near(-60))
        with closing(store.open_store()) as db:
            columns = ", ".join(r[1] for r in db.execute("PRAGMA table_info(change_reviews)") if r[1] not in ("id", "change_id"))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(f"INSERT INTO change_reviews ({columns}) SELECT {columns} FROM change_reviews")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("""INSERT INTO policy_changes (id, policy_id, kind, recorded_at, effective_at, reason, change_code, adjustment_id)
                              SELECT 'x', policy_id, kind, recorded_at, effective_at, reason, change_code, adjustment_id FROM policy_changes""")


class LaterChangeTests(AdjustmentCase):
    def setUp(self):
        super().setUp()
        self.approved()
        self.run_at(self.near(-60))

    def test_family_change_keeps_the_factor_and_updates_the_notice(self):
        with self.at(self.near(-50)):
            store.change_policy(self.pid, {"family": "Couple"}, self.near(-50), "Heirat")
        self.assertEqual((self.premium_at(self.near(-1)), self.premium_at(self.year)), (tariff(family="Couple"), tariff("1.05", family="Couple")))
        self.assertEqual([d["title"].split()[0] for d in self.letters()], ["Mitteilung", "Aktualisierte"])
        self.assertIn(str(tariff("1.05", family="Couple")), self.letters()[1]["content"])
        with self.at(self.near(20)):
            store.change_policy(self.pid, {"children": 2}, self.near(20), "Kinder")
        self.assertEqual(self.premium_at(self.near(20)), tariff("1.05", family="Couple", children=2))
        factors = {r["effective_at"]: r["adjustment_factor"] for r in self.rows("SELECT * FROM policy_premium_calculations")}
        self.assertEqual(factors, {self.near(-50): None, self.year: "1.05", self.near(20): "1.05"})

    def test_earlier_periods_stay_unchanged(self):
        before = self.premium_at(self.near(-1))
        self.assertEqual((before, self.premium_at(str(self.start))), (self.premium, self.premium))
        self.assertEqual(sum(D(i["amount"]) for i in self.rows("SELECT * FROM invoices")), self.premium)

    def test_adjustment_belongs_to_the_tariff(self):
        with self.at(self.near(10)):
            plain = tariff(version=EXTENDED_DEMO_VERSION)
            offer = store.tariff_options(self.pid, self.near(10))["options"][0]
            self.assertEqual(D(offer["premium"]), plain)
            store.change_tariff(self.pid, "demo-3", self.near(10), offer["premium"], "tester")
        self.assertEqual(self.premium_at(self.near(10)), plain)
        with self.at(self.near(20)):
            back = store.tariff_options(self.pid, self.near(20))["options"][0]
            self.assertEqual(D(back["premium"]), tariff("1.05"))
            store.change_tariff(self.pid, "demo-2", self.near(20), back["premium"], "tester")
        self.assertEqual(self.premium_at(self.near(20)), tariff("1.05"))

    def test_tariff_change_before_the_day_suspends_the_adjustment(self):
        plain = tariff(version=EXTENDED_DEMO_VERSION)
        with self.at(self.near(-55)):
            store.change_tariff(self.pid, "demo-3", self.near(-10), str(plain), "tester")
            self.assertIsNone(self.policy()["special_termination"])
            with self.assertRaisesRegex(ValueError, "nach dem Tarifwechsel nicht mehr"):
                store.cancel_after_increase(self.pid)
        self.assertEqual((self.premium_at(self.year), len(self.letters())), (plain, 1))
        with self.at(self.near(5)):
            store.change_tariff(self.pid, "demo-2", self.near(5), str(tariff("1.05")), "tester")
        self.assertEqual(self.premium_at(self.near(5)), tariff("1.05"))

    def test_new_holder_takes_over_the_adjustment(self):
        berta = self.known_berta()
        with self.at(self.near(-50)):
            self.change(self.near(-20), customer_id=berta, birth_date=None)
        self.assertEqual(self.stand(self.year)["customer_id"], berta)
        self.assertEqual(self.premium_at(self.year), tariff("1.05", family="Couple", children=1, postal_code="80331"))
        self.assertEqual([d["customer_id"] for d in self.letters()], [self.ada, berta])
        self.assert_consistent()

    def test_reversed_continuation_keeps_the_adjustment(self):
        berta = self.known_berta()
        with self.at(self.near(5)):
            store.report_death(self.ada, self.near(4), "Anruf", CONTACT, "tester", continuation={
                "policy_id": self.pid, "customer_id": berta, "family": "Single", "children": 0})
        self.assertEqual(self.stand(self.near(6))["customer_id"], berta)
        with self.at(self.near(8)):
            store.retract_death(self.ada, "Verwechslung", "tester")
        self.assertEqual((self.stand(self.near(9))["customer_id"], self.premium_at(self.near(9))), (self.ada, tariff("1.05")))

    def test_disclosure_contains_the_adjustment(self):
        text = str(store.disclose(self.ada, "Anfrage", "tester", ()))
        self.assertIn("Beitragsanpassungen", text)
        self.assertIn("Vorschau von Beitragsanpassungen", text)


class SpecialTerminationTests(AdjustmentCase):
    def adjust(self, percent="5"):
        self.approved(percent)
        self.run_at(self.near(-60))

    def requests(self):
        return self.rows(f"SELECT * FROM {TERMINATION.rows} ORDER BY recorded_at")

    def test_ends_the_contract_on_the_adjustment_day(self):
        self.adjust()
        until = self.results()[0]["terminable_until"]
        with self.at(until):
            self.assertEqual(self.policy()["special_termination"]["terminable_until"], until)
            store.cancel_after_increase(self.pid, customer_id=self.ada)
            self.assertIsNone(self.policy()["special_termination"])
            with self.assertRaisesRegex(ValueError, "steht bereits fest"):
                store.cancel_after_increase(self.pid)
        self.assertEqual(self.stand(self.year)["status"], "cancelled")
        self.assertEqual(self.stand(self.near(-1))["status"], "active")
        self.assertEqual([(r["reason_code"], r["outcome"], r["effective_at"]) for r in self.requests()],
                         [("special_cancellation", "accepted", self.year), ("special_cancellation", "rejected", self.year)])
        self.assertIn("Sonderkündigung nach Beitragserhöhung", self.letters("cancellation")[0]["content"])
        self.run_at(self.near(-20), daily.run_all)
        self.assertEqual(sum(D(i["amount"]) for i in self.rows("SELECT * FROM invoices")), self.premium)

    def test_right_ends_after_one_month(self):
        self.adjust()
        late = str(date.fromisoformat(self.results()[0]["terminable_until"]) + timedelta(days=1))
        with self.at(late):
            self.assertIsNone(self.policy()["special_termination"])
            with self.assertRaisesRegex(ValueError, "abgelaufen"):
                store.cancel_after_increase(self.pid)
        self.assertEqual([r["outcome"] for r in self.requests()], ["rejected"])
        self.assertEqual(self.stand(self.year)["status"], "active")

    def test_lower_premium_gives_no_right(self):
        self.adjust("-5")
        self.assertIsNone(self.results()[0]["terminable_until"])
        self.assertNotIn("kündigen", self.letters()[0]["content"])
        with self.at(self.near(-59)), self.assertRaisesRegex(ValueError, "kein Sonderkündigungsrecht"):
            store.cancel_after_increase(self.pid)

    def test_replaces_a_later_cancellation_and_can_be_withdrawn(self):
        self.adjust()
        with self.at(self.near(-55)):
            store.cancel(self.pid, self.near(30), reason="customer_request")
            store.cancel_after_increase(self.pid)
            self.assertEqual(self.policy()["cancelled_to"], self.year)
            store.withdraw_cancellation(self.pid)
        self.assertEqual(self.premium_at(self.near(40)), tariff("1.05"))

    def test_insurer_cancellation_is_not_replaced(self):
        self.adjust()
        with self.at(self.near(-55)):
            reasons.insurer_cancel(self.pid, "insurer_ordinary", str(one_year_later(date.fromisoformat(self.year))), "tester")
            with self.assertRaisesRegex(ValueError, "Versicherer hat den Vertrag bereits gekündigt"):
                store.cancel_after_increase(self.pid)
            self.assertIsNone(self.policy()["special_termination"])

    def test_portal_only_for_the_own_contract(self):
        self.adjust()
        url = f"/api/customer/policies/{self.pid}/special-cancellation"
        with self.at(self.near(-55)):
            stranger = self.known_berta()
            self.assertEqual(request(url, {}, dict(USERS["customer"], customer_id=stranger)).status, 404)
            own = dict(USERS["customer"], customer_id=self.ada)
            self.assertEqual(request(url, {"effective_at": self.near(5)}, own).status, 400)
            self.assertEqual(request(url, {}, own).status, 200)
        self.assertEqual(self.stand(self.year)["status"], "cancelled")


class AgeTests(AdjustmentCase):
    """Zum nächsten Versicherungsjahr sinkt der Altersfaktor von 1,2 auf 1."""
    @property
    def risk(self):
        day = today() + timedelta(days=30)
        return dict(RISK, age=29, birth_date=str(date(day.year - 30, day.month, min(day.day, 28))))

    def test_age_on_the_adjustment_day_decides_about_the_right(self):
        self.assertEqual(self.premium, tariff(age=29))
        result = self.propose()
        self.assertEqual((result["increases"], D(result["total"])), (0, tariff("1.05", age=30)))
        approve(result["id"])
        self.run_at(self.near(-60))
        self.assertEqual((self.premium_at(self.year), self.results()[0]["terminable_until"]), (tariff("1.05", age=30), None))


class FixedTermTests(AdjustmentCase):
    """Auf ein Jahr befristeter Vertrag, dessen Verlängerung mit dem Anpassungstag zusammenfällt."""
    @property
    def term_days(self):
        return (one_year_later(self.start) - self.start).days  # Mit einem Schalttag 366, sonst wäre der Beitrag anteilig.

    def test_announced_before_and_effective_with_the_renewal(self):
        self.approved()
        self.run_at(self.near(-60), daily.run_all)
        self.assertEqual((len(self.results()), len(self.letters())), (1, 1))
        self.assertIsNone(self.stand(self.year))
        self.run_at(self.near(-30), daily.run_all)
        self.assertEqual(self.premium_at(self.year), tariff("1.05"))
        self.assertIn(f"{tariff('1.05')} EUR", self.letters("renewal")[0]["content"])
        self.assertEqual(len(self.letters()), 1)
        self.assertEqual([D(i["amount"]) for i in self.rows("SELECT * FROM invoices ORDER BY period_from")], [self.premium, tariff("1.05")])
        self.assertEqual(self.policy()["effective_until"], str(one_year_later(date.fromisoformat(self.year))))

    def test_special_termination_prevents_the_renewal(self):
        self.approved()
        self.run_at(self.near(-60))
        with self.at(self.near(-50)):
            self.assertIsNotNone(self.policy()["special_termination"])
            store.cancel_after_increase(self.pid)
        self.run_at(self.near(-30), daily.run_all)
        self.assertEqual(self.rows(f"SELECT * FROM {RENEWAL.rows}"), [])
        self.assertEqual(sum(D(i["amount"]) for i in self.rows("SELECT * FROM invoices")), self.premium)

    def test_key_date_after_the_renewal_counts_for_the_following_year(self):
        result = self.propose(start=self.near(10))
        following = str(one_year_later(date.fromisoformat(self.year)))
        self.assertEqual([i["effective_at"] for i in store.adjustment_details(result["id"])["items"]], [following])
        approve(result["id"])
        self.run_at(self.near(-30), daily.run_all)
        self.run_at(self.near(-60, following), daily.run_all)
        self.run_at(self.near(-30, following), daily.run_all)
        self.assertEqual((self.premium_at(self.near(-1, following)), self.premium_at(following)), (self.premium, tariff("1.05")))

    def test_change_between_notice_and_renewal_updates_the_notice(self):
        self.approved()
        self.run_at(self.near(-60))
        with self.at(self.near(-50)):
            store.change_policy(self.pid, {"family": "Couple"}, self.near(-50), "Heirat")
        self.run_at(self.near(-30), daily.run_all)
        self.assertEqual(self.premium_at(self.year), tariff("1.05", family="Couple"))
        self.assertIn(str(tariff("1.05", family="Couple")), self.letters()[-1]["content"])

    def test_cancelled_to_the_end_is_not_adjusted(self):
        self.approved()
        store.cancel(self.pid, self.year, reason="customer_request")
        self.run_at(self.near(-60))
        self.assertEqual(self.results()[0]["outcome"], "skipped")


class ApiTests(AdjustmentCase):
    def test_internal_workflow_with_two_leading_persons(self):
        base = "/api/internal/premium-adjustments"
        anna, bernd = (dict(USERS["internal"], username=name) for name in ("anna", "bernd"))
        body = {"product": "phv-demo", "version": "demo-2", "percent": "5", "effective_from": str(today()), "reason": "Kosten"}
        for area in ("customer", "technical"):
            self.assertEqual(request(base, body, USERS[area]).status, 403)
        self.assertEqual(request(base, dict(body, actor="x"), anna).status, 400)
        created = request(base, body, anna)
        self.assertEqual(created.status, 200, created.wfile.getvalue())
        number = created.json()["adjustment"]["id"]
        self.assertEqual(request(f"{base}/{number}/approve", {}, anna).status, 403)
        self.assertFalse(request(base, None, anna).json()["can_approve"])
        carla, bernd = (dict(user, roles=["internal", "management"]) for user in (dict(anna, username="carla"), bernd))
        self.assertTrue(request(base, None, carla).json()["can_approve"])
        self.assertIsNone(request(f"{base}/{number}/approve", {}, carla).json()["adjustment"]["decided_by"])
        self.assertEqual(request(f"{base}/{number}/approve", {}, carla).status, 400)
        self.assertEqual(request(f"{base}/{number}/approve", {}, bernd).json()["adjustment"]["decided_by"], "bernd")
        self.assertEqual(request(f"{base}/{number}/reject", {"reason": "Nein"}, bernd).status, 400)
        self.assertEqual(request(f"{base}/{number}", None, anna).json()["adjustment"]["items"][0]["policy_id"], self.pid)
        self.assertEqual(len(request(base, None, anna).json()["adjustments"]), 1)
        for invalid in ("x", "9" * 30, "99"):
            self.assertEqual(request(f"{base}/{invalid}", None, anna).status, 400)

    def test_product_rules_are_published(self):
        rules = {v["version"]: v["adjustment_rules"] for v in request("/api/internal/products/versions", None, USERS["internal"]).json()["versions"]}
        self.assertEqual(rules["demo-2"], {"version": "phv-adjustment-demo-v2", "max_percent": "20", "lead_days": 60,
                                           "notice_days": 40, "termination_months": 1, "delivery_days": 4})


if __name__ == "__main__":
    unittest.main()
