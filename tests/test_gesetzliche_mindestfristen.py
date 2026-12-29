"""Eigene Fristen je Produkt, nie schlechter für den Kunden als das Gesetz."""
import unittest
from dataclasses import replace
from datetime import date, timedelta
from unittest.mock import patch

from api_client import USERS, request
from holder_case import HolderCase
from test_vertragsverlaengerung import RenewalCase
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.policies.periods import next_working_day, one_year_later
from backend.modules.products import catalog, legal_minimum
from backend.modules.products.demo_tariff import DEMO_VERSION
from backend.modules.products.termination_terms import TerminationTerms

KEY = ("phv-demo", "demo-2")
EVENTS = DEMO_VERSION.business_events
TERMS = DEMO_VERSION.termination_terms


def event(code, **changes):
    """Produkt, das einen Vorgang der Sparte abweichend regelt."""
    original = next(item for item in EVENTS.events() if item.code == code)
    return replace(DEMO_VERSION, business_events=replace(EVENTS, overrides=(replace(original, **changes),)))


def terms(**changes):
    return replace(DEMO_VERSION, termination_terms=replace(TERMS, version="eigene-v1", **changes))


def without(code):
    return replace(DEMO_VERSION, business_events=replace(EVENTS, codes=tuple(item for item in EVENTS.codes if item != code)))


