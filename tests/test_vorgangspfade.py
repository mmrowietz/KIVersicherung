"""Zustandspfade des Vorgangskatalogs: Definition, Schnittstelle und Abgleich mit dem tatsächlichen Verhalten."""
import unittest
from dataclasses import replace
from datetime import date, timedelta
from unittest.mock import patch

from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from holder_case import BERTA, RISK
from state_observer import observe, undeclared
from test_schadenzahlung import PaymentCase
from test_todesfall import IBAN, DeathCase
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.products import catalog, presentation
from backend.modules.products.business_events import LineEventCatalog
from backend.modules.products.demo_tariff import DEMO_VERSION, calculate_demo
from backend.modules.products.line_events import PRIVATE_LIABILITY_EVENTS as LINE
from backend.modules.products.states import SUBJECTS, Transition, paths

EVENTS = {event.code: event for event in LINE.events}
PATHS = [path | {"event": event.code} for event in LINE.events for path in event.paths()]
TODAY = date.today()


def ahead(days):
    return str(TODAY + timedelta(days=days))


class DefinitionTests(unittest.TestCase):
    def test_every_event_and_every_state_is_part_of_a_path(self):
        self.assertEqual({path["event"] for path in PATHS}, set(EVENTS))
        for subject in SUBJECTS.values():
            used = {path[end] for path in PATHS for end in ("from", "to") if path["subject"] == subject.code}
            self.assertEqual(used, {state.code for state in subject.states}, subject.code)

    def test_keys_are_unique_and_name_the_path(self):
        keys = [path["key"] for path in PATHS]
        self.assertEqual(len(set(keys)), len(keys))
        self.assertIn("contract.active>policyholder_death>contract.ended_death", keys)

    def test_consequences_and_paths_fit_together(self):
        effects = {"end_contract": ("contract", {"cancelled_customer", "cancelled_insurer", "ended_death"}),
                   "transfer_contract": ("contract", {"active"}), "renew_contract": ("contract", {"active"}),
                   "expiry_letter": ("contract", {"expiring"}), "restore_contract": ("contract", {"active"}),
                   "store_mandate": ("mandate", {"active"}), "end_mandate": ("mandate", {"ended"}),
                   "suspend_mandate": ("mandate", {"suspended"}), "pause_dunning": ("dunning", {"paused"}),
                   "lock_portal_access": ("portal_access", {"locked"}), "agree_payment_frequency": ("payment_frequency", {"monthly"}),
                   "open_claim": ("claim_item", {"reported"}), "start_claim_review": ("claim_item", {"in_review"}),
                   "decide_claim_items": ("claim_item", {"payable"}), "propose_claim_payment": ("claim_payment", {"pending"}),
                   "pay_claim_item": ("claim_payment", {"approved"}), "book_claim_repayment": ("claim_item", {"closed"})}
        for event in LINE.events:
            for consequence in set(event.consequences) & set(effects):
                subject, targets = effects[consequence]
                reached = {p["to"] for p in event.paths() if p["subject"] == subject}
                self.assertTrue(targets & reached, (event.code, consequence))

    def test_invalid_transitions_are_rejected(self):
        for values in (("unknown", ("active",)), ("contract", ()), ("contract", ("active", "active")), ("contract", ("none",)),
                       ("contract", ("active",), "locked")):
            with self.subTest(values), self.assertRaises(ValueError):
                Transition(*values)
        same = Transition("contract", ("active",))
        with self.assertRaises(ValueError):
            paths("x", (same, Transition("contract", ("active",), "active")))
        with self.assertRaisesRegex(ValueError, "Zustandsübergänge"):
            LineEventCatalog("x", "1", (replace(LINE.events[0], transitions=()),))


