"""Zustandspfade des Vorgangskatalogs: Definition, Schnittstelle und Abgleich mit dem tatsächlichen Verhalten."""
import inspect
import re
import unittest
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from dunning_case import as_later_premium, dun
from holder_case import RISK, formerly_rejected
from state_observer import observe, undeclared
from test_schadenzahlung import PaymentCase
from test_todesfall import IBAN, DeathCase
import reasons
from oversight_case import approve
from backend.api import routes
from backend.api.channels import ROUTES
from backend.auth import service as auth
from backend.database import applications as store
from backend.database import small_claim_store
from backend.jobs import daily
from backend.modules.claims import demands, small_claims
from backend.modules.products import catalog, presentation
from backend.modules.products.business_events import LineEventCatalog
from backend.modules.products.demo_tariff import DEMO_VERSION, calculate_demo
from backend.modules.products.line_events import PRIVATE_LIABILITY_EVENTS as LINE
from backend.modules.products.states import SUBJECTS, Transition, paths
from backend.processes import event_catalog, general_events
from backend.processes.catalog import process_catalog

EVENTS = {event.code: event for event in LINE.events}
PATHS = [path | {"event": event.code} for event in LINE.events for path in event.paths()]
GENERAL = {event.code: event for event in general_events.EVENTS}
GENERAL_PATHS = [path | {"event": event.code} for event in general_events.EVENTS for path in event.paths()]
TODAY = today()


def ahead(days):
    return str(TODAY + timedelta(days=days))