class MinimumTests(unittest.TestCase):
    def assert_rejected(self, build, *parts):
        with self.assertRaises(ValueError) as caught:
            build()
        for part in ("gesetzliche Mindestanforderungen", *parts):
            self.assertIn(part, str(caught.exception))

    def test_every_version_meets_every_minimum(self):
        for version in catalog.VERSIONS.values():
            found = legal_minimum.checks(version)
            self.assertTrue(all(item.met for item in found))
            self.assertEqual(len({item.code for item in found}), len(found))
            self.assertTrue(all(item.provision and item.required and item.actual for item in found))

    def test_exact_minimum_is_allowed(self):
        terms(application_withdrawal_days=14, withdrawal_longest_months=12, cancellation_notice_days=89, cancellation_backdating_days=0)
        event("insurer_ordinary", notice_days=31, notice_months=0)
        event("insurer_ordinary", notice_days=14, notice_months=1)
        event("insurer_after_claim", notice_days=0, notice_months=1)

    def test_better_rules_for_customers_are_allowed(self):
        terms(application_withdrawal_days=60, withdrawal_longest_months=36, cancellation_notice_days=0, cancellation_backdating_days=90, claim_cancellation_months=3)
        event("insurer_ordinary", notice_days=200, notice_months=6)
        event("insurer_after_claim", effective_rule="insurance_year_end")
        for code in ("insurer_ordinary", "insurer_after_claim"):  # Auf eigene Rechte darf der Versicherer verzichten.
            without(code)
        replace(DEMO_VERSION, adjustment_rules=replace(DEMO_VERSION.adjustment_rules, termination_months=2, notice_days=80, lead_days=90))

    def test_worse_terms_are_rejected_with_provision_and_values(self):
        for changes, parts in (
                ({"application_withdrawal_days": 13}, ("§ 8 Abs. 1 VVG", "13 Tage", "mindestens 14 Tage")),
                ({"claim_cancellation_months": 0}, ("§§ 92, 111 VVG", "0 Monate", "mindestens 1 Monat")),
                ({"withdrawal_longest_months": 11}, ("§ 8 Abs. 4 VVG", "11 Monate", "mindestens 12 Monate")),
                ({"cancellation_notice_days": 90}, ("§ 11 Abs. 3 VVG", "90 Tage", "höchstens 3 Monate"))):
            with self.subTest(changes):
                self.assert_rejected(lambda: terms(**changes), "phv-demo demo-2", *parts)
        self.assert_rejected(lambda: terms(application_withdrawal_days=1, cancellation_notice_days=200), "§ 8 Abs. 1", "§ 11 Abs. 3")

    def test_worse_events_are_rejected(self):
        for build, part in (
                (lambda: event("insurer_ordinary", notice_days=30, notice_months=0), "§ 11 Abs. 3"),
                (lambda: event("insurer_ordinary", delivery_days=0), "ab Zugang"),
                (lambda: event("insurer_ordinary", notice_days=None, notice_months=0, delivery_days=0), "keine eigene Vorfrist"),
                (lambda: event("insurer_ordinary", effective_rule="any_day"), "§ 11 Abs. 2"),
                (lambda: event("insurer_after_claim", notice_days=30, notice_months=0), "§§ 92, 111"),
                (lambda: event("insurer_after_claim", preconditions=()), "ohne zeitliche Grenze"),
                (lambda: event("payment_default", preconditions=()), "§ 38"),
                (lambda: event("payment_default", consequences=("end_contract", "insurer_cancellation_letter", "settle_premium")), "§ 38"),
                (lambda: without("payment_default_cure"), "§ 38"),
                (lambda: without("application_withdrawal"), "§§ 8 Abs. 1, 9"),
                (lambda: event("application_withdrawal", consequences=("revoke_application", "revoke_contract")), "§§ 8 Abs. 1, 9"),
                (lambda: without("customer_cancellation"), "§ 11 Abs. 2"),
                (lambda: without("customer_after_claim"), "§§ 92, 111"),
                (lambda: event("customer_after_claim", preconditions=("recent_claim_decision", "premium_increase")), "§§ 92, 111"),
                (lambda: event("customer_cancellation", preconditions=("recent_claim_benefit",)), "§ 11 Abs. 2"),
                (lambda: event("customer_cancellation", notice_days=5), "§ 11 Abs. 2"),
                (lambda: event("customer_cancellation", effective_rule="term_end"), "§ 11 Abs. 2"),
                (lambda: event("special_cancellation", preconditions=("premium_increase", "recent_claim_benefit")), "§ 40"),
                (lambda: replace(DEMO_VERSION, termination_reasons=replace(
                    DEMO_VERSION.termination_reasons, withdrawal_codes=("duplicate_application",))), "ohne Begründung")):
            with self.subTest(part):
                self.assert_rejected(build, part)

    def test_no_product_renews_for_more_than_a_year(self):
        with self.assertRaisesRegex(ValueError, "§ 11 Abs. 1 VVG"):
            replace(DEMO_VERSION, renewal_rules=replace(DEMO_VERSION.renewal_rules, years=2))
        rules = replace(DEMO_VERSION.renewal_rules)
        object.__setattr__(rules, "years", 2)  # Auch die Prüfung der Produktversion weist sie ab.
        self.assert_rejected(lambda: replace(DEMO_VERSION, renewal_rules=rules), "§ 11 Abs. 1")

    def test_customers_never_have_the_longer_notice(self):
        short = event("insurer_ordinary", notice_days=0, notice_months=1).business_events
        replace(DEMO_VERSION, business_events=short, termination_terms=replace(TERMS, cancellation_notice_days=28))
        self.assert_rejected(lambda: replace(DEMO_VERSION, business_events=short, termination_terms=replace(TERMS, cancellation_notice_days=29)),
                             "nicht länger (28 Tage)")

    def test_line_without_minimum_is_rejected(self):
        with patch.dict(legal_minimum.LINES, clear=True), self.assertRaisesRegex(ValueError, "privathaftpflicht fehlen gesetzliche"):
            replace(DEMO_VERSION, version="neu")

    def test_invalid_longest_period(self):
        for value in (-1, True, 121, "12"):
            with self.assertRaises(ValueError):
                TerminationTerms("v", 14, 14, 30, value)

    def test_catalog_shows_product_rule_and_minimum(self):
        path = "/api/technical/product-catalog/privathaftpflicht/phv-demo/demo-2"
        minimum = request(path, user=USERS["technical"]).json()["product"]["legal_minimum"]
        row = next(item for item in minimum["checks"] if item["code"] == "withdrawal_days")
        self.assertEqual((row["actual"], row["required"], row["provision"], row["met"]), ("14 Tage", "mindestens 14 Tage", "§ 8 Abs. 1 VVG", True))
        self.assertEqual(catalog.version_rules()[0]["cancellation_rule"], "Jeder Tag ab Ende der Vorfrist")