class CatalogRouteTests(unittest.TestCase):
    def test_route_is_technical_and_complete(self):
        answer = request("/api/technical/business-events", user=USERS["technical"])
        self.assertEqual(answer.status, 200)
        entry, = answer.json()["catalogs"]
        self.assertEqual(entry["versions"], ["demo-1", "demo-2", "demo-3"])
        self.assertEqual({e["code"] for e in entry["catalog"]["events"]}, set(EVENTS))
        self.assertEqual(sum(len(e["paths"]) for e in entry["catalog"]["events"]), len(PATHS))
        self.assertEqual([s["code"] for s in answer.json()["subjects"]], list(SUBJECTS))
        self.assertEqual(request("/api/technical/business-events", user=USERS["internal"]).status, 403)

    def test_versions_with_other_events_are_listed_separately(self):
        fewer = replace(DEMO_VERSION.business_events, codes=DEMO_VERSION.business_events.codes[:3])
        changed = replace(DEMO_VERSION, business_events=fewer, renewal_rules=None, tariff_change_rules=None,
                          adjustment_rules=None, claim_rules=None, reserve_rules=None)
        with patch.dict(catalog.VERSIONS, {("phv-demo", "demo-2"): changed}):
            self.assertEqual([c["versions"] for c in presentation.event_catalog()["catalogs"]], [["demo-1", "demo-3"], ["demo-2"]])


class ObservedCase:
    """Vergleicht jeden ausgeführten Vorgang mit dem Katalog."""
    def setUp(self):
        super().setUp()
        watch = observe()
        self.seen = watch.__enter__()
        self.addCleanup(watch.__exit__, None, None, None)

    def tearDown(self):
        self.assertEqual(undeclared(LINE.events, self.seen), [])

    def saw(self, *expected, subject="contract"):
        """``expected``: Vorfall, Startzustand und Endzustand."""
        for event, start, end in expected:
            self.assertIn((event, subject, start, end), self.seen)


class ExpiringContractTests(ObservedCase, DeathCase):
    """Vertrag endet in 25 Tagen und wird nicht verlängert, weil Ada danach schon einen anderen Vertrag hat."""
    begins_in, term_days = -340, 365

    def setUp(self):
        super().setUp()
        self.other(DEMO_CUSTOMER)
        daily.run_renewals(ahead(0))
        self.saw(("contract_expiry", "active", "expiring"))

    def other(self, customer):
        risk = dict(RISK, postal_code=customer["postal_code"])
        app = store.submit(risk, calculate_demo(risk), ahead(100), customer=customer)
        store.issue(app["id"])

    def test_customer_ends_it_earlier(self):
        store.cancel(self.pid, ahead(20), reason="customer_request")
        self.saw(("customer_cancellation", "expiring", "cancelled_customer"))

    def test_changes_keep_the_end(self):
        store.correct_birth_date(self.ada, "1980-01-01", "Ausweis")
        offer = next(o for o in store.tariff_options(self.pid, ahead(5))["options"] if o["version"] == "demo-3")
        store.change_tariff(self.pid, "demo-3", ahead(5), offer["premium"], "tester")
        self.saw(("birth_date_correction", "expiring", "expiring"), ("tariff_change", "expiring", "expiring"))

    def test_insurer_ends_it_for_unpaid_premium(self):
        for days in (-320, -300):
            daily.run_dunning(ahead(days))
        store.insurer_cancel(self.pid, "payment_default", ahead(10), "tester")
        self.saw(("payment_default", "expiring", "cancelled_insurer"))

    def test_longer_notice_periods_come_too_late(self):
        for option in store.insurer_options(self.pid):
            if option["code"] in ("insurer_ordinary", "insurer_after_claim"):
                self.assertGreaterEqual(option["earliest"], self.term_end)

    def test_new_holder_removes_the_expiry(self):
        self.change(ahead(5))
        self.saw(("policyholder_change", "expiring", "active"))

    def test_death_ends_it_and_retraction_brings_the_expiry_back(self):
        self.report()
        self.retract()
        self.saw(("policyholder_death", "expiring", "ended_death"), ("policyholder_death_retraction", "ended_death", "expiring"))

    def test_death_after_the_end_changes_nothing(self):
        with self.at(ahead(60)):
            self.report(ahead(50))
        self.saw(("policyholder_death", "expiring", "expiring"))

    def test_retraction_of_a_continuation_restores_the_expiry(self):
        self.continue_with()
        self.retract()
        self.saw(("policyholder_death_continuation", "expiring", "active"), ("policyholder_death_retraction", "active", "expiring"))


class ExpiringContinuationTests(ObservedCase, DeathCase):
    begins_in, term_days = -340, 365

    def test_expiry_of_the_new_holder_ends_with_the_retraction(self):
        risk = dict(RISK, postal_code=BERTA["postal_code"])
        app = store.submit(risk, calculate_demo(risk), ahead(100), customer=BERTA)
        store.issue(app["id"])
        self.continue_with(customer_id=app["customer_id"])
        daily.run_renewals(ahead(0))
        self.retract()
        self.saw(("policyholder_death_continuation", "active", "active"), ("contract_expiry", "active", "expiring"),
                 ("policyholder_death_retraction", "expiring", "active"))