class DefinitionTests(unittest.TestCase):
    def test_every_event_and_every_state_is_part_of_a_path(self):
        self.assertEqual({path["event"] for path in PATHS}, set(EVENTS))
        self.assertFalse(set(EVENTS) & set(GENERAL))
        for subject in SUBJECTS.values():
            used = {path[end] for path in PATHS + GENERAL_PATHS for end in ("from", "to") if path["subject"] == subject.code}
            self.assertEqual(used, {state.code for state in subject.states}, subject.code)

    def test_keys_are_unique_and_name_the_path(self):
        keys = [path["key"] for path in PATHS + GENERAL_PATHS]
        self.assertEqual(len(set(keys)), len(keys))
        self.assertIn("contract.active>policyholder_death>contract.ended_death", keys)

    def test_consequences_and_paths_fit_together(self):
        effects = {"end_contract": ("contract", {"cancelled_customer", "cancelled_insurer", "ended_death"}),
                   "transfer_contract": ("contract", {"active"}), "renew_contract": ("contract", {"active"}),
                   "restore_contract": ("contract", {"active"}),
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
        for values in (("unknown", ("active",)), ("contract", ()), ("contract", ("active", "active")), ("contract", ("unknown",)),
                       ("contract", ("active",), "locked")):
            with self.subTest(values), self.assertRaises(ValueError):
                Transition(*values)
        same = Transition("contract", ("active",))
        with self.assertRaises(ValueError):
            paths("x", (same, Transition("contract", ("active",), "active")))
        for first, second in (("", "Regeln nicht erfüllt"), ("Gleich", "Gleich")):
            with self.subTest(first), self.assertRaisesRegex(ValueError, "eigene Bedingung"):
                paths("x", (Transition("contract", ("active", "expiring"), "ended_death", first), Transition("contract", ("active",), "revoked", second)))
        with self.assertRaisesRegex(ValueError, "Zustandsübergänge"):
            LineEventCatalog("x", "1", (replace(LINE.events[0], transitions=()),))


class CatalogRouteTests(unittest.TestCase):
    def test_route_is_technical_and_complete(self):
        answer = request("/api/technical/business-events", user=USERS["technical"])
        self.assertEqual(answer.status, 200)
        entry, = answer.json()["catalogs"]
        self.assertEqual(entry["versions"], ["demo-1", "demo-2", "demo-3", "demo-4"])
        self.assertEqual({e["code"] for e in entry["catalog"]["events"]}, set(EVENTS))
        self.assertEqual(sum(len(e["paths"]) for e in entry["catalog"]["events"]), len(PATHS))
        general = {e["code"]: e for e in answer.json()["general"]["events"]}
        self.assertEqual(set(general), set(GENERAL))
        self.assertEqual((general["customer_change"]["triggers"], general["customer_change"]["executed_by"]),
                         (["Kundenportal", "Interne Steuerung"], "process"))
        self.assertEqual([s["code"] for s in answer.json()["subjects"]], list(SUBJECTS))
        self.assertEqual(request("/api/technical/business-events", user=USERS["internal"]).status, 403)

    def test_versions_with_other_events_are_listed_separately(self):
        fewer = replace(DEMO_VERSION.business_events, codes=("application_withdrawal", "customer_cancellation"))
        changed = replace(DEMO_VERSION, business_events=fewer, renewal_rules=None, tariff_change_rules=None,
                          adjustment_rules=None, claim_rules=None, reserve_rules=None)
        with patch.dict(catalog.VERSIONS, {("phv-demo", "demo-2"): changed}):
            self.assertEqual([c["versions"] for c in presentation.event_catalog()["catalogs"]], [["demo-1", "demo-3", "demo-4"], ["demo-2"]])


class CompletenessTests(unittest.TestCase):
    """Kein Ablauf ohne Eintrag im Katalog."""
    def test_every_writing_route_and_job_names_its_events(self):
        writing = {name for routes in ROUTES.values() for method, _, name in routes if method != "GET"}
        self.assertEqual(writing, set(event_catalog.ROUTE_EVENTS))
        self.assertEqual({name for name, _ in daily.JOBS}, set(event_catalog.JOB_EVENTS))
        source = inspect.getsource(routes)
        self.assertEqual(set(re.findall(r'method == "POST" and action == "([\w-]+)"', source)), set(event_catalog.AUTH_EVENTS))

    def test_every_implemented_event_has_a_trigger(self):
        states = {code: event.state for code, event in (EVENTS | GENERAL).items()}
        known = event_catalog.triggers()
        self.assertLessEqual(set(known), set(states))
        self.assertEqual({code for code, state in states.items() if state == "implemented"}, set(known))

    def test_documentation_names_every_event(self):
        text = (Path(__file__).parent.parent / "docs" / "betrieb" / "vorgangskatalog.md").read_text(encoding="utf-8")
        self.assertEqual([code for code in EVENTS | GENERAL if f"`{code}`" not in text], [])

    def test_every_graphical_process_shows_known_events(self):
        self.assertEqual({p["id"] for p in process_catalog()}, set(event_catalog.PROCESS_EVENTS))
        for process, codes in event_catalog.PROCESS_EVENTS.items():
            self.assertLessEqual(set(codes), set(EVENTS | GENERAL), process)

    def test_invalid_general_events_are_rejected(self):
        event = GENERAL["login"]
        for values in ({"code": ""}, {"category": "x"}, {"initiator": "x"}, {"consequences": ()}, {"transitions": ()}, {"state": "x"}):
            with self.subTest(values), self.assertRaises(ValueError):
                replace(event, **values)


class ObservedCase:
    """Vergleicht jeden ausgeführten Vorgang mit dem Katalog."""
    def setUp(self):
        as_later_premium(self)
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
    """Vertrag endet in 25 Tagen. Eine frühere Regel hatte die Verlängerung abgelehnt, das gilt weiter."""
    begins_in, term_days = -340, 365

    def setUp(self):
        super().setUp()
        formerly_rejected(self.pid)
        self.assertEqual(daily.run_renewals(ahead(0))["checked"], 0)

    def test_customer_ends_it_earlier(self):
        store.cancel(self.pid, ahead(20), reason="customer_request")
        self.saw(("customer_cancellation", "expiring", "cancelled_customer"))

    def test_changes_keep_the_end(self):
        store.correct_birth_date(self.ada, "1980-01-01", "Ausweis")
        offer = next(o for o in store.tariff_options(self.pid, ahead(5))["options"] if o["version"] == "demo-3")
        store.change_tariff(self.pid, "demo-3", ahead(5), offer["premium"], "tester")
        store.change_policy(self.pid, {"children": 1}, ahead(6), "Geburt")
        store.change_customer(self.ada, {"street": "Neuer Weg"}, ahead(7), "Umzug")
        self.saw(*((code, "expiring", "expiring") for code in ("birth_date_correction", "tariff_change", "household_change", "address_change")))

    def test_withdrawn_cancellations_bring_the_expiry_back(self):
        store.cancel(self.pid, ahead(20), reason="customer_request")
        store.withdraw_cancellation(self.pid)
        dun(ahead(-320), ahead(-300))
        reasons.insurer_cancel(self.pid, "payment_default", ahead(10), "tester")
        store.withdraw_cancellation(self.pid)
        self.saw(("cancellation_withdrawal", "cancelled_customer", "expiring"), ("cancellation_withdrawal", "cancelled_insurer", "expiring"))

    def test_insurer_ends_it_for_unpaid_premium(self):
        dun(ahead(-320), ahead(-300))
        reasons.insurer_cancel(self.pid, "payment_default", ahead(10), "tester")
        self.saw(("payment_default", "expiring", "cancelled_insurer"))
        store.record_payment(self.pid, store.policy_account(self.pid)["cure"]["amount"], ahead(0), "tester")
        self.saw(("payment_default_cure", "cancelled_insurer", "expiring"))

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


class ContractStartTests(ObservedCase, DeathCase):
    """Vertragsbeginn und Widerruf aus jedem Zustand. Der Antrag ist von heute, der Vertrag begann vor 340 Tagen."""
    def fresh(self, name, frequency="yearly", term=None):
        self.ada = self.pid = None
        person = dict(DEMO_CUSTOMER, first_name=name, last_name=name, street=name, email=name.lower() + "@example.invalid")
        risk = dict(RISK, postal_code=person["postal_code"])
        app = store.submit(risk, calculate_demo(risk), ahead(-340), customer=person, payment_frequency=frequency,
                           end=term and ahead(-340 + term))
        self.ada, self.pid, self.application = app["customer_id"], store.issue(app["id"])["policy_id"], app["id"]

    def revoke(self, start):
        self.assertEqual(store.revoke_application(self.application, "customer_request")["outcome"], "accepted")
        self.saw(("application_withdrawal", start, "revoked"))

    def test_every_payment_frequency_from_the_application(self):
        for name, frequency in (("Eins", "yearly"), ("Zwei", "quarterly"), ("Drei", "monthly")):
            self.fresh(name, frequency)
            self.saw(("contract_issue", "none", frequency), subject="payment_frequency")
        self.saw(("contract_issue", "none", "active"))
        self.revoke("active")

    def test_refund_with_and_without_a_known_account(self):
        for name, state in (("Eins", "account_missing"), ("Zwei", "ordered")):
            self.fresh(name)
            store.record_payment(self.pid, "10.00", ahead(0), "tester")
            if state == "ordered":
                store.grant_mandate(self.pid, name, IBAN, "tester")
            self.revoke("active")
            self.saw(("application_withdrawal", "none", state), subject="refund")

    def test_revocation_after_every_end(self):
        self.fresh("Eins")
        store.cancel(self.pid, ahead(20), reason="customer_request")
        self.revoke("cancelled_customer")
        self.fresh("Zwei")
        reasons.insurer_cancel(self.pid, "insurer_ordinary", str((TODAY - timedelta(days=340)).replace(
            year=(TODAY - timedelta(days=340)).year + 2)), "tester")
        self.revoke("cancelled_insurer")
        self.fresh("Drei")
        self.report()
        self.revoke("ended_death")
        self.fresh("Vier", term=365)
        formerly_rejected(self.pid)
        self.revoke("expiring")


class ExpiringContinuationTests(ObservedCase, DeathCase):
    begins_in, term_days = -340, 365

    def test_expiry_of_the_new_holder_ends_with_the_retraction(self):
        self.continue_with()
        formerly_rejected(self.pid)
        self.retract()
        self.saw(("policyholder_death_continuation", "active", "active"),
                 ("policyholder_death_retraction", "expiring", "active"))


class SpecialCancellationTests(ObservedCase, DeathCase):
    """Beitragserhöhung kurz vor dem Ende: Die Mitteilung kommt vor der Entscheidung, die Kündigung danach."""
    begins_in, term_days = -(365 - 40), 370

    def test_special_cancellation_of_an_expiring_contract(self):
        start, year = self.day(0), self.start.replace(year=self.start.year + 1)
        self.assertLess(str(year), self.term_end, start)
        adjustment = store.preview_adjustment("phv-demo", "demo-2", "5", ahead(0), "Höhere Schadenkosten", "anna")
        approve(adjustment["id"])
        notice, decision = str(year - timedelta(days=40)), str(date.fromisoformat(self.term_end) - timedelta(days=30))
        with self.at(notice):
            daily.run_adjustments(notice)
        with self.at(decision):
            formerly_rejected(self.pid)
            store.cancel_after_increase(self.pid)
        self.saw(("premium_adjustment", "active", "active"), ("special_cancellation", "expiring", "cancelled_customer"))


class CancelledContractTests(ObservedCase, PaymentCase, DeathCase):
    """Bereits gekündigte Verträge laufen bis zum Vertragsende weiter und lassen Änderungen zu."""
    begins_in = -200

    report, claim = DeathCase.report, PaymentCase.report

    def default(self):
        dun(ahead(-180), ahead(-160))

    def test_insurer_ends_a_contract_the_customer_cancelled(self):
        for reason, day in (("payment_default", ahead(10)), ("insurer_ordinary", str(self.start.replace(year=self.start.year + 1))),
                            ("insurer_after_claim", ahead(40))):
            with self.subTest(reason):
                self.default()
                claim = store.start_claim_review(self.claim()["id"], "anna") if reason == "insurer_after_claim" else None
                if claim:
                    self.assertIn("§ 38", claim["items"][0]["finding"]["reasons"][0])
                    self.decide(self.confirmed(claim))
                store.cancel(self.pid, ahead(400), reason="customer_request")
                reasons.insurer_cancel(self.pid, reason, day, "tester")
                self.saw((reason, "cancelled_customer", "cancelled_insurer"))
                store.withdraw_cancellation(self.pid)

    def test_customer_ends_it_after_a_claim(self):
        self.decide(store.start_claim_review(self.claim()["id"], "anna"))
        store.cancel_after_claim(self.pid, ahead(20))
        store.cancel_after_claim(self.pid, ahead(10))
        self.saw(("customer_after_claim", "active", "cancelled_customer"), ("customer_after_claim", "cancelled_customer", "cancelled_customer"))

    def test_changes_before_the_end(self):
        for code, end in (("cancelled_customer", lambda: store.cancel(self.pid, ahead(400), reason="customer_request")),
                          ("cancelled_insurer", lambda: (self.default(), reasons.insurer_cancel(self.pid, "payment_default", ahead(400), "tester")))):
            end()
            current = store.tariff_options(self.pid, ahead(0))
            option = next(o for o in current["options"] if o["version"] != current["version"])
            store.change_tariff(self.pid, option["version"], ahead(0), option["premium"], "tester")
            store.correct_birth_date(self.ada, "1980-01-01" if code == "cancelled_customer" else "1981-01-01", "Ausweis")
            store.change_policy(self.pid, {"children": 1 if code == "cancelled_customer" else 2}, ahead(1), "Geburt")
            store.change_customer(self.ada, {"street": code}, ahead(2), "Umzug")
            self.saw(*((event, code, code) for event in ("tariff_change", "birth_date_correction", "household_change", "address_change")))
            store.withdraw_cancellation(self.pid)
            self.saw(("cancellation_withdrawal", code, "active"))

    def test_premium_adjustment_before_the_end(self):
        year = self.start.replace(year=self.start.year + 1)
        for code, end in (("cancelled_customer", lambda: store.cancel(self.pid, ahead(500), reason="customer_request")),
                          ("cancelled_insurer", lambda: (self.default(), reasons.insurer_cancel(self.pid, "payment_default", ahead(500), "tester")))):
            with self.subTest(code):
                self.setUp()
                end()
                adjustment = store.preview_adjustment("phv-demo", "demo-2", "5", ahead(0), "Höhere Schadenkosten", "anna")
                approve(adjustment["id"])
                with self.at(str(year - timedelta(days=60))):
                    daily.run_adjustments(str(year - timedelta(days=60)))
                self.saw(("premium_adjustment", code, code))

    def test_death_replaces_the_insurers_cancellation(self):
        self.default()
        reasons.insurer_cancel(self.pid, "payment_default", ahead(10), "tester")
        self.report()
        self.retract()
        with self.at(ahead(30)):
            self.report(ahead(20))
        self.saw(("policyholder_death", "cancelled_insurer", "ended_death"), ("policyholder_death", "cancelled_insurer", "cancelled_insurer"),
                 ("policyholder_death_retraction", "ended_death", "cancelled_insurer"))

    def test_insurer_cancels_a_continued_contract(self):
        self.continue_with()
        reasons.insurer_cancel(self.pid, "insurer_ordinary", str(self.start.replace(year=self.start.year + 1)), "tester")
        self.retract()
        self.saw(("policyholder_death_retraction", "cancelled_insurer", "active"))

    def test_previous_holder_of_a_contract_ended_by_death(self):
        berta = self.change(ahead(0))
        self.report(ahead(0), berta)
        store.correct_birth_date(self.ada, "1980-01-01", "Ausweis")
        self.report()
        self.saw(("birth_date_correction", "ended_death", "ended_death"), ("policyholder_death", "ended_death", "ended_death"))

    def test_move_of_a_previous_holder_after_the_contract_ended_by_death(self):
        berta = self.change(ahead(0))
        store.change_customer(self.ada, {"street": "Neuer Weg"}, ahead(-10), "Umzug")
        self.report(ahead(0), berta)
        store.change_customer(self.ada, {"street": "Alter Weg"}, ahead(-5), "Berichtigung")
        self.saw(("address_change", "active", "active"), ("address_change", "ended_death", "ended_death"))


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

    def test_statements_notes_and_a_rejected_payment(self):
        def write(claim, state):
            store.supplement_claim(claim["id"], "Weitere Angabe", "anna")
            store.add_claim_note(claim["id"], "Rückruf vereinbart", "anna")
            self.saw(("claim_supplement", state, state), ("claim_note", state, state), subject="claim_item")
        claim = self.report()
        write(claim, "reported")
        claim = self.review(claim)
        write(claim, "in_review")
        claim = self.review(claim)
        claim = self.propose(self.decide(claim))
        self.reject(claim)
        self.saw(("claim_payment_rejection", "payable", "payable"), subject="claim_item")
        self.saw(("claim_payment_rejection", "pending", "rejected"), subject="claim_payment")
        write(claim, "payable")
        paid = self.paid(day=120)
        write(paid, "closed")
        write(self.redecide(self.review(paid)), "reclaim")

    def test_lawsuit_against_the_customer_keeps_every_state(self):
        def sue(claim, state):
            store.open_defence(claim["id"], "Gericht", f"Klage {state}", store.clock.today(), "Vera Beispielfrau", [1], "anna", reference=state)
            self.saw(("claim_defence", state, state), subject="claim_item")
        claim = self.report()
        sue(claim, "reported")
        claim = self.review(claim)
        sue(claim, "in_review")
        sue(self.decide(claim), "payable")
        paid = self.paid(day=120)
        sue(paid, "closed")
        sue(self.redecide(paid), "reclaim")
        self.saw(("claim_defence", "none", "running"), subject="proceeding")

    def test_advance_during_a_long_review(self):
        claim = self.confirmed(self.review(self.report()))
        with self.at(ahead(40)):
            claim = store.request_claim_advance(claim["id"], "anna")
            for amount in ("30", "45"):
                entry = {"position": 1, "assessment_id": claim["items"][0]["assessment_id"], "amount": amount}
                claim = reasons.answer_claim_advance(claim["id"], claim["advance"]["request"]["id"], "granted", "Belegt", "anna", [entry])
                claim = self.propose(claim)
                if amount == "30":
                    self.reject(claim)
                    claim = store.request_claim_advance(self.propose(claim)["id"], "anna")
            self.approve(claim)
        for code in ("claim_advance_request", "claim_advance_decision", "claim_payment_proposal", "claim_payment_rejection", "claim_payment_approval"):
            self.saw((code, "in_review", "in_review"), subject="claim_item")
        self.saw(("claim_advance_decision", "pending", "outdated"), subject="claim_payment")
        other = self.report(day=110)
        with self.at(ahead(40)):
            store.request_claim_advance(other["id"], "anna")
        self.saw(("claim_advance_request", "reported", "reported"), subject="claim_item")

    def test_confirmed_demand_decides_nothing_alone(self):
        claim = self.report()
        for state in ("reported", "in_review"):
            # Der Ablauf aus Dialog und Beleg steht in tests/test_kleine_schaeden.py, hier zählt nur der Zustand.
            with patch.object(small_claims, "offered", return_value=True), patch.object(demands, "check"), patch.object(demands, "record"), patch.object(small_claim_store, "examine"):
                store.confirm_claim_demand(claim["id"], {
                    "items": [{"position": 1, "assessment_id": claim["items"][0]["assessment_id"], "amount": "80", "invoice_number": "R-1", "issuer": "Glas GmbH", "attachment_id": "a"}],
                    "recipient": "customer", "course_confirmed": True, "liability": "accepted", "child": "no", "notice_version": demands.NOTICE_VERSION}, "ada", customer_id=self.ada)
            self.saw(("claim_demand", state, state), subject="claim_item")
            claim = self.review(claim) if state == "reported" else claim

    def test_waived_reclaims(self):
        """Nach einer verlorenen Klage verzichtet der Versicherer auf den nicht zugesprochenen Teil."""
        for name in ("lea", "max"):
            auth.create_user(name, "nur-ein-test-kennwort", ["internal", "legal"])
        for day, awarded, state in ((100, None, "closed"), (110, "10", "reclaim")):
            with self.at(self.day(150)):
                claim = self.redecide(self.paid(day=day))
            item = store.propose_recovery(self.pid, self.ada, "recovery", "Nicht gezahlt", [f"claim_item:{claim['items'][0]['id']}"], "anna", claim_id=claim["id"])
            store.approve_recovery(item["id"], "lea")
            day = store.clock.today()
            case = store.file_recovery(item["id"], "Amtsgericht", item["residence"], day, "lea")["proceedings"][-1]
            store.record_proceeding_result(case["id"], "partly_upheld" if awarded else "repelled", "Tenor", day, case["assignee"], amount=awarded)
            store.record_proceeding_effect(case["id"], "final", "Vermerk", day, case["assignee"])
            store.implement_proceeding(case["id"], "Verzicht", case["assignee"], amounts=awarded and {"1": awarded})
            self.saw(("claim_reclaim_waiver", "reclaim", state), subject="claim_item")

    def test_payment_from_proposal_to_approval(self):
        self.redecide(self.propose(self.decided()))
        self.saw(("claim_payment_proposal", "none", "pending"), ("claim_decision", "pending", "outdated"), subject="claim_payment")


if __name__ == "__main__":
    unittest.main()