class ProductCase(HolderCase):
    begins_in = -100
    product = DEMO_VERSION

    def setUp(self):
        self.enterContext(patch.dict(catalog.VERSIONS, {KEY: self.product}))
        super().setUp()

    def letters(self, kind):
        return [r["content"] for r in self.rows("SELECT * FROM documents WHERE kind = ? ORDER BY rowid", kind)]


class LongerWithdrawalTests(ProductCase):
    """Ein Produkt mit 30 Tagen Widerrufsfrist."""
    product = terms(application_withdrawal_days=30)

    def test_own_period_is_stated_and_applied(self):
        self.assertIn("innerhalb von 30 Tagen ohne Begründung", self.letters("policy")[0])
        with self.at(self.day(0)):
            daily.run_deliveries(self.day(0))
        last = next_working_day(self.start + timedelta(days=4 + 30))
        given = {"first_name": "Ada", "last_name": "Beispiel", "contract_number": self.pid, "email": "ada@example.invalid"}
        for day, outcome in ((last + timedelta(days=1), "rejected"), (last, "accepted")):
            with self.at(str(day)):
                store.declare_withdrawal(given)
            result = self.rows("SELECT * FROM withdrawal_decisions ORDER BY rowid")[-1]
            self.assertEqual((result["outcome"], result["deadline"], result["ruleset"]), (outcome, str(last), "eigene-v1"))


class YearEndTests(ProductCase):
    """Ein Produkt, das nur zum Ende des Versicherungsjahres mit zwei Monaten Frist kündbar ist."""
    product = replace(event("customer_cancellation", effective_rule="insurance_year_end"),
                      termination_terms=replace(TERMS, version="jahresende-v1", cancellation_notice_days=59, cancellation_backdating_days=0))

    def setUp(self):
        super().setUp()
        self.end = one_year_later(self.start)

    def cancel(self, effective, received):
        with self.at(str(received)):
            return store.cancel(self.pid, str(effective), reason="customer_request")

    def offered(self, day):
        with self.at(str(day)):
            return next(p for p in store.list_policies() if p["id"] == self.pid)["earliest_cancellation"]

    def test_only_the_end_of_the_insurance_year(self):
        received = self.end - timedelta(days=100)
        for day in (self.end - timedelta(days=1), self.end + timedelta(days=1)):
            with self.assertRaisesRegex(ValueError, f"Ende eines Versicherungsjahres zu. Der nächste Termin ist der {self.end}"):
                self.cancel(day, received)
        self.cancel(self.end, received)
        self.assertEqual([r["outcome"] for r in self.rows("SELECT * FROM change_reviews WHERE change_code = 'customer_cancellation' ORDER BY rowid")],
                         ["rejected", "rejected", "accepted"])

    def test_notice_boundary(self):
        last = self.end - timedelta(days=59)
        self.assertEqual((self.offered(last), self.offered(last + timedelta(days=1))), (str(self.end), str(one_year_later(self.end))))
        with self.assertRaisesRegex(ValueError, "Vor- oder Rückdatierungsfrist"):
            self.cancel(self.end, last + timedelta(days=1))
        self.cancel(self.end, last)

    def test_rejected_withdrawal_names_the_next_possible_day(self):
        with self.at(self.day(0)):
            daily.run_deliveries(self.day(0))
        with self.at(self.day(60)):
            store.withdraw_own_contract(self.pid, self.ada, "tester")
        self.assertIn(f"frühestens zum {self.end} kündigen", self.letters("withdrawal")[0])


class YearEndRenewalTests(RenewalCase):
    def setUp(self):
        self.enterContext(patch.dict(catalog.VERSIONS, {KEY: YearEndTests.product}))
        super().setUp()

    def test_renewal_letter_names_the_own_notice(self):
        self.renew()
        self.assertIn(f"Frist von 59 Tagen zum Ende eines Versicherungsjahres kündigen, auch zum {self.term_end}", self.letters("renewal")[0]["content"])


class DefaultTests(ProductCase):
    def test_any_day_after_the_notice(self):
        with self.at(self.day(50)):
            offered = next(p for p in store.list_policies() if p["id"] == self.pid)["earliest_cancellation"]
            self.assertEqual(offered, self.day(64))
            store.cancel(self.pid, offered, reason="customer_request")


if __name__ == "__main__":
    unittest.main()