class SpecialCancellationTests(ObservedCase, DeathCase):
    """Beitragserhöhung kurz vor dem Ende: Die Mitteilung kommt vor der Entscheidung, die Kündigung danach."""
    begins_in, term_days = -(365 - 31), 370

    def test_special_cancellation_of_an_expiring_contract(self):
        start, year = self.day(0), self.start.replace(year=self.start.year + 1)
        self.assertLess(str(year), self.term_end, start)
        risk = dict(RISK, postal_code=DEMO_CUSTOMER["postal_code"])
        store.issue(store.submit(risk, calculate_demo(risk), ahead(200), customer=DEMO_CUSTOMER)["id"])
        adjustment = store.preview_adjustment("phv-demo", "demo-2", "5", ahead(0), "Höhere Schadenkosten", "anna")
        store.approve_adjustment(adjustment["id"], "bernd")
        notice, decision = str(year - timedelta(days=31)), str(date.fromisoformat(self.term_end) - timedelta(days=30))
        with self.at(notice):
            daily.run_adjustments(notice)
        with self.at(decision):
            daily.run_renewals(decision)
            store.cancel_after_increase(self.pid)
        self.saw(("premium_adjustment", "active", "active"), ("special_cancellation", "expiring", "cancelled_customer"))


class CancelledContractTests(ObservedCase, PaymentCase, DeathCase):
    """Bereits gekündigte Verträge laufen bis zum Vertragsende weiter und lassen Änderungen zu."""
    begins_in = -200

    report, claim = DeathCase.report, PaymentCase.report

    def default(self):
        for days in (-180, -160):
            daily.run_dunning(ahead(days))

    def test_insurer_ends_a_contract_the_customer_cancelled(self):
        for reason, day in (("payment_default", ahead(10)), ("insurer_ordinary", str(self.start.replace(year=self.start.year + 1))),
                            ("insurer_after_claim", ahead(40))):
            with self.subTest(reason):
                self.default()
                claim = store.start_claim_review(self.claim()["id"], "anna") if reason == "insurer_after_claim" else None
                if claim:
                    self.decide(claim)
                store.cancel(self.pid, ahead(400), reason="customer_request")
                store.insurer_cancel(self.pid, reason, day, "tester")
                self.saw((reason, "cancelled_customer", "cancelled_insurer"))
                store.withdraw_cancellation(self.pid)

    def test_changes_before_the_end(self):
        for code, end in (("cancelled_customer", lambda: store.cancel(self.pid, ahead(400), reason="customer_request")),
                          ("cancelled_insurer", lambda: (self.default(), store.insurer_cancel(self.pid, "payment_default", ahead(400), "tester")))):
            end()
            current = store.tariff_options(self.pid, ahead(5))
            option = next(o for o in current["options"] if o["version"] != current["version"])
            store.change_tariff(self.pid, option["version"], ahead(0), option["premium"], "tester")
            store.correct_birth_date(self.ada, "1980-01-01" if code == "cancelled_customer" else "1981-01-01", "Ausweis")
            self.saw(("tariff_change", code, code), ("birth_date_correction", code, code))
            store.withdraw_cancellation(self.pid)

    def test_premium_adjustment_before_the_end(self):
        year = self.start.replace(year=self.start.year + 1)
        for code, end in (("cancelled_customer", lambda: store.cancel(self.pid, ahead(500), reason="customer_request")),
                          ("cancelled_insurer", lambda: (self.default(), store.insurer_cancel(self.pid, "payment_default", ahead(500), "tester")))):
            with self.subTest(code):
                self.setUp()
                end()
                adjustment = store.preview_adjustment("phv-demo", "demo-2", "5", ahead(0), "Höhere Schadenkosten", "anna")
                store.approve_adjustment(adjustment["id"], "bernd")
                with self.at(str(year - timedelta(days=60))):
                    daily.run_adjustments(str(year - timedelta(days=60)))
                self.saw(("premium_adjustment", code, code))

    def test_death_replaces_the_insurers_cancellation(self):
        self.default()
        store.insurer_cancel(self.pid, "payment_default", ahead(10), "tester")
        self.report()
        self.retract()
        with self.at(ahead(30)):
            self.report(ahead(20))
        self.saw(("policyholder_death", "cancelled_insurer", "ended_death"), ("policyholder_death", "cancelled_insurer", "cancelled_insurer"),
                 ("policyholder_death_retraction", "ended_death", "cancelled_insurer"))

    def test_insurer_cancels_a_continued_contract(self):
        self.continue_with()
        store.insurer_cancel(self.pid, "insurer_ordinary", str(self.start.replace(year=self.start.year + 1)), "tester")
        self.retract()
        self.saw(("policyholder_death_retraction", "cancelled_insurer", "active"))

    def test_previous_holder_of_a_contract_ended_by_death(self):
        berta = self.change(ahead(0))
        self.report(ahead(0), berta)
        store.correct_birth_date(self.ada, "1980-01-01", "Ausweis")
        self.report()
        self.saw(("birth_date_correction", "ended_death", "ended_death"), ("policyholder_death", "ended_death", "ended_death"))


class RestrictionPathTests(ObservedCase, DeathCase):
    begins_in = -100

    def mandate(self, customer):
        view = store.policy_account(self.pid, customer_id=customer)["mandate"]
        return "active" if view["active"] else view["ended"][-1]["ended_kind"]

    def test_mandates_after_report_and_retraction(self):
        store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester")
        berta = self.continue_with()
        store.grant_mandate(self.pid, "Berta Muster", IBAN, "tester")
        self.assertEqual((self.mandate(self.ada), self.mandate(berta)), ("death", "active"))
        self.retract()
        self.assertEqual((self.mandate(self.ada), self.mandate(berta)), ("active", "holder_change"))
        self.saw(("policyholder_death_continuation", "active", "suspended"), subject="mandate")

    def test_every_payment_frequency_can_follow_every_other(self):
        ways = ("monthly", "quarterly", "yearly", "quarterly", "monthly", "yearly")
        for frequency in ways:
            store.change_payment_frequency(self.pid, frequency, "tester")
        self.saw(*(("payment_frequency_change", a, b) for a, b in zip(("yearly", *ways), ways)), subject="payment_frequency")

    def test_retraction_restores_the_payment_frequency(self):
        ways = ("yearly", "quarterly", "monthly")
        for before in ways:
            for during in ways:
                if before != during:
                    if store.policy_account(self.pid)["payment_terms"]["next"]["frequency"] != before:
                        store.change_payment_frequency(self.pid, before, "tester")
                    known = [c["id"] for c in self.rows("SELECT id FROM customers") if c["id"] != self.ada]
                    self.continue_with(**({"customer_id": known[0]} if known else {}))
                    store.change_payment_frequency(self.pid, during, "tester")
                    self.retract()
                    self.saw(("policyholder_death_retraction", during, before), subject="payment_frequency")


class ClaimPathTests(ObservedCase, PaymentCase):
    def test_reclaims(self):
        claim = self.redecide(self.paid())  # 80,50 gezahlt, 50 entschieden
        claim = self.redecide(claim, amount="40")
        self.review(claim, "clara")
        claim = self.review(claim)
        claim = self.redecide(claim, amount="80.50")
        self.review(claim, "clara")
        claim = self.redecide(self.review(claim), amount="100")
        claim = self.redecide(claim, amount="60")
        claim = self.redecide(claim, amount="90")
        claim = self.redecide(claim, amount="60", reason="Erneut")
        claim = self.assign(claim)
        self.redecide(claim, amount="60")
        self.saw(("claim_decision", "reclaim", "reclaim"), ("claim_review", "reclaim", "reclaim"), ("claim_decision", "reclaim", "closed"),
                 ("claim_review", "closed", "closed"), ("claim_decision", "payable", "reclaim"), ("claim_decision", "reclaim", "payable"),
                 ("claim_reassignment", "reclaim", "in_review"), ("claim_decision", "in_review", "reclaim"), subject="claim_item")

    def test_payment_from_proposal_to_approval(self):
        self.redecide(self.propose(self.decided()))
        self.saw(("claim_payment_proposal", "none", "pending"), ("claim_decision", "pending", "outdated"), subject="claim_payment")


if __name__ == "__main__":
    unittest.main()
