"""Übergreifende Vorgänge: Jeder Pfad des Katalogs entsteht im Ablauf, und kein Ablauf nimmt einen anderen Pfad."""
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, contextmanager, nullcontext, redirect_stdout
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from api_client import USERS, agree, request
from business_time import today
import legal_samples as samples
import opinion_samples
import portal_confirmation
import second_factor
import test_urteilsvorhersage
from demo_customers import DEMO_CUSTOMER
from dunning_case import as_later_premium, dun
from file_samples import pdf, png
from disclosure_case import record_notice
from holder_case import RISK, HolderCase
from mail_code import requested_code
from oversight_case import release
from state_observer import compare, snapshot
from test_schadendialog import VASE
from test_todesfall import IBAN
import reasons
from backend.modules.claims import analysis, consents, demands, small_claim_journal, small_claims
from backend.api import handlers
from backend.auth import __main__ as cli
from backend.auth import service as auth
from backend.database import applications as store
from backend.database import access_store, analysis_store, claim_analysis_store, conclusion_store, experiment_store, legal_store, market_store, oversight_store, report_store, small_claim_store, worklist_store, withdrawal_store
from backend.database import backups, clock, disclosure_store, governance_store, incident_store, it_store, privacy_record_store, product_approval_store, transfer_store
from backend.database import personnel_store
from backend.database import annuity_store, expert_store, health_store
from injury_case import STAFF, InjuryCase
from test_rueckgriff import RecourseCase
from backend.database import recourse_store
from backend.database.paths import contracts_path, data_dir
from backend.jobs import bank_sample, claim_analysis, daily, erasure, legal_agent, legal_decisions, legal_import, legal_opinions, legal_positions, legal_prediction, market_fetch, readings, rulesets
from backend.modules.billing import dunning
from backend.modules.product_approval import metrics as product_metrics
from backend.modules.customers import identity
from backend.modules.oversight import register, sampling
from backend.modules.oversight.register import BANK, CONCLUSION, DUNNING
from backend.modules.market import providers
from backend.modules.documents import channels, file_checks, mail
from backend.modules.law_compliance_reporting.legal.register import act
from backend.modules.law_compliance_reporting.reports import quarters
from backend.modules.products.coverage_features import FEATURES
from backend.modules.products.demo_tariff import DETAILED_DEMO_VERSION as NEW
from backend.modules.products.demo_tariff import calculate_demo
from backend.modules.products.line_events import PRIVATE_LIABILITY_EVENTS
from backend.processes import general_events
from backend.processes import opinions as opinion_texts
from backend.processes.policy_issuance import service as issuance
from model_server import LABEL, FakeModel, assign, data, measured, serve
from test_ki_benchmark import CLAUDE, providers as ai_providers
from test_modelle_pruefen import reply
from backend.database import cross_test_store, measurement_store
from backend.jobs import case_sets, cross_test, measurements
from backend.modules.ai.contract import ModelUnavailable

GENERAL = {event.code: event for event in general_events.EVENTS}
EVENTS = GENERAL | {event.code: event for event in PRIVATE_LIABILITY_EVENTS.events}
TODAY = today()
PASSWORD, OTHER = "nur-ein-test-kennwort", "anderes-test-kennwort"
CONTACT = {"first_name": "Carla", "last_name": "Kontakt", "street": "Briefweg", "house_number": "9", "postal_code": "50667", "city": "Köln"}
INPUTS = {"postal_code": "10115", "birth_date": "1990-05-01", "family": "Single", "children": 0}
# Mit einer Sperre ruhen offene Versandaufträge, siehe Hinweis am Gegenstand.
# Der Passwortwechsel prüft das alte Passwort mit einer Anmeldung, deren Sitzung sofort endet.
# Die erste Zahlung des Tages ruft die Sanktionsliste ab.
DERIVED = {("sanctions_list", "outdated", "current"), ("delivery", "pending", "held"), ("delivery", "held", "pending"), ("session", "none", "ended")}
from test_marktprodukte import BASIC, table


def ahead(days):
    return str(TODAY + timedelta(days=days))


def declared(code):
    return {(path["subject"], path["from"], path["to"]) for path in EVENTS[code].paths()}


class ProcessCase(HolderCase):
    codes = ()  # Vorgänge, deren Pfade ``every_path`` vollständig durchläuft

    @contextmanager
    def step(self, *codes, today=None):
        """Vergleicht alle Zustände davor und danach mit den Pfaden der Vorgänge."""
        before = snapshot(today or str(TODAY))
        yield
        self.record(codes, before, today)

    def record(self, codes, before, today=None):
        paths = set().union(*map(declared, codes))
        moved = set(compare(before, snapshot(today or str(TODAY))))
        if set(codes) <= set(GENERAL):
            self.assertLessEqual({m for m in moved if m[1] != m[2]} - DERIVED, paths, codes)
        for code in codes:
            self.seen.setdefault(code, set()).update(moved & declared(code))

    def saw(self, code, *paths):
        self.assertLessEqual(set(paths), self.seen.get(code, set()), code)

    def assert_complete(self, *elsewhere):
        for code in self.codes:
            with self.subTest(code):
                self.assertEqual(self.seen.get(code, set()), declared(code) - set(elsewhere))

    def setUp(self):
        self.seen = {}
        super().setUp()

    def person(self, name, **more):
        return dict(DEMO_CUSTOMER, first_name=name, last_name=name, street=name, email=name.lower() + "@example.invalid", **more)

    def apply_for(self, name, start=0, customer=None, **more):
        return store.submit(RISK, calculate_demo(RISK), ahead(start), customer=customer or self.person(name, **more))


class ApplicationProcessTests(ProcessCase):
    codes = ("premium_calculation", "offer_creation", "offer_acceptance", "application_information", "application_submission", "identity_resolution",
             "application_assignment", "application_rejection")

    def legacy(self, *names):
        """Altanträge aus der Zeit vor der Kundenzuordnung, vor der ersten Migration eingetragen."""
        contracts_path().unlink()
        with closing(sqlite3.connect(contracts_path())) as db, db:
            db.execute("CREATE TABLE applications (id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, "
                       "inputs TEXT NOT NULL, quote TEXT NOT NULL)")
            db.executemany("INSERT INTO applications VALUES (?, ?, ?, ?, ?)", [
                (name, store.clock.day_start(str(TODAY)), ahead(1), store.encode(RISK), store.encode(calculate_demo(RISK))) for name in names])

    def test_every_path(self):
        self.legacy("alt-1", "alt-2", "alt-3")
        with self.step("application_assignment"):
            store.assign_legacy("alt-1", DEMO_CUSTOMER)
        with self.step("contract_issue"):
            store.issue("alt-1")
        with self.step("application_assignment"):
            store.assign_legacy("alt-2", DEMO_CUSTOMER)
        with self.step("application_withdrawal"):
            store.revoke_application("alt-3", "customer_request")

        with self.step("premium_calculation"):
            handlers.demo_premium(SimpleNamespace(body=dict(INPUTS)))
        with self.step("offer_creation"):
            offer = issuance.offer({"inputs": INPUTS, "effective_at": ahead(5)}, "internal", "anna")
        berta = {key: value for key, value in self.person("Berta").items() if key != "postal_code"}
        with self.step("offer_acceptance", "application_submission"):
            with patch.object(store, "conclude", store.application_status):  # Der Abschluss folgt in ConclusionProcessTests.
                issuance.accept_offer(offer["id"], berta)

        wanted = {"inputs": INPUTS, "effective_at": ahead(5)}
        with self.step("application_information", "premium_calculation"):
            given = issuance.information(wanted, "public")
        with self.step("application_submission"), patch.object(store, "conclude", store.application_status):
            issuance.submit(dict(wanted, customer=self.person("Zoe"), consents=agree(given)), "public")

        with self.step("application_submission"):
            first = self.apply_for("Carla")
        second = self.apply_for("Carla")
        store.issue(first["id"])
        with self.step("application_rejection"), self.assertRaises(ValueError):
            store.issue(second["id"])
        with self.step("application_submission"):
            self.apply_for("Carla")

        similar = lambda city="Anderer Ort": self.apply_for("Carla", city=city)["id"]
        with self.step("application_submission"):
            waiting = similar()
        customer = first["customer_id"]
        with self.step("identity_resolution"):
            store.resolve_identity(waiting, customer, False)
        waiting = similar()
        with self.step("identity_resolution"):
            fresh = store.resolve_identity(waiting, None, True)
        self.assertEqual(fresh["status"], "accepted")
        with self.step("application_withdrawal"):
            store.revoke_application(waiting, "customer_request")
        waiting = similar("Dritter Ort")
        with self.step("application_withdrawal"):
            store.revoke_application(waiting, "customer_request")
        with self.step("application_withdrawal"):
            store.revoke_application(first["id"], "customer_request")
        late = self.apply_for("Dora", 40)["id"]
        store.advance(late)
        with self.step("application_withdrawal"):
            store.revoke_application(late, "customer_request")
        oversight_store.switch(CONCLUSION, "paused", "Test", "chefin", True, rulesets.current())
        with self.step("application_submission"):
            held = self.apply_for("Emil")["id"]
        with self.step("application_withdrawal"):
            store.revoke_application(held, "customer_request")
        self.assert_complete()
        self.assertLessEqual({p for p in declared("contract_issue") if p[0] in ("application", "invoice")}, self.seen["contract_issue"])
        self.assertLessEqual({p for p in declared("application_withdrawal") if p[0] == "application"}, self.seen["application_withdrawal"])


class ConclusionProcessTests(ProcessCase):
    codes = ("identity_match", "identity_proof_request", "identity_proof_result", "identity_proof_expiry", "start_confirmation_request",
             "start_confirmation", "start_confirmation_expiry", "inquiry_closure", "application_refusal")
    LATE = 15  # Tage bis nach Ablauf der Frist

    def drive(self, app, *expected, day=0):
        """Führt jeden Schritt einzeln aus und vergleicht ihn mit seinem Vorgang."""
        today, steps = ahead(day), []
        with self.at(today) if day else nullcontext():
            while True:
                before = snapshot(today)
                code = store.advance_once(app["id"])
                if code is None:
                    break
                self.record((code,), before, today)
                steps.append(code)
        self.assertEqual(steps, list(expected))

    def late(self, name, start=40, risk=RISK, **more):
        """Angenommener Antrag. Er hat keine Angabe zum Eingang, wie ein Antrag aus der Zeit vor der Regel."""
        return store.submit(risk, calculate_demo(RISK), ahead(start), customer=self.person(name, **more))

    def similar(self, name, city="Anderer Ort", start=40, risk=RISK, existing=True):
        return store.submit(risk, calculate_demo(RISK), ahead(start), customer=self.person(name, city=city), channel="public",
                            existing_customer=existing)

    def prove(self, code, app, customer, day=0):
        with self.at(ahead(day)) if day else nullcontext():
            start = store.application_status(app["id"])["effective_at"]
            with self.step(code, today=ahead(day)), patch.object(conclusion_store, "conclude", store.application_status):
                return store.confirm_by_account(app["id"], customer, start)

    def test_every_path(self):
        bad = dict(RISK, age=99)
        carla = self.late("Carla")["customer_id"]
        # Nachweis im Portal, einmal angenommen und einmal abgelehnt.
        for risk, after in ((RISK, ("contract_issue",)), (bad, ("application_refusal",))):
            app = self.similar("Carla", risk=risk)
            self.drive(app, "identity_proof_request")
            self.prove("identity_proof_result", app, carla)
            self.drive(app, *after)
        # Frist abgelaufen: neuer Kunde, abgelehnt oder angenommen.
        dora = self.late("Dora")["customer_id"]
        for risk, city, after in ((RISK, "Ort A", ("contract_issue",)), (bad, "Ort B", ("application_refusal",))):
            app = self.similar("Dora", city, risk=risk)
            self.drive(app, "identity_proof_request")
            self.drive(app, "identity_proof_expiry", *after, day=self.LATE)
        # Frühere Anschrift ohne Nachweis.
        store.change_customer(dora, {"city": "Neustadt"}, str(TODAY), "Umzug")
        app = self.late("Dora")
        self.drive(app, "identity_proof_request")
        self.drive(app, "identity_proof_expiry", "application_refusal", day=self.LATE)
        # Inzwischen eindeutig.
        ends = ("contract_issue",), ("application_refusal",)
        for name, risk, first, second in (("Emma", bad, ends[1], ends[0]), ("Frida", RISK, ends[0], ends[1])):
            self.late(name)
            app = self.similar(name)
            self.drive(app, "identity_proof_request")
            self.drive(self.similar(name, risk=risk, existing=False), "identity_proof_expiry", *first)
            self.drive(app, "identity_match", *second)
        # Beginn: bestätigt, abgelehnt und abgelaufen.
        gina = self.late("Gina")
        self.drive(gina, "start_confirmation_request")
        self.prove("start_confirmation", gina, gina["customer_id"])
        self.drive(gina, "contract_issue")
        hanna = self.late("Hanna")
        self.drive(hanna, "start_confirmation_request")
        other = store.submit(RISK, calculate_demo(RISK), ahead(40), customer=self.person("Hanna"), channel="public")
        self.drive(other, "contract_issue")
        self.prove("start_confirmation", hanna, hanna["customer_id"])
        self.drive(hanna)
        ida = self.late("Ida")
        self.drive(ida, "start_confirmation_request")
        self.drive(ida, "start_confirmation_expiry", "application_refusal", day=self.LATE)
        # Anfrage durch Mitarbeitende erledigt.
        app = self.similar("Carla", "Ort C")
        self.drive(app, "identity_proof_request")
        store.resolve_identity(app["id"], None, True)
        self.drive(app, "inquiry_closure", "contract_issue")
        self.assert_complete()


class OwnDataProcessTests(ProcessCase):
    """Zweiter Faktor und eigene Daten im Kundenportal."""
    begins_in = -100
    codes = ("portal_confirmation_request", "portal_confirmation", "birth_date_preview")

    def test_every_path(self):
        user = dict(USERS["customer"], customer_id=self.ada)
        for _ in range(2):
            with self.step("portal_confirmation_request"):
                portal_confirmation.requested_code(user=user)
        for _ in range(5):
            with self.step("portal_confirmation"):
                portal_confirmation.enter("falsch", user=user)
        code = portal_confirmation.requested_code(user=user)
        with self.step("portal_confirmation"):
            portal_confirmation.enter(code, user=user)
        with self.step("birth_date_preview"):
            store.preview_own_birth_date(self.ada, "1990-05-01", "ada")
        self.assert_complete()

    def test_open_cases_go_to_a_person(self):
        store.place_dunning_hold(self.pid, "Vermerk", "tester")
        for code, act in (("customer_disclosure", lambda: store.disclose_own_data(self.ada, "ada")), ("erasure_request", lambda: store.request_own_erasure(self.ada, "ada")),
                          ("processing_restriction", lambda: store.request_own_restriction(self.ada, "accuracy", "ada"))):
            with self.step(code):
                act()
            self.saw(code, ("conversation", "none", "waiting"))


class CustomerProcessTests(ProcessCase):
    begins_in = -12 * 365
    codes = ("customer_change", "customer_merge", "customer_merge_reversal", "customer_disclosure", "erasure_request",
             "processing_restriction", "processing_release", "erasure_hold_placement", "erasure_hold_release", "erasure_preview",
             "erasure_approval", "erasure_rejection")

    def old_customer(self, name):
        with self.at(str(self.start)):
            return store.submit(RISK, calculate_demo(RISK), str(self.start), customer=self.person(name))["customer_id"]

    def finish_contract(self):
        """Vertrag im ersten Jahr beenden und ausgleichen, damit die Aufbewahrungsfrist abgelaufen ist."""
        with self.at(self.day(140)):
            store.cancel(self.pid, self.day(200), reason="customer_request")
        with self.at(self.day(201)):
            store.record_payment(self.pid, store.policy_account(self.pid, self.day(201))["balance"], self.day(201), "tester")

    def test_every_path(self):
        berta, carla = self.old_customer("Berta"), self.old_customer("Carla")
        with self.step("customer_change"):
            store.change_customer(berta, {"city": "Neustadt"}, str(TODAY), "Umzug")
        with self.step("customer_merge"):
            merge = store.merge_customers(berta, self.ada, "Doppelt erfasst")
        with self.step("customer_merge_reversal"):
            store.reverse_merge(merge, "Irrtum")
        with self.step("customer_disclosure"):
            store.disclose(self.ada, "Anfrage", "tester")
        with self.step("erasure_request"):
            self.assertEqual(store.request_erasure(self.ada, "Anfrage", "tester")["outcome"], "rejected")
        self.finish_contract()
        with patch("backend.database.calculation_history.utc_now", return_value=f"{self.start}T00:00:00.000000+00:00"):
            handlers.demo_premium(SimpleNamespace(body=dict(INPUTS)))
        store.merge_customers(berta, self.ada, "Doppelt erfasst")
        with self.step("policyholder_death"):
            store.report_death(carla, ahead(-1), "Sterbeurkunde", CONTACT, "tester")
        with self.step("policyholder_death_retraction"):
            store.retract_death(carla, "Irrtum", "tester")
        store.report_death(carla, ahead(-1), "Sterbeurkunde", CONTACT, "tester")
        self.assertIn(("customer_record", "active", "deceased"), self.seen["policyholder_death"])
        self.assertIn(("customer_record", "deceased", "active"), self.seen["policyholder_death_retraction"])
        with self.step("processing_restriction"):
            store.place_measure(self.ada, "restriction", "Streit", "tester")
        with self.step("customer_disclosure"):
            store.disclose(self.ada, "Anfrage", "tester")
        with self.step("processing_release"):
            store.lift_measure(self.ada, "restriction", "Geklärt", "tester")
        for _ in range(2):
            with self.step("erasure_request"):
                store.request_erasure(self.ada, "Anfrage", "tester")
        store.lift_measure(self.ada, "restriction", "Zurückgezogen", "tester")
        with self.step("erasure_hold_placement"):
            store.place_measure(self.ada, "hold", "Rechtsstreit", "tester")
        with self.step("erasure_hold_release"):
            store.lift_measure(self.ada, "hold", "Beendet", "tester")

        for name in ("ada-1", "ada-2", "ada-3"):
            auth.create_user(name, PASSWORD, ["customer"], self.ada, must_change=name == "ada-2")
        auth.disable_user("ada-3")
        with self.step("erasure_preview"):
            erasure.preview("chefin")
        with self.step("erasure_preview"):
            run = erasure.preview("chefin")["run_id"]
        with self.step("erasure_rejection"):
            erasure.reject(run, "Später", "chefin")
        run = erasure.preview("chefin")["run_id"]
        with self.step("erasure_approval"):
            erasure.approve(run, "chefin")
        self.assert_complete(("delivery", "held", "closed"), ("delivery", "failed", "closed"), ("conversation", "none", "waiting"),
                             ("mail_address", "confirmed", "unconfirmed"), ("mail_address", "undeliverable", "unconfirmed"))

    def test_open_deliveries_end_with_the_erasure(self):
        def broken(*_):
            raise OSError("Verbindung getrennt")
        for state in ("held", "failed"):
            with self.subTest(state):
                self.setUp()
                self.finish_contract()
                if state == "held":
                    store.place_measure(self.ada, "restriction", "Streit", "tester")
                else:
                    with patch.dict(channels.SENDERS, {"post": broken}):
                        for offset in range(3):
                            daily.run_deliveries(ahead(offset))
                run = erasure.preview("chefin")["run_id"]
                with self.step("erasure_approval"):
                    erasure.approve(run, "chefin")
                self.saw("erasure_approval", ("delivery", state, "closed"))


class BillingProcessTests(ProcessCase):
    begins_in = 30
    codes = ("invoice_creation", "payment_receipt", "payment_payout", "payment_reversal", "dunning_notice", "dunning_hold_placement",
             "dunning_hold_release", "payment_deferral", "termination_proposal", "termination_proposal_rejection", "receipt_proof", "document_opening")

    def pay(self, amount=None):
        return store.record_payment(self.pid, amount or self.account()["balance"], str(TODAY), "tester")["id"]

    def due(self, days):
        return str(date.fromisoformat(self.account()["invoices"][-1]["due_date"]) + timedelta(days=days))

    def dun(self, *days):
        for day in map(self.due, days):
            with self.step("dunning_notice"):
                self.assertEqual((daily.run_dunning(day)["created"], daily.run_dunning(day)["failed"]), (1, 0))
            with self.step("receipt_proof", "document_delivery"):
                self.assertEqual(daily.run_deliveries(day)["failed"], 0)

    def open_letters(self):
        with self.step("document_opening"):
            documents = request(f"/api/customer/policies/{self.pid}/documents", None, dict(USERS["customer"], customer_id=self.ada)).json()["documents"]
        self.assertTrue(documents)

    def propose(self):
        with self.step("termination_proposal"):
            self.assertEqual(daily.run_proposals(self.due(40))["created"], 1)

    def test_every_path(self):
        as_later_premium(self)
        with self.step("dunning_hold_placement"):
            store.place_dunning_hold(self.pid, "Klärung", "tester")
        with self.step("dunning_hold_release"):
            store.release_dunning_hold(self.pid, "Geklärt", "tester")
        self.dun(1)
        day = self.due(2)
        until = str(date.fromisoformat(day) + timedelta(days=10))
        for granted in (True, False):  # Die Regel sagt nur einmal in zwölf Monaten zu, danach entscheidet eine Person.
            with self.at(day), self.step("payment_deferral", today=day):
                self.assertEqual(store.request_payment_deferral(self.pid, until, "ada", customer_id=self.ada)["granted"], granted)
            if granted:
                with self.at(day):
                    store.release_dunning_hold(self.pid, "Zurückgenommen", "tester")
        with self.step("payment_receipt"):
            self.pay("1.00")
        with self.step("payment_receipt"):
            payment = self.pay()
        with self.step("payment_reversal"):
            store.reverse_payment(self.pid, payment, "chargeback", str(TODAY), "tester", "Rücklastschrift")
        self.dun(1, 16)
        with self.step("payment_receipt"):
            payment = self.pay()
        store.reverse_payment(self.pid, payment, "chargeback", str(TODAY), "tester", "Rücklastschrift")
        with patch.object(channels, "send_with_proof", side_effect=OSError("Druckdienst")):
            self.dun(1, 16)
        self.open_letters()
        self.propose()
        with self.step("termination_proposal_rejection"):
            reasons.reject_proposal(self.pid, "Kunde zahlt", "tester")
        payment = self.pay()
        with self.step("payment_receipt"):
            self.pay("5.00")
        with self.step("payment_payout"):
            store.record_payout(self.pid, "5.00", str(TODAY), "tester", "Überzahlung")
        store.reverse_payment(self.pid, payment, "chargeback", str(TODAY), "tester", "Rücklastschrift")
        self.dun(1, 16)
        self.propose()
        with self.at(self.due(40)), self.step("payment_default"):
            reasons.insurer_cancel(self.pid, "payment_default", self.due(44), "tester")
        self.saw("payment_default", ("termination_proposal", "open", "approved"))
        with self.at(self.due(41)):
            store.withdraw_cancellation(self.pid)
        with self.step("invoice_creation"):
            self.assertEqual(daily.run(self.day(350))["created"], 1)
        self.assert_complete()


class WithdrawalProcessTests(ProcessCase):
    begins_in = -100
    codes = ("withdrawal_declaration", "withdrawal_supplement", "withdrawal_check", "refund_order", "refund_account", "refund_payout")

    def contract(self, name, paid=False, mandate=False):
        with self.at(ahead(-60)):
            app = self.apply_for(name, start=-60)
            policy = store.issue(app["id"])["policy_id"]
            daily.run_deliveries(ahead(-60))
        if mandate:
            store.grant_mandate(policy, name, IBAN, "tester")
        if paid:
            store.record_payment(policy, "10.00", str(TODAY), "tester", customer_id=app["customer_id"])
        return policy, app["customer_id"]

    def withdraw(self, name, number, failing=False):
        values = {"first_name": name, "last_name": name, "contract_number": number, "email": "test@example.invalid"}
        with patch.object(withdrawal_store, "_decide", side_effect=RuntimeError) if failing else nullcontext(), redirect_stdout(io.StringIO()):
            return store.declare_withdrawal(values)["reference"]

    def waiting(self, name):
        """Antrag ohne Vertrag. Sein Widerruf ist immer wirksam."""
        return self.apply_for(name, start=60)["id"]

    def test_every_path(self):
        late, _ = self.contract("Alt")
        ended = self.waiting("Weg")
        with self.step("withdrawal_declaration", "application_withdrawal"):
            self.withdraw("Weg", ended)
            self.withdraw("Alt", late)
            self.withdraw("Niemand", late)
        with self.step("withdrawal_declaration"):
            self.withdraw("Weg", ended)

        numbers = {"Neu": self.waiting("Neu"), "Alt": late, "Weg": ended, "Niemand": "falsch"}
        open_ones = {name: self.withdraw(name, "Tippfehler") for name in numbers}
        with self.step("withdrawal_supplement", "application_withdrawal"):
            for name, number in numbers.items():
                store.supplement_withdrawal(open_ones[name], {"first_name": name, "last_name": name, "contract_number": number})

        numbers["Neu"] = self.waiting("Neuer")
        with self.step("withdrawal_declaration"):
            for name, number in numbers.items():
                self.withdraw("Neuer" if name == "Neu" else name, number, failing=name != "Niemand")
        # Auch die Zuordnung kann scheitern, danach bleibt die Erklärung ohne Treffer.
        with patch.object(withdrawal_store, "_match", side_effect=RuntimeError), redirect_stdout(io.StringIO()):
            self.withdraw("Niemand", "falsch")
        with self.step("withdrawal_check", "application_withdrawal"):
            self.assertEqual(daily.run_refunds()["failed"], 0)

        later = [self.contract(name, mandate=mandate) for name, mandate in (("Eins", True), ("Zwei", False), ("Drei", True))]
        with self.at(ahead(-50)):
            for name, (policy, _) in zip(("Eins", "Zwei", "Drei"), later):
                self.withdraw(name, policy)
        with self.step("refund_order", "payment_receipt"):
            for policy, customer in later:
                store.record_payment(policy, "5.00", str(TODAY), "tester", customer_id=customer)
        with self.step("refund_account"):
            store.name_refund_account(later[1][0], later[1][1], "Zwei", IBAN, "zwei")
        store.record_payout(later[2][0], "5.00", str(TODAY), "tester", "Bar", customer_id=later[2][1])
        with self.step("refund_payout"):
            self.assertEqual(daily.run_refunds()["created"], 3)
        self.assert_complete()


class NonrenewalTests(ProcessCase):
    begins_in, term_days = -250, 365
    codes = ("nonrenewal_proposal",)

    def test_every_path(self):
        store.issue(self.apply_for("Ada", start=200, customer=DEMO_CUSTOMER)["id"])
        with self.step("nonrenewal_proposal"):
            self.assertEqual(daily.run_proposals(str(TODAY))["created"], 1)
        with self.step("insurer_ordinary"):
            reasons.insurer_cancel(self.pid, "insurer_ordinary", self.term_end, "tester")
        self.saw("insurer_ordinary", ("termination_proposal", "open", "approved"))
        self.assert_complete()


class RenewalInvoiceTests(ProcessCase):
    begins_in, term_days = -340, 365

    def test_renewal_creates_the_invoice(self):
        with self.step("contract_renewal"):
            self.assertEqual(daily.run_renewals(str(TODAY))["failed"], 0)
        self.saw("contract_renewal", ("invoice", "none", "open"))


class AdjustmentProcessTests(ProcessCase):
    begins_in = -270
    codes = ("adjustment_preview", "adjustment_approval", "adjustment_rejection")

    def test_every_path(self):
        for decide, code in ((lambda key: store.reject_adjustment(key, "Falscher Satz", "bernd"), "adjustment_rejection"),
                             (lambda key: store.approve_adjustment(key, "bernd"), "adjustment_approval")):
            with self.step("adjustment_preview"):
                key = store.preview_adjustment("phv-demo", "demo-2", "5", str(TODAY), "Höhere Schadenkosten", "anna")["id"]
            if code == "adjustment_approval":
                with self.step(code):
                    store.approve_adjustment(key, "anna")
            with self.step(code):
                decide(key)
        self.assert_complete()


class HeldApplicationProcessTests(ProcessCase):
    codes = ("application_assessment",)

    def test_every_path(self):
        oversight_store.switch(CONCLUSION, "paused", "Test", "chefin", True, rulesets.current())
        held = []
        # Neue Person, abgelehnter weiterer Vertrag von Ada und eine ähnliche Person
        for customer in (self.person("Berta"), DEMO_CUSTOMER, dict(DEMO_CUSTOMER, street="Neuer Weg")):
            with self.step("application_submission"):
                held.append(self.apply_for("", customer=customer)["id"])
        self.saw("application_submission", ("application", "none", "submitted"))
        self.assertEqual(self.rows("SELECT 1 FROM application_decisions WHERE application_id = ? AND outcome <> 'submitted'", held[0]), [])
        oversight_store.switch(CONCLUSION, "running", "Test", "chefin", True, rulesets.current())
        for application in held:
            with self.step("application_assessment"):
                self.assertEqual(conclusion_store.advance_once(application), "application_assessment")
        self.assert_complete()


class BankProcessTests(ProcessCase):
    begins_in = -40
    codes = ("bank_statement_import", "bank_entry_assignment", "bank_entry_resolution", "bank_entry_return", "bank_reconciliation", "bank_deviation_clearance",
             "sanctions_list_update", "sanctions_screening", "sanctions_hit_decision", "sanctions_report_submission")

    def load(self, *items, opening="0.00", day=None):
        items = [dict({"name": "Fremde Person", "iban": bank_sample.PAYERS[0], "purpose": "Danke"}, **item) for item in items]
        return store.import_statement(bank_sample.statement(items, day or str(TODAY), opening), "tester")

    def turn(self, state):
        oversight_store.switch(BANK, state, "Prüfung", "chefin", True, rulesets.current())

    def test_every_path(self):
        number = store.policy_account(self.pid)["invoices"][0]["number"]
        with self.step("bank_entry_assignment", "payment_receipt"):
            self.load({"amount": "5.00", "purpose": number}, {"amount": "6.00"})
        self.turn("paused")
        with self.step("bank_statement_import"):
            self.load({"amount": "7.00", "purpose": number}, {"amount": "8.00"}, {"amount": "9.00"})
        self.turn("running")
        with self.step("bank_entry_assignment", "payment_receipt"):
            self.assertEqual(daily.run_bank()["failed"], 0)
        first, second, third = (item["id"] for item in store.bank_overview()["waiting"])
        with self.step("bank_entry_resolution", "payment_receipt"):
            store.assign_entry(first, number, "Laut Zahler", "tester")
        with self.step("bank_entry_resolution"):
            store.explain_entry(second, "Spende", "tester")
        with self.step("bank_entry_return"):
            store.send_back(third, "Gehört niemandem", "tester")
        with self.at(ahead(1)):
            self.load({"amount": "-1.00"}, opening="500.00", day=ahead(1))
            with self.step("bank_reconciliation", today=ahead(1)):
                self.assertEqual(daily.run_bank(ahead(1))["failed"], 0)
            gap = store.bank_overview()["deviations"][0]
            with self.step("bank_deviation_clearance", today=ahead(1)):
                store.clear_deviation(gap["kind"], gap["subject"], "Auszug fehlt bei der Bank", "tester")
        self.apply_for("Listed", customer=dict(self.person("Listed"), first_name="Zarkon", last_name="Testowitsch"))
        with self.at(ahead(2)):
            with self.step("sanctions_list_update", "sanctions_screening", today=ahead(2)):
                self.assertEqual(daily.run_sanctions(ahead(2))["created"], 1)
            hit = store.bank_overview()["sanctions"]["hits"][0]["id"]
            for outcome in ("excluded", "confirmed", "excluded", "confirmed"):
                with self.step("sanctions_hit_decision", today=ahead(2)):
                    store.decide_hit(hit, outcome, "Geprüft", "legal")
            with self.step("sanctions_report_submission", today=ahead(2)):
                store.report_hit(hit, ahead(2), "legal")
        self.apply_for("Andere", customer=dict(self.person("Andere"), first_name="Ottokar", last_name="Beispielinski"))
        with self.at(ahead(3)):
            daily.run_sanctions(ahead(3))
            with self.step("sanctions_hit_decision", today=ahead(3)):
                store.decide_hit(store.bank_overview()["sanctions"]["hits"][0]["id"], "confirmed", "Geprüft", "legal")
        self.assert_complete()


class OversightProcessTests(ProcessCase):
    codes = ("automation_owner_assignment", "automation_pause", "automation_resume", "automation_rule_release", "automation_sample_draw",
             "automation_sample_review", "automation_report")

    def control(self, state):
        oversight_store.switch(DUNNING, state, "Test", "chefin", True, rulesets.current())

    def test_every_path(self):
        with patch.object(oversight_store.auth, "staff_names", lambda *_: ["anna", "bernd", "carla"]):
            for owner in ("anna", "bernd"):
                with self.step("automation_owner_assignment"):
                    oversight_store.assign_owner(DUNNING, owner, "carla", "chefin")
        for event, state in (("automation_pause", "paused"), ("automation_resume", "running"), ("automation_pause", "paused")):
            with self.step(event):
                self.control(state)
        with patch.object(dunning, "RULES", replace(dunning.RULES, version="dunning-neu")):
            with self.step("automation_resume"):
                self.control("running")
            with self.step("automation_rule_release"):
                oversight_store.release_rules(DUNNING, "dunning-neu", "Testreihe", "Keine Nachteile", "chefin", True, rulesets.current(), set())
        self.apply_for("Berta", customer=self.person("Berta"))
        with self.step("automation_sample_draw", "automation_report"), patch.object(sampling, "RULES", replace(sampling.RULES, percent=100)):
            self.assertEqual(oversight_store.supervise()[2], 0)
        samples_drawn = [row["id"] for row in self.rows("SELECT id FROM automation_samples")]
        for number, outcome in zip(samples_drawn, ("correct", "deviation"), strict=False):
            with self.step("automation_sample_review"):
                oversight_store.review_sample(number, outcome, "Frist falsch", "anna")
        self.assert_complete()


class ReportProcessTests(ProcessCase):
    codes = ("supervisory_report_draft", "supervisory_report_approval", "supervisory_report_return")
    begins_in = -200

    def test_every_path(self):
        code = quarters.of_day(str(self.start)).code

        def new_version():
            store.record_payment(self.pid, "10", self.day(3), "anna")
            with self.step("supervisory_report_draft"):
                return report_store.create(code, "anna")["id"]
        with self.step("supervisory_report_draft"):
            self.assertEqual(report_store.draft_due(), (1, 1, 0))
        first = report_store.create(code, "anna")["id"]
        second = new_version()
        for number, outcome in ((second, "returned"), (None, "approved"), (None, "approved")):
            number = number or new_version()
            with self.step("supervisory_report_approval" if outcome == "approved" else "supervisory_report_return"):
                report_store.decide(number, outcome, "Reserve klären", "chefin")
        self.assertLess(first, second)
        self.assert_complete()


class GovernanceProcessTests(ProcessCase):
    codes = ("board_resolution_proposal", "board_resolution_vote", "key_function_notice")

    def test_every_path(self):
        for name, roles in (("lena", ["internal", "management"]), ("max", ["internal", "management"]), ("ida", ["internal"])):
            auth.create_user(name, PASSWORD, roles)
        staffing = {"kind": "appointment", "function": "compliance", "person": "ida", "starts_on": str(TODAY), "content": "Zeugnisse liegen vor"}
        guideline = {"kind": "guideline", "title": "Risikostrategie", "content": "Nur Privatkunden"}
        for payload, last in ((staffing, "approved"), (guideline, "approved"), (guideline, "rejected")):
            with self.step("board_resolution_proposal"):
                number = governance_store.propose(payload, "ida")["id"]
            for name, outcome in (("lena", "approved"), ("max", last)):
                with self.step("board_resolution_vote"):
                    governance_store.vote(number, outcome, "Geprüft", name)
        with self.step("key_function_notice"):
            governance_store.notify(1, str(TODAY), None, "ida")
        self.assert_complete()


class IncidentProcessTests(ProcessCase):
    codes = ("incident_report", "incident_detection", "incident_assessment", "incident_measure", "incident_submission", "incident_customer_notice",
             "incident_notice_waiver", "incident_reminder", "incident_closure")

    def test_every_path(self):
        start = datetime.now(clock.BUSINESS_ZONE)
        now = start.strftime("%Y-%m-%dT%H:%M")
        with self.step("incident_report"):
            number = incident_store.report("Liste offen", "Ohne Anmeldung abrufbar", now, None, "anna")["id"]
        with closing(auth._open()) as db, db:
            db.executemany("INSERT INTO login_attempts VALUES (?, ?, 0)", [(f"name{index}", clock.utc_now()) for index in range(30)])
        with self.step("incident_detection"):
            self.assertEqual(incident_store.detect()[1], 1)
        stamp = lambda hours: (start + timedelta(hours=hours)).astimezone(UTC).isoformat(timespec="microseconds")
        for state, hours in (("reported", 9), ("assessed", 49)):
            with self.subTest(state), self.step("incident_measure"):
                incident_store.add_measure(number, "Gesperrt", "anna")
            with self.step("incident_reminder"):
                incident_store.remind(now=stamp(hours))
            for _ in range(2):
                with self.step("incident_assessment"):
                    incident_store.assess(number, [], False, "high", "Konten betroffen", "anna")
        with self.step("incident_submission"):
            incident_store.submit(number, "data_breach", now, "Vollständig", None, None, "anna")
        with self.step("incident_notice_waiver"):
            incident_store.waive_notice(number, "averted", "Zugang war schon gesperrt", "anna")
        with self.step("incident_customer_notice"):
            incident_store.notify_customers(number, "all", {"what": "Was", "consequences": "Folgen", "measures": "Maßnahmen", "advice": "Rat"}, "anna")
        with self.step("incident_closure"):
            incident_store.close(number, "Freigabe entfernt", "anna")
        self.assert_complete()


class ItOperationsProcessTests(ProcessCase):
    codes = ("backup_creation", "backup_test", "backup_expiry", "system_register_update", "provider_assessment")

    def test_every_path(self):
        def save():
            with self.step("backup_creation"):
                return backups.backup_dir() / it_store.back_up("cli")["folder"] / "automation.db.gz"

        def rehearse():
            with self.step("backup_test"):
                it_store.rehearse("cli")
        save()
        packed = save()
        rehearse()
        rehearse()
        whole = packed.read_bytes()
        packed.write_bytes(b"defekt")
        rehearse()
        rehearse()
        packed.write_bytes(whole)
        rehearse()
        packed = save()
        packed.write_bytes(b"defekt")
        rehearse()
        save()
        with self.step("backup_expiry"):
            self.assertEqual(it_store._expire(str(TODAY + timedelta(days=15)), None), 3)
        with self.step("system_register_update"):
            it_store.record_systems()
        for reason in ("Nur Programmcode", "Nur Programmcode und Tests"):
            with self.step("provider_assessment"):
                it_store.record_provider({"code": "github", "kind": "none", "important": False, "reason": reason}, "anna")
        self.assert_complete()


class PrivacyRecordProcessTests(ProcessCase):
    codes = ("privacy_record_save", "privacy_advice")

    def test_every_path(self):
        with self.step("privacy_record_save"):
            document = privacy_record_store.save({"subject": "register"}, "anna")
        with patch.object(privacy_record_store.governance, "holder", return_value="dora"), self.step("privacy_advice"):
            privacy_record_store.advise(document["id"], "Passt.", "dora")
        self.assert_complete()


class DisclosureProcessTests(ProcessCase):
    codes = ("disclosure_case_opening", "disclosure_answer", "disclosure_decision", "disclosure_dispatch", "disclosure_expiry")
    begins_in = -40
    risk = dict(RISK, birth_date="1991-05-05")

    def open(self, kind="risk_increase", **more):
        increase = kind == "risk_increase"
        with self.step("disclosure_case_opening"):
            return disclosure_store.open_case(self.pid, {
                "kind": kind, "cause": "external" if increase else None, "actual": {"children": 2}, "occurred_on": ahead(-10) if increase else None, "known_on": ahead(0),
                "evidence": "Brief", "deception": None, **more}, "anna")["id"]

    def answer(self, case, day=0):
        with self.at(ahead(day)), self.step("disclosure_answer", today=ahead(day)):
            disclosure_store.answer(case, "confirmed", "", "ada", customer_id=self.ada)

    def decide(self, case, measure, *more, day=0, fault="slight"):
        with self.at(ahead(day)), self.step("disclosure_decision", *more, today=ahead(day)):
            return disclosure_store.decide(case, fault, measure, "Geprüft", "anna")

    def test_every_path(self):
        self.open("false_statement")  # Ohne gesonderten Hinweis vor dem Antrag besteht kein Recht
        case = self.open()
        self.answer(case)
        self.answer(case)
        self.decide(case, "waive")
        record_notice(self.app)
        case = self.open("false_statement")
        self.answer(case)
        for _ in range(2):
            shown = self.decide(case, "adjust")
        self.answer(case)
        with self.step("disclosure_dispatch", "disclosure_adjustment"):
            disclosure_store.sign(case, shown["letter"]["sha256"], "anna")
        case = self.open("false_statement", actual={"children": 0, "family": "Couple"})
        self.answer(case)
        self.decide(case, "adjust")
        self.decide(case, "waive")
        for state in ("hearing", "decision", "signature"):
            case = self.open("false_statement", actual={"family": "Couple"}, known_on=ahead(0))
            if state != "hearing":
                self.answer(case)
            if state == "signature":
                self.decide(case, "adjust")
            self.expire(state)
        self.assert_complete()

    def expire(self, state):
        """Der Lauf sieht den Fall am Tag nach der Frist. Gezählt wird der Zustand, in dem er bis dahin stand."""
        before = snapshot(str(TODAY))
        with self.at(ahead(45)):
            daily.run_disclosures(ahead(45))
        self.record(("disclosure_expiry",), before)


class ProductApprovalProcessTests(ProcessCase):
    codes = ("product_dossier_save", "product_opinion", "product_sale_stop", "product_metrics")
    begins_in = -40

    def test_every_path(self):
        data = {"product": "phv-demo", "version": "demo-3", "channels": ["public"], "target_market": "Haushalte", "excluded": "Firmen", "basis": "Keine", "risks": "Keine", "tests": "Bestanden"}
        with self.step("product_dossier_save"):
            dossier = product_approval_store.save(data, "anna")
        with patch.object(product_approval_store.governance, "holder", return_value="vera"), self.step("product_opinion"):
            product_approval_store.give_opinion(dossier["id"], "suitable", "Passt.", "vera")
        with self.step("product_sale_stop"):
            product_approval_store.stop("phv-demo", "demo-3", "Prüfen", "max")
        with self.step("product_metrics"):
            product_approval_store.measure_due()
        later, strict = TODAY + timedelta(days=40), tuple(replace(limit, minimum=0, limit=-1.0) for limit in product_metrics.LIMITS if not limit.below)
        with self.at(str(later)), patch.object(product_metrics, "LIMITS", strict), self.step("product_metrics", today=str(later)):
            product_approval_store.measure_due()
        self.assert_complete()


class ModelAccessProcessTests(ProcessCase):
    codes = ("ai_switch_change", "ai_budget_change", "ai_path_release", "ai_path_revocation", "ai_assignment_change")

    def test_every_path(self):
        leader = {"username": "chefin", "roles": ["technical", "management"], "customer_id": None}
        for enabled in (True, False):
            with self.step("ai_switch_change"):
                handlers.set_ai_switch(handlers.Request([], {}, {"switch": "external", "enabled": enabled, "reason": "Test"}, leader))
        for limit in (30, 20):
            with self.step("ai_budget_change"):
                handlers.set_ai_budget(handlers.Request([], {}, {"limit": limit, "reason": "Test"}, leader))
        lawyer = {"username": "lena", "roles": ["internal", "legal"], "customer_id": None}

        def release(today, until):
            with patch.object(handlers.clock, "utc_now", lambda: f"{today}T10:00:00+00:00"), self.step("ai_path_release", today=today):
                handlers.release_ai_path(handlers.Request(["mistral"], {}, {"contract": "Vertrag", "retention": "Keine", "no_training": True, "valid_until": until, "reason": "Test"}, lawyer))

        def revoke(today):
            with patch.object(handlers.clock, "utc_now", lambda: f"{today}T10:00:00+00:00"), self.step("ai_path_revocation", today=today):
                handlers.revoke_ai_path(handlers.Request(["mistral"], {}, {"reason": "Test"}, lawyer))
        release("2026-12-31", "2027-01-05")
        release("2026-12-31", "2027-01-10")
        release("2027-01-11", "2027-01-20")
        revoke("2027-01-12")
        release("2027-01-12", "2027-01-20")
        with serve(FakeModel(assigned=False)):
            measured()
            for path, model in (("rented", LABEL), ("", ""), ("rented", LABEL)):
                with self.step("ai_assignment_change"):
                    handlers.assign_ai_model(handlers.Request([], {}, {"application": "legal-review", "path": path, "model": model, "reason": "Test"}, leader))
            measured("testmodell · Q8")
            with patch.dict("os.environ", {"KIV_MODEL_VERSION": "Q8"}), self.step("ai_assignment_change"):
                handlers.assign_ai_model(handlers.Request([], {}, {"application": "legal-review", "path": "rented", "model": "testmodell · Q8", "reason": "Test"}, leader))
        self.assert_complete()


class CrossTestProcessTests(ProcessCase):
    codes = ("cross_test_run", "cross_test_verdict", "cross_test_adoption")

    def test_every_path(self):
        def start():
            run = cross_test.create("review", [["rented", LABEL], [CLAUDE.provider, CLAUDE.label]], 50, "tina")
            cross_test.execute(run)
            return run
        answer = reply(wrong={3})
        with serve(FakeModel(answer)), ai_providers(answer):
            with self.step("cross_test_run"):
                start()
            with patch.object(cross_test.generated_cases, "question", side_effect=cross_test.ModelUnavailable("Ausfall")), self.step("cross_test_run"):
                other = start()
            with self.step("cross_test_run"):
                handlers.cross_test.execute(other)
        lawyer = lambda name: {"username": name, "roles": ["internal", "legal"], "customer_id": None}
        case = cross_test_store.review_cases("niemand")["cases"][0]["id"]
        for person, verdict in (("recht-a", "deviation"), ("recht-b", "fulfilled"), ("recht-c", "deviation")):
            with self.step("cross_test_verdict"):
                handlers.judge_cross_test_case(handlers.Request([str(case)], {}, {"verdict": verdict, "reason": "Test"}, lawyer(person)))
        for person in ("recht-a", "recht-b"):
            for item in cross_test_store.review_cases(person, limit=100)["cases"]:
                cross_test_store.add_verdict(item["id"], item["expected"], "Test", person, "2026-12-31T10:00:00+00:00", cross_test.generated_cases.answers)
        measured()
        for adopt in (True, False):
            with self.step("cross_test_adoption"):
                handlers.adopt_cross_test(handlers.Request(["1"], {}, {"adopt": adopt, "reason": "Test"}, lawyer("recht-a")))
        self.assert_complete()


class WorklistProcessTests(ProcessCase):
    codes = ("worklist_deputy_assignment", "worklist_reminder")

    def test_every_path(self):
        self.apply_for("Berta", customer=self.person("Berta"))
        store.start_conversation(self.rows("SELECT id FROM customers")[0]["id"], "general", "Frage", "Text", "berta", by_customer=True)
        with patch.object(worklist_store.auth, "staff_names", lambda *_: ["anna", "bernd"]):
            for deputy in ("anna", "bernd"):
                with self.step("worklist_deputy_assignment"):
                    worklist_store.assign_deputy("mailbox", deputy, "chefin")
        with self.step("worklist_reminder"):
            worklist_store.remind("2099-01-01")
        self.assert_complete()


class OperationProcessTests(ProcessCase):
    codes = ("document_delivery", "delivery_retry", "delivery_closure", "event_evaluation", "event_review_closure")

    def fail(self, first):
        def broken(*_):
            raise OSError("Verbindung getrennt")
        with patch.dict(channels.SENDERS, {"post": broken}):
            for offset in range(3):
                with self.step("document_delivery"):
                    self.assertEqual(daily.run_deliveries(ahead(first + offset))["failed"], 0)
        return store.list_deliveries()["deliveries"]

    def test_every_path(self):
        first, second = self.fail(0)
        with self.step("delivery_retry"):
            store.retry_delivery(first["id"], "Anschrift geprüft", "tester")
        with self.step("delivery_closure"):
            store.close_delivery(second["id"], "Übergeben", "tester")
        with self.step("document_delivery"):
            daily.run_deliveries(ahead(4))
        with self.step("event_evaluation"):
            self.assertEqual(daily.run_events()["failed"], 0)
        store.change_policy(self.pid, {"family": "Couple"}, ahead(200), "Heirat")
        store.cancel(self.pid, ahead(100), reason="customer_request")
        with self.step("event_evaluation"):
            self.assertEqual(daily.run_events()["failed"], 0)
        with self.step("event_review_closure"):
            store.close_review(store.list_reviews()["reviews"][0]["id"], "Geprüft", "tester")
        store.report_death(self.ada, str(TODAY), "Sterbeurkunde", CONTACT, "tester")
        held = [d for d in store.list_deliveries()["deliveries"] if d["state"] == "held"]
        with self.step("delivery_closure"):
            store.close_delivery(held[0]["id"], "Empfänger verstorben", "tester")
        self.assert_complete()


class OnlineDeathProcessTests(ProcessCase):
    codes = ("death_report_intake", "death_report_certificate", "death_report_dismissal", "death_report_confirmation")

    def send(self, name):
        with self.step("death_report_intake"):
            return store.report_death_online({"contract_number": self.pid, "last_name": name, "birth_date": "1990-01-01",
                                              "date_of_death": str(TODAY), "relation": "Tochter", "contact": CONTACT})["reference"]

    def test_every_path(self):
        first = self.send("Anders")
        with self.step("death_report_certificate"):
            store.attach_death_certificate(first, "urkunde.pdf", pdf())
        with self.step("death_report_dismissal"):
            store.dismiss_death_report(first, "Verwechslung", "tester")
        with closing(store.open_store()) as db, db:
            identity.adopt_birth_date(db, self.ada, "1990-01-01")
        self.send(DEMO_CUSTOMER["last_name"])
        with self.step("death_report_confirmation", "policyholder_death"):
            store.report_death(self.ada, str(TODAY), "Sterbeurkunde", CONTACT, "tester")
        self.assert_complete()


class TransferProcessTests(ProcessCase):
    codes = ("policy_transfer_invitation", "policy_transfer_consent", "policy_transfer_review_request", "policy_transfer_decision",
             "policy_transfer_withdrawal", "policy_transfer_expiry", "policy_transfer_execution")
    begins_in = -100

    def invite(self):
        with self.step("policy_transfer_invitation"):
            return store.invite_transfer(self.pid, self.ada, "ada")

    def applicant(self, name, born="1980-05-05"):
        return {"person": self.person(name, birth_date=born), "family": "Couple", "children": 1}

    def answer(self, invitation, payload):
        with self.step("policy_transfer_consent", "application_information"):
            shown = store.preview_transfer(self.pid, invitation["code"], payload)
            if shown.get("status") == "rejected":
                return shown
            return store.consent_transfer(self.pid, invitation["code"],
                                          {**payload, "information": shown["information"]["reference"], "accepted": True})

    def reject(self, invitation, name="Alt"):
        old = str(TODAY.replace(year=TODAY.year - 92, day=1))
        self.assertEqual(self.answer(invitation, self.applicant(name, old))["status"], "rejected")

    def known(self, name):
        """Eine Person, die es als Kunden schon gibt."""
        self.apply_for(name, customer=self.person(name, birth_date="1975-03-03"))
        return self.applicant(name, "1975-03-03")

    def decide(self, invitation, decision, **more):
        with self.step("policy_transfer_decision"):
            store.resolve_transfer(invitation["reference"], decision, "Geprüft", "staff", **more)

    def withdraw(self, invitation=None):
        with self.step("policy_transfer_withdrawal"):
            if invitation:
                store.revoke_transfer(self.pid, invitation["code"])
            else:
                store.withdraw_transfer(self.pid, self.ada, "ada")

    def run_on(self, days, *codes):
        with self.at(ahead(days)), self.step(*codes, today=ahead(days)):
            self.assertEqual(transfer_store.run(ahead(days))[2], 0)

    def test_every_path(self):
        twin = self.known("Otto")
        self.invite()
        self.withdraw()  # eingeladen
        invitation = self.invite()
        self.assertEqual(self.answer(invitation, self.applicant("Eins"))["status"], "consented")
        self.withdraw(invitation)  # zugestimmt
        invitation = self.invite()
        self.reject(invitation)
        self.reject(invitation, "Greis")
        self.withdraw(invitation)  # abgelehnt
        invitation = self.invite()
        self.assertEqual(self.answer(invitation, twin)["status"], "referred")
        self.withdraw()  # bei einer Person
        invitation = self.invite()
        self.assertEqual(self.answer(invitation, twin)["status"], "referred")
        self.decide(invitation, "reject")
        invitation = self.invite()
        self.reject(invitation)
        with self.step("policy_transfer_review_request"):
            store.review_transfer(self.pid, invitation["code"])
        self.decide(invitation, "accept", create_new=True)
        self.withdraw()
        invitation = self.invite()
        self.reject(invitation)
        self.assertEqual(self.answer(invitation, self.applicant("Zwei"))["status"], "consented")
        self.withdraw()
        invitation = self.invite()
        self.reject(invitation)
        self.assertEqual(self.answer(invitation, twin)["status"], "referred")
        self.withdraw()
        self.invite()
        self.run_on(15, "policy_transfer_expiry")
        invitation = self.invite()
        self.answer(invitation, self.applicant("Drei"))
        with patch.object(transfer_store, "_quote", lambda *_: {"premium": "0.00"}):
            self.run_on(15, "policy_transfer_execution")
        self.withdraw()
        invitation = self.invite()
        self.answer(invitation, self.applicant("Vier"))
        self.run_on(15, "policy_transfer_execution", "policyholder_change")
        self.assert_complete()


class ReissueProcessTests(ProcessCase):
    codes = ("event_document_reissue",)

    def test_every_path(self):
        with closing(store.open_store()) as db, db:
            db.execute("DELETE FROM document_deliveries")
            db.execute("DELETE FROM withdrawal_instructions")
            db.execute("DELETE FROM documents WHERE kind = 'policy'")
        with self.step("event_evaluation"):
            self.assertEqual(daily.run_events()["failed"], 0)
        with self.step("event_document_reissue"):
            self.assertEqual(daily.run_reviews()["created"], 1)
        self.assert_complete()


class AccountProcessTests(ProcessCase):
    codes = ("login", "logout", "password_change", "account_creation", "account_role_change", "account_disabling", "account_enabling",
             "password_reset", "personnel_import",
             "account_right_request", "account_right_grant", "second_factor_setup", "second_factor_check", "second_factor_reset_request", "second_factor_reset")

    def factor_paths(self):
        """Zweiter Faktor mit Wechsel der App und Zurücksetzen, allein und mit zweiter Person. ``chefin`` und ``zweite`` sind Admins."""
        def code(name):
            with closing(sqlite3.connect(auth.auth_path())) as db, db:  # Als wäre seit dem letzten Code Zeit vergangen
                db.execute("UPDATE second_factors SET last_step = 0 WHERE username = ?", (name,))
            return second_factor.current_code(second_factor.stored_secret(name))

        def enter(name, password):
            return auth.confirm_second_factor(auth.login(name, password), code(name))
        for name in ("drei", "vier"):
            auth.login(name, PASSWORD)
            token = auth.login(name, PASSWORD)
            secret = auth.begin_second_factor(token)["secret"]
            with self.step("second_factor_setup"):
                token = auth.confirm_second_factor(token, second_factor.current_code(secret))
            auth.login(name, PASSWORD)
            secret = auth.begin_second_factor(token, code(name))["secret"]
            with self.step("second_factor_setup"):  # Andere App
                auth.confirm_second_factor(token, second_factor.current_code(secret))
        auth.set_roles("vier", ["internal", "technical"])
        with self.step("second_factor_reset_request"):
            auth.reset_second_factor("vier", "chefin")
        token = auth.login("vier", PASSWORD)
        with self.step("second_factor_check"):
            token = auth.confirm_second_factor(token, code("vier"))
        secret = auth.begin_second_factor(token, code("vier"))["secret"]
        with self.step("second_factor_setup"):
            auth.confirm_second_factor(token, second_factor.current_code(secret))
        with self.step("second_factor_reset_request"):
            auth.reset_second_factor("vier", "chefin")
        auth.login("vier", PASSWORD)
        with self.step("second_factor_reset"):
            auth.reset_second_factor("vier", "zweite")
        token = enter("drei", PASSWORD)
        with self.step("password_change"):
            token = auth.change_password("drei", PASSWORD, OTHER, token)
        with self.step("logout"):
            auth.logout(token)
        enter("drei", OTHER)
        with self.step("password_reset"):
            auth.reset_password("drei", PASSWORD)
        enter("drei", PASSWORD)
        auth.login("drei", PASSWORD)
        with self.step("account_disabling"):
            auth.disable_user("drei")
        with self.step("second_factor_reset"):
            auth.reset_second_factor("drei")

    def test_every_path(self):
        with self.step("account_creation"), patch("sys.stdin", io.StringIO(PASSWORD + "\n")), patch("sys.stdout", io.StringIO()):
            cli.main(["create", "chefin", "--role", "admin", "--password-stdin"])
        for name in ("neu", "zwei"):
            with self.step("account_creation"):
                auth.create_user(name, PASSWORD, ["internal"], actor="chefin", must_change=True)
        with self.step("login"):
            auth.login("neu", PASSWORD)
        with self.step("password_change"):
            token = auth.change_password("neu", PASSWORD, OTHER)
        with self.step("password_change"):
            token = auth.change_password("neu", OTHER, PASSWORD)
        with self.step("logout"):
            auth.logout(token)
        auth.login("neu", PASSWORD)
        for name in ("neu", "zwei"):  # Mit eigenem Passwort und mit Startpasswort
            for action, code in ((lambda n: auth.set_roles(n, ["technical"]), "account_role_change"), (auth.disable_user, "account_disabling"),
                                 (lambda n: auth.set_roles(n, ["internal"]), "account_role_change"), (auth.enable_user, "account_enabling")):
                with self.step(code):
                    action(name)
        auth.login("neu", PASSWORD)
        for must_change, name in ((True, "neu"), (True, "neu"), (False, "neu"), (False, "neu")):
            with self.step("password_reset"):
                auth.reset_password(name, PASSWORD, must_change=must_change)
        auth.disable_user("neu")
        with self.step("password_reset"):
            auth.reset_password("neu", PASSWORD)
        auth.create_user("drei", PASSWORD, ["internal"])
        for name in ("zweite", "dritte"):
            with self.step("account_creation"):
                auth.create_user(name, PASSWORD, ["admin"], actor="chefin")
        with self.step("account_creation"):
            auth.create_user("vier", PASSWORD, ["technical"], actor="chefin", second_person=True)
        with self.step("account_right_grant"):
            auth.confirm_right("vier", "technical", "zweite")
        with self.step("account_right_request"):
            auth.confirm_right("vier", "technical", "chefin")
        with self.step("account_right_grant"):
            auth.confirm_right("vier", "technical", "zweite")
        with self.step("account_role_change"):
            auth.set_roles("vier", ["internal"], actor="chefin", second_person=True)
        with self.step("account_role_change"):
            auth.set_roles("vier", ["technical"], actor="chefin", second_person=True)
        with self.step("account_role_change"):
            auth.set_roles("vier", ["internal"], actor="chefin", second_person=True)
        with self.step("account_role_change"):
            auth.set_roles("vier", ["technical"])
        with self.step("account_role_change"):
            auth.set_roles("vier", ["internal"])
        with self.step("account_role_change"):
            auth.set_roles("drei", ["internal", "technical"], actor="chefin", second_person=True)
        with self.step("personnel_import"):
            personnel_store.import_file([{"staff_number": "P-1", "username": "nora", "starts_on": str(TODAY)}], "chefin")
        with self.step("personnel_import"):
            personnel_store.import_file([{"staff_number": "P-1", "username": "nora", "starts_on": str(TODAY), "left_on": str(TODAY)}], "chefin")
        self.factor_paths()
        auth.create_user("kundin", PASSWORD, ["customer"], self.ada)
        with self.step("login"):
            auth.login("kundin", PASSWORD)
        self.assert_complete()


class PortalAccessProcessTests(ProcessCase):
    codes = ("portal_invitation", "portal_code_request", "portal_activation", "portal_code_expiry", "portal_contract_link")
    BORN = "1990-05-01"

    def contract(self, name, start=1, **more):
        """Vertrag mit offener Einladung. Liefert Kunde, Vertrag und Auftrag."""
        risk = dict(RISK, birth_date=self.BORN)
        app = store.submit(risk, calculate_demo(risk), ahead(start), customer=self.person(name, birth_date=self.BORN, **more))
        if app["status"] == "identity_review":
            store.resolve_identity(app["id"], None, True)
        policy = store.issue(app["id"])["policy_id"]
        with closing(store.open_store()) as db:
            order, = db.execute("SELECT id FROM portal_invitation_orders WHERE policy_id = ?", (policy,)).fetchone()
        return store.application_status(app["id"])["customer_id"], policy, order

    def code(self, order):
        lines = (data_dir() / "postausgang" / f"{order}.txt").read_text().splitlines()
        return next(line for line in lines if line.startswith("Code: "))[6:]

    def newest(self):
        with closing(auth._open()) as db:
            return db.execute("SELECT order_id FROM portal_codes ORDER BY created_at DESC LIMIT 1").fetchone()[0]

    def lock(self, code, action, *before, day=0):
        """Fünf Fehlversuche. Nur der letzte ändert einen Zustand."""
        for _ in range(4):
            with self.assertRaises(ValueError):
                action(*before, "AAAA-BBBB-CCCC")
        with self.step(code, today=ahead(day)), self.assertRaises(ValueError):
            action(*before, "AAAA-BBBB-CCCC")

    def test_every_path(self):
        # Einladung, zweiter Vertrag ersetzt den Code.
        carla, first, order = self.contract("Carla")
        with self.step("portal_invitation"):
            access_store.send(order)
        store.cancel(first, ahead(300), reason="customer_request")
        _, policy, order = self.contract("Carla", 300)
        store.cancel(policy, ahead(600), reason="customer_request")
        with self.step("portal_invitation"):
            access_store.send(order)
        # Konto einrichten, Passwort vergessen, auch mit Startpasswort.
        with self.step("portal_activation"):
            store.activate(policy, self.code(order), "carla", PASSWORD)
        auth.login("carla", PASSWORD)
        for day, must_change in ((1, False), (2, True)):
            with self.at(ahead(day)):
                with self.step("portal_code_request", today=ahead(day)):
                    store.request_code(policy, "Carla")
                if must_change:
                    auth.reset_password("carla", PASSWORD)
                with self.step("portal_activation", today=ahead(day)):
                    store.activate(policy, self.code(self.newest()), "carla", PASSWORD)
        # Neuer Code ersetzt den alten, fünf Fehlversuche sperren ihn, ein anderer läuft ab.
        _, policy, order = self.contract("Dora")
        access_store.send(order)
        with self.at(ahead(1)):
            with self.step("portal_code_request", today=ahead(1)):
                store.request_code(policy, "Dora")
            self.lock("portal_activation", store.activate, policy, day=1)
        _, policy, order = self.contract("Emma")
        access_store.send(order)
        with self.at(ahead(31)), self.step("portal_code_expiry", today=ahead(31)):
            access_store.expire()
        # Weiteren Vertrag zuordnen.
        _, policy, order = self.contract("Carla", 700, city="Neustadt")
        access_store.send(order)
        with self.step("portal_contract_link"):
            store.link_contract(carla, policy, self.code(order))
        _, policy, order = self.contract("Frida")
        access_store.send(order)
        self.lock("portal_contract_link", store.link_contract, carla, policy)
        self.assert_complete()


class DisputeProcessTests(ProcessCase):
    codes = ("dispute_filing", "dispute_supplement", "dispute_withdrawal", "dispute_assignment", "dispute_supervision", "dispute_question",
             "dispute_interim_notice", "dispute_assessment", "dispute_decision", "invoice_waiver")

    def test_every_path(self):
        for name in ("anton", "bea"):
            auth.create_user(name, PASSWORD, ["internal"])
        file = lambda text: store.file_dispute(f"complaint:{self.pid}", text, "ada", customer_id=self.ada, by_customer=True)["id"]
        with self.step("dispute_filing"):
            item = file("Das stimmt nicht")
        with self.step("dispute_supplement"):
            store.supplement_dispute(item, "Beleg folgt", "ada", customer_id=self.ada)
        with self.step("dispute_assignment"):
            store.assign_dispute(item, "bea", "anton")
        with self.step("dispute_supervision"), self.at(ahead(20)):
            daily.run_disputes(ahead(20))
        with self.step("dispute_withdrawal"):
            store.withdraw_dispute(item, "ada", customer_id=self.ada)
        with self.step("dispute_filing"):
            item = file("Neue Tatsachen")
        details = lambda: store.dispute_details(item)

        def assess():
            points = {point["code"]: {"result": "met", "evidence": "Akte"} for point in details()["checklist"]}
            store.assess_dispute(item, {"points": points, "summary": "Kurz", "prospects": "open", "amount": None, "recommendation": "rejected"}, details()["assignee"])
        ask = lambda: store.question_dispute(item, "Wann?", details()["assignee"])
        # Beide offenen Zustände mit den Vorgängen, die sie nicht verlassen.
        for waiting in (False, True):
            if waiting:
                for _ in range(2):
                    with self.step("dispute_question"):
                        ask()
            with self.step("dispute_assessment"):
                assess()
            with self.step("dispute_interim_notice"):
                store.extend_dispute(item, ahead(40 if waiting else 30), "Gutachten fehlt", details()["assignee"])
            with self.step("dispute_assignment"):
                store.assign_dispute(item, next(name for name in ("anton", "bea") if name != details()["assignee"]), "anton")
        with self.step("dispute_supervision"), self.at(ahead(50)):
            daily.run_disputes(ahead(50))
        with self.step("dispute_supplement"):
            store.supplement_dispute(item, "Gestern", "ada", customer_id=self.ada)
        ask()
        with self.step("dispute_withdrawal"):
            store.withdraw_dispute(item, "ada", customer_id=self.ada)
        for number in range(8):
            auth.create_user(f"person{number}", PASSWORD, ["internal"])
        for waiting in (False, True):
            for outcome in ("granted", "partly_granted", "rejected", "settled"):
                with self.step("dispute_filing"):
                    item = file(f"{outcome} {waiting}")
                if waiting:
                    ask()
                assess()
                agreed = {"agreed_on": str(TODAY), "agreed_channel": "phone"} if outcome == "settled" else {}
                with self.step("dispute_decision"):
                    store.decide_dispute(item, outcome, "Grund", details()["assignee"], **agreed)
        with self.step("dispute_filing"):
            file("Nach dem Vergleich")
        # Verzicht auf einen Teil und auf den Rest des Beitrags.
        invoice = next(item["id"] for item in store.disputable_decisions(self.ada)["decisions"] if item["id"].startswith("invoice:"))
        for amount in ("5", None):
            item = store.file_dispute(invoice, "Zu hoch", "ada", customer_id=self.ada, by_customer=True)["id"]
            assess()
            values = details()["remedies"][0]["values"]["invoices"][0]
            with self.step("dispute_decision", "invoice_waiver"):
                store.decide_dispute(item, "partly_granted", "Kulanz", details()["assignee"],
                                     remedy={"kind": "waiver", "invoice_id": values["id"], "amount": amount or values["amount"]})
        self.assert_complete(*DUNNED)


class ProceedingProcessTests(ProcessCase):
    codes = ("proceeding_opening", "proceeding_note", "proceeding_assignment", "proceeding_result", "proceeding_effect", "proceeding_implementation", "proceeding_appeal",
             "proceeding_cost", "deadline_entry", "deadline_confirmation", "deadline_completion", "deadline_cancellation", "proceeding_supervision")

    def setUp(self):
        super().setUp()
        for name in ("anton", "bea"):
            auth.create_user(name, PASSWORD, ["internal", "legal"])
        self.dispute = store.file_dispute(f"complaint:{self.pid}", "Falsch", "ada", customer_id=self.ada, by_customer=True)["id"]
        self.day = str(TODAY)

    def all(self):
        return store.dispute_details(self.dispute)["proceedings"]

    def now(self, key):
        return next(item for item in self.all() if item["id"] == key)

    def open(self, kind="lawsuit"):
        with self.step("proceeding_opening"):
            return store.open_proceeding(self.dispute, kind, "Stelle", "Gegenstand", self.day, "anton", str(len(self.all())))["proceedings"][-1]["id"]

    def result(self, key, outcome):
        with self.step("proceeding_result"):
            store.record_proceeding_result(key, outcome, "Tenor", self.day, self.now(key)["assignee"])

    def effect(self, key, basis):
        with self.step("proceeding_effect"):
            store.record_proceeding_effect(key, basis, "Vermerk", self.day, self.now(key)["assignee"])

    def implement(self, key):
        with self.step("proceeding_implementation"):
            store.implement_proceeding(key, "Berichtigt", self.now(key)["assignee"])

    def appeal(self, key):
        with self.step("proceeding_appeal"):
            store.appeal_proceeding(key, "insurer", "Obergericht", "Aufhebung", self.day, self.now(key)["assignee"], str(len(self.all())))

    def unchanged(self, key):
        """Vorgänge, die den Zustand nicht verlassen."""
        with self.step("proceeding_note"):
            store.note_proceeding(key, "statement", "Schriftsatz", self.day, "anton")
        with self.step("proceeding_assignment"):
            store.assign_proceeding(key, next(name for name in ("anton", "bea") if name != self.now(key)["assignee"]), "anton")
        self.cost(key)

    def cost(self, key):
        with self.step("proceeding_cost"):
            store.record_proceeding_cost(key, "court", str(1 + len(self.now(key)["costs"])), self.day, "Rechnung", "anton")

    def test_every_path(self):
        first = self.open()
        self.unchanged(first)
        for outcome in ("rejected", "granted"):
            self.result(first, outcome)
        self.unchanged(first)
        for basis in ("provisional", "final"):
            self.effect(first, basis)
        self.unchanged(first)
        self.implement(first)
        self.cost(first)
        second = self.open()
        self.result(second, "granted")
        self.effect(second, "provisional")
        self.implement(second)
        self.unchanged(second)
        self.effect(second, "final")
        for steps in ((), ("effect",), ("effect", "implement")):
            key = self.open()
            self.result(key, "granted")
            if "effect" in steps:
                self.effect(key, "provisional")
            if "implement" in steps:
                self.implement(key)
            self.appeal(key)
        key = self.open()
        for outcome in ("granted", "withdrawn"):
            self.result(key, outcome)
        self.result(self.open(), "dismissed")
        self.result(self.open("supervision"), "objection")
        key = self.open("arbitration")
        self.result(key, "partly_granted")
        self.effect(key, "declined")
        self.deadlines(self.open())
        # Siehe RecoveryProcessTests und RecourseProcessTests.
        self.assert_complete(("recovery", "filed", "completed"), ("recourse", "demanded", "settled"), ("recourse", "disputed", "settled"))

    def deadlines(self, key):
        def enter(label, confirmed=True):
            with self.step("deadline_entry"):
                store.enter_deadline(key, label, ahead(5), "Verfügung", "anton")
            found = next(entry["id"] for entry in self.now(key)["deadlines"] if entry["label"] == label)
            if confirmed:
                with self.step("deadline_confirmation"):
                    store.confirm_deadline(found, ahead(5), "bea")
            return found
        for confirmed in (True, False):
            wrong = enter(f"Falsch {confirmed}", confirmed)
            with self.step("deadline_cancellation"):
                store.cancel_deadline(wrong, "Zahlendreher", "anton")
        done = enter("Erledigt")
        with self.step("deadline_completion"):
            store.complete_deadline(done, "Beleg", self.day, "anton")
        missed, _ = enter("Bestätigt"), enter("Offen", False)
        for offset in (0, 6):
            with self.step("proceeding_supervision"), self.at(ahead(offset)):
                self.assertEqual(daily.run_disputes(ahead(offset))["failed"], 0)
        with self.step("deadline_completion"), self.at(ahead(6)):
            store.complete_deadline(missed, "Wiedereinsetzung", ahead(6), "anton")


# Verzicht auf eine gemahnte Rechnung, siehe RecoveryProcessTests.
DUNNED = {("dunning_case", stage, "ended") for stage in ("first_notice", "second_notice")}


class RecoveryProcessTests(ProcessCase):
    codes = ("recovery_proposal", "recovery_approval", "recovery_rejection", "recovery_withdrawal", "recovery_lapse", "recovery_filing")
    begins_in = -200

    def setUp(self):
        super().setUp()
        for name in ("anton", "bea"):
            auth.create_user(name, PASSWORD, ["internal", "legal"])
        self.assertEqual(dun(self.day(20), self.day(40)), [1, 1])
        self.today = str(TODAY)

    def propose(self, route="recovery", approve=True, items=None, previous=None):
        keys = items or [item["key"] for item in store.list_recoveries()["receivables"][0]["items"]]
        with self.step("recovery_proposal"):
            item = store.propose_recovery(self.pid, self.ada, route, "Nicht gezahlt", keys, "anna", previous_id=previous)
        if approve:
            with self.step("recovery_approval"):
                store.approve_recovery(item["id"], "anton")
        return item

    def file(self, item):
        order = item["route"] == "payment_order"
        with self.step("recovery_filing"):
            return store.file_recovery(item["id"], "Gericht", item["residence"], self.today, "anton", venue="Amtsgericht" if order else None)["proceedings"][-1]["id"]

    def result(self, key, outcome):
        with self.step("proceeding_result"):
            store.record_proceeding_result(key, outcome, "Tenor", self.today, "anton")

    def test_every_path(self):
        item = self.propose(approve=False)
        with self.step("recovery_rejection"):
            store.reject_recovery(item["id"], "Nein", "anton")
        for approve in (False, True):
            item = self.propose(approve=approve)
            with self.step("recovery_withdrawal"):
                store.withdraw_recovery(item["id"], "Doch nicht", "anna")
        self.result(self.file(self.propose()), "withdrawn")
        order = self.propose("payment_order")
        key = self.file(order)
        self.result(key, "objected")
        suit = self.file(self.propose(items=[part["key"] for part in order["items"]], previous=key))
        self.result(suit, "repelled")
        with self.step("proceeding_effect"):
            store.record_proceeding_effect(suit, "final", "Vermerk", self.today, "anton")
        with self.step("proceeding_implementation", "invoice_waiver"):
            store.implement_proceeding(suit, "Verzicht", "anton")
        for code in ("proceeding_result", "proceeding_implementation"):
            self.saw(code, ("recovery", "filed", "completed"))
        self.saw("invoice_waiver", ("dunning_case", "second_notice", "ended"))
        self.lapses()
        self.assert_complete()

    def lapses(self):
        for approve in (False, True):
            with self.at(self.start):
                app = self.apply_for(f"Zoe{approve}", self.begins_in)
                self.ada, self.pid = app["customer_id"], store.issue(app["id"])["policy_id"]
            dun(self.day(20), self.day(40))
            self.propose(approve=approve)
            store.record_payment(self.pid, str(self.premium), self.today, "anna")
            with self.step("recovery_lapse"):
                self.assertEqual(daily.run_disputes(self.today)["failed"], 0)

    def test_a_waiver_ends_a_case_after_the_first_notice(self):
        with self.at(self.start):
            app = self.apply_for("Zoe", self.begins_in)
            customer = app["customer_id"]
            store.issue(app["id"])
        dun(self.day(20))
        invoice = next(item["id"] for item in store.disputable_decisions(customer)["decisions"] if item["id"].startswith("invoice:"))
        item = store.file_dispute(invoice, "Zu hoch", "zoe", customer_id=customer, by_customer=True)
        found = store.dispute_details(item["id"])
        points = {point["code"]: {"result": "met", "evidence": "Akte"} for point in found["checklist"]}
        store.assess_dispute(item["id"], {"points": points, "summary": "Kurz", "prospects": "open", "amount": None, "recommendation": "rejected"}, found["assignee"])
        values = found["remedies"][0]["values"]["invoices"][0]
        with self.step("dispute_decision", "invoice_waiver"):
            store.decide_dispute(item["id"], "granted", "Kulanz", found["assignee"], remedy={"kind": "waiver", "invoice_id": values["id"], "amount": values["amount"]})
        self.saw("invoice_waiver", ("dunning_case", "first_notice", "ended"))

    def test_a_final_title_completes_the_matter(self):
        key = self.file(self.propose("payment_order"))
        self.result(key, "upheld")
        with self.step("proceeding_effect"):
            store.record_proceeding_effect(key, "final", "Vermerk", self.today, "anton")
        self.saw("proceeding_effect", ("recovery", "filed", "completed"))


class MailboxProcessTests(ProcessCase):
    codes = ("customer_message", "insurer_message", "conversation_reading", "conversation_note", "conversation_assignment", "conversation_closure",
             "conversation_supervision", "file_upload", "file_check")

    def test_every_path(self):
        auth.create_user("ada", PASSWORD, ["customer"], self.ada)
        for name in ("anton", "bea"):
            auth.create_user(name, PASSWORD, ["internal"])
        write = lambda text: store.send_message(item, text, "ada", customer_id=self.ada)
        answer = lambda text: store.send_message(item, text, "bea")
        close = lambda: store.close_conversation(item, "Telefonisch geklärt", "bea")
        upload = lambda number, data=png: store.attach_to_conversation(item, "datei", data(str(number).encode()), "ada", customer_id=self.ada)
        with self.step("customer_message"):
            item = store.start_conversation(self.ada, "general", "Frage", "Text", "ada", by_customer=True)["id"]
        with self.step("insurer_message"):
            store.start_conversation(self.ada, "general", "Hinweis", "Text", "bea")
        # Jeder Zustand mit den Vorgängen, die ihn nicht ändern.
        for state, enter in (("waiting", None), ("replied", lambda: answer("Antwort")), ("closed", close)):
            if enter:
                with self.step("insurer_message" if state == "replied" else "conversation_closure"):
                    enter()
            with self.step("conversation_reading"):
                store.read_conversation(item, "ada", self.ada)
            with self.step("conversation_note"):
                store.note_conversation(item, "Notiz", "bea")
            with self.step("conversation_assignment"):
                store.assign_conversation(item, "anton" if state == "replied" else "bea", "bea")
        with self.step("customer_message"):
            write("Wieder offen")
        with self.step("customer_message"):
            write("Noch etwas")
        with self.step("conversation_closure"):
            close()
        with self.step("insurer_message"):
            answer("Nachtrag")
        with self.step("insurer_message"):
            answer("Zweiter Nachtrag")
        with self.step("customer_message"):
            write("Danke")
        with self.step("conversation_supervision"), self.at(ahead(9)):
            daily.run_mailbox(ahead(9))
        # Dateien: sofort geprüft, beanstandet oder erst im Tageslauf geprüft.
        with self.step("file_upload"):
            upload(1)
        answer("Danke für die Datei")
        with self.step("file_upload"):
            upload(2, lambda text: pdf(b"/Launch" + b" " + text))
        close()
        with patch.object(file_checks, "check", side_effect=OSError), redirect_stdout(io.StringIO()):
            with self.step("file_upload"):
                upload(3)
            upload(4, lambda text: pdf(b"/Launch" + b" " + text))
        with self.step("file_check"):
            daily.run_mailbox()
        self.assert_complete()


class MailHintProcessTests(ProcessCase):
    codes = ("mail_preference_change", "mail_notice", "mail_code_request", "mail_confirmation", "mail_return")

    def test_every_path(self):
        auth.create_user("ada", PASSWORD, ["customer"], self.ada)
        for value in (False, True):
            with self.step("mail_preference_change"):
                store.change_mail_settings(self.ada, value, "ada")
        with self.step("mail_code_request"):
            requested_code(self.ada)
        with self.step("mail_confirmation"):
            self.assertFalse(store.confirm_mail_address(self.ada, "falsch", "ada")["confirmed"])
        with self.step("mail_return"):
            store.record_mail_return(self.newest("mail_codes"), "bea")
        with self.step("mail_code_request"):
            code = requested_code(self.ada)
        with self.step("mail_confirmation"):
            self.assertFalse(store.confirm_mail_address(self.ada, "falsch", "ada")["confirmed"])
        with self.step("mail_confirmation"):
            store.confirm_mail_address(self.ada, code, "ada")
        with self.step("customer_change"):
            store.change_customer(self.ada, {"email": "neu@example.invalid"}, str(TODAY), "Neue Adresse")
        code = requested_code(self.ada)
        with self.step("mail_confirmation"):
            store.confirm_mail_address(self.ada, code, "ada")
        daily.run_deliveries()
        with self.step("mail_return"):
            store.record_mail_return(self.newest("mail_notices"), "bea")
        with self.step("customer_change"):
            store.change_customer(self.ada, {"email": "noch.neuer@example.invalid"}, str(TODAY), "Neue Adresse")
        store.start_conversation(self.ada, "general", "Hinweis", "Text", "bea")

        def broken(*_):
            raise OSError("Verbindung getrennt")
        with self.step("mail_notice"), patch.dict(mail.SENDERS, {"mail": broken}):
            daily.run_mail_hints()
        with self.step("mail_notice"):
            daily.run_mail_hints(ahead(1))
        self.assert_complete()
        self.saw("customer_change", ("mail_address", "confirmed", "unconfirmed"), ("mail_address", "undeliverable", "unconfirmed"))

    def newest(self, table):
        return self.rows(f"SELECT id FROM {table} WHERE outcome = 'sent' ORDER BY recorded_at DESC LIMIT 1")[0]["id"]


class InstantDecisionProcessTests(ProcessCase):
    codes = ("instant_decision_change",)

    def test_every_path(self):
        for granted in (True, False):
            with self.step("instant_decision_change"):
                store.change_instant_decision(self.ada, granted, "ada", consents.CURRENT)
        self.assert_complete()


class ReasonCatalogTests(ProcessCase):
    codes = ("decision_reason_proposal", "decision_reason_release", "decision_reason_rejection", "decision_reason_retirement", "reason_gap_dismissal")
    VALUES = {"code": "claim-late-notice", "event_code": "claim_decision", "outcome": "rejected", "title": "Zu spät", "text": "Zu spät gemeldet.",
              "provisions": "§ 104 VVG", "condition": "Die Meldung kam spät"}

    def gap(self, day=0):
        """Eine Entscheidung mit Freitext hinterlässt eine offene Lücke."""
        claim = store.report_claim(self.pid, {"occurred_on": ahead(day), "description": "Vase", "location": None,
                                              "items": [{"damage_kind": "property_damage", "description": "Vase"}]}, "tester")
        store.start_claim_review(claim["id"], "tester")
        reasons.decide_claim(claim["id"], [{"position": 1, "assessment_id": claim["items"][0]["assessment_id"], "outcome": "rejected", "reason": "Eigener Text"}], "tester")
        return store.reason_overview()["gaps"][-1]["id"]

    def test_every_path(self):
        with self.step("decision_reason_proposal"):
            first = store.propose_reason(self.VALUES, "tester")["id"]
        with self.step("decision_reason_release"):
            store.release_reason(first, "legal")
        gap = self.gap()
        with self.step("decision_reason_proposal"):
            second = store.propose_reason(self.VALUES | {"title": "Verspätet"}, "tester", gap)["id"]
        with self.step("decision_reason_release"):
            store.release_reason(second, "legal")
        with self.step("decision_reason_retirement"):
            store.retire_reason(second, "Überholt", "legal")
        third = store.propose_reason(self.VALUES, "tester")["id"]
        with self.step("decision_reason_rejection"):
            store.reject_reason(third, "Nein", "legal")
        gap = self.gap(-1)
        with self.step("reason_gap_dismissal"):
            store.dismiss_reason_gap(gap, "Einzelfall", "tester")
        self.assert_complete()


class LegalSourceTests(ProcessCase):
    codes = ("legal_source_update", "legal_decision_withdrawal", "legal_fetch_rate_change")

    def test_all_paths(self):
        web, item = samples.Web(), act("vvg")
        with patch.object(legal_import, "fetch", web):
            for text in ("Alt.", "Neu."):
                web.german(item, samples.german(("§ 1", "Zweck", f"<P>{text}</P>")))
                with self.step("legal_source_update"):
                    self.assertEqual(legal_import.import_act(item), ["new"])
            web.pages.clear()
            before = snapshot(str(TODAY))
            self.assertEqual(legal_import.import_act(item), ["failed"])
            self.assertEqual(snapshot(str(TODAY)), before)
        courts = samples.Courts()
        courts.federal["KORE1"] = samples.judgment()
        with patch.object(legal_decisions, "fetch", courts), patch.object(legal_decisions, "PACES", {"ris": 10 ** 6}):
            for event, deleted in (("legal_source_update", []), ("legal_decision_withdrawal", ["KORE1"]), ("legal_source_update", [])):
                courts.deleted = deleted
                with self.step(event):
                    self.assertEqual(legal_decisions.import_decisions("ris").result, "complete")
        with patch.object(legal_positions, "fetch", samples.Supervisors()), self.step("legal_source_update"):
            self.assertEqual(legal_positions.import_positions("bafin").result, "complete")
        with self.step("legal_fetch_rate_change"):
            self.assertEqual(legal_store.record_rates({"eiopa": 2}, "lena", "2026-01-02T10:00:00+00:00"), ["eiopa"])
        self.assert_complete(("legal_interpretation", "released", "recheck"), ("compliance_finding", "released", "recheck"),
                             ("legal_opinion", "released", "recheck"))  # siehe InterpretationTests, ReviewTests und OpinionTests


class PositionClassificationTests(ProcessCase):
    codes = ("position_classification", "position_classification_release")

    def test_all_paths(self):
        with patch.object(legal_positions, "fetch", samples.Supervisors()):
            legal_positions.import_positions("bafin")
        body = {"version_id": 1, "adoption": "open", "relation": "specifies", "stance": "watch", "reasoning": "Betrifft uns noch nicht.", "scopes": {}}
        for event in ("position_classification", "position_classification", "position_classification_release", "position_classification"):
            with self.step(event):
                if event == "position_classification":
                    number = handlers.classify_position(handlers.Request(["bafin-rs-09-25-va"], {}, body, {"username": "anna"}))["id"]
                else:
                    handlers.release_classification(handlers.Request(["bafin-rs-09-25-va", str(number)], {}, {}, {"username": "bernd", "roles": ["internal", "legal"]}))
        self.assert_complete()


class InterpretationTests(ProcessCase):
    codes = ("legal_interpretation_proposal", "legal_interpretation_release", "legal_interpretation_rejection")

    def propose(self, replaces=None):
        evidence = {"source": "decision", "id": "KORE1", "place": "2", "quote": "Nach § 28 Abs. 2 VVG ist er frei.", "direction": "supports"}
        body = {"statement": "Der Versicherer ist frei.", "reasoning": "Folgt aus dem Urteil.", "evidence": [evidence], "replaces": replaces}
        with self.step("legal_interpretation_proposal"):
            return handlers.propose_interpretation(handlers.Request(["vvg", "p28"], {}, body, {"username": "anna"}))["id"]

    def decide(self, action, number):
        user = {"username": "bernd", "roles": ["internal", "legal"]}
        shown = handlers.legal_provision_interpretations(handlers.Request(["vvg", "p28"], {}, None, user))["interpretations"]
        reasons = next(item["reasons"] for thread in shown for item in thread["versions"] if item["id"] == number)
        body = {"reasons": reasons} if action == "release" else {"reason": "Die Aussage ist zu weit."}
        with self.step("legal_interpretation_release" if action == "release" else "legal_interpretation_rejection"):
            getattr(handlers, f"{action}_interpretation")(handlers.Request([str(number)], {}, body, user))

    def test_all_paths(self):
        web, courts = samples.Web(), samples.Courts()
        courts.federal["KORE1"] = samples.judgment()

        def update(event="legal_source_update"):
            with self.step(event):
                self.assertEqual(legal_decisions.import_decisions("ris").result, "complete")

        def arrive(number):
            courts.federal[number], courts.changed = samples.judgment(number, file=number), [number]
            update()

        web.german(act("vvg"), samples.german(("§ 28", "Obliegenheit", "<P>Text.</P>")))
        with patch.object(legal_import, "fetch", web), patch.object(legal_decisions, "fetch", courts), patch.object(legal_decisions, "PACES", {"ris": 10 ** 6}):
            legal_import.import_act(act("vvg"))
            update()
            self.decide("reject", self.propose())
            self.propose(first := self.propose())
            first += 1
            self.decide("release", first)
            second = self.propose(first)
            self.decide("release", second)
            arrive("KORE2")
            self.decide("release", second)
            arrive("KORE3")
            third = self.propose(second)
            self.decide("release", third)
            self.decide("reject", third)
            fourth, fifth = self.propose(), self.propose()
            self.decide("release", fourth)
            self.decide("release", fifth)
            arrive("KORE4")
            self.decide("reject", fourth)
            self.decide("release", fifth)
            courts.deleted = ["KORE1"]
            update("legal_decision_withdrawal")
        self.assert_complete(("compliance_finding", "released", "recheck"), ("compliance_finding", "recheck", "released"))  # siehe ReviewTests
        for event in ("legal_source_update", "legal_decision_withdrawal"):
            self.saw(event, ("legal_interpretation", "released", "recheck"))


class ReviewTests(ProcessCase):
    codes = ("process_draft", "compliance_review", "compliance_finding_proposal", "compliance_approval", "compliance_rejection")
    USER = {"username": "bernd", "roles": ["internal", "legal"]}

    def call(self, name, params, body):
        with self.step(*({"save_process_draft": "process_draft", "create_review": "compliance_review", "propose_finding": "compliance_finding_proposal", "release_finding": "compliance_approval",
                          "reject_finding": "compliance_rejection", "propose_interpretation": "legal_interpretation_proposal", "release_interpretation": "legal_interpretation_release",
                          "reject_interpretation": "legal_interpretation_rejection"}[name],)):
            return getattr(handlers, name)(handlers.Request([str(item) for item in params], {}, body, self.USER))["id"]

    def draft(self, replaces=None, data=""):
        return self.call("save_process_draft", [], {"title": "Beratung per Chat", "purpose": "Fragen beantworten.", "flow": "Frage erfassen und beantworten.", "decisions": "", "data": data, "replaces": replaces})

    def order(self):
        return self.call("create_review", [], {"kind": "draft", "code": "entwurf-1", "question": "Ist das zulässig?", "provisions": "§ 28 VVG", "on_date": str(TODAY)})

    def find(self, review, *interpretations, replaces=None):
        return self.call("propose_finding", [review], {"point": "", "result": "fulfilled", "statement": "Der Ablauf ist zulässig.", "reasoning": "Folgt aus der Vorschrift.", "uncertainty": "",
                                                       "to_clarify": "", "provisions": [{"act": "vvg", "key": "p28", "quote": "Text der Vorschrift."}],
                                                       "interpretations": list(interpretations), "replaces": replaces})

    def approve(self, review, number):
        shown = handlers.legal_review(handlers.Request([str(review)], {}, None, self.USER))["findings"]
        self.call("release_finding", [number], {"reasons": next(item["reasons"] for thread in shown for item in thread["versions"] if item["id"] == number)})

    def interpret(self, replaces=None):
        evidence = {"source": "decision", "id": "KORE1", "place": "2", "quote": "Nach § 28 Abs. 2 VVG ist er frei.", "direction": "supports"}
        return self.call("propose_interpretation", ["vvg", "p28"], {"statement": "Der Versicherer ist frei.", "reasoning": "Folgt aus dem Urteil.", "evidence": [evidence], "replaces": replaces})

    def confirm(self, number):
        shown = handlers.legal_provision_interpretations(handlers.Request(["vvg", "p28"], {}, None, self.USER))["interpretations"]
        self.call("release_interpretation", [number], {"reasons": next(item["reasons"] for thread in shown for item in thread["versions"] if item["id"] == number)})

    def test_all_paths(self):
        web, courts, reason = samples.Web(), samples.Courts(), {"reason": "Die Aussage ist zu weit."}
        courts.federal["KORE1"] = samples.judgment()
        web.german(act("vvg"), samples.german(("§ 28", "Obliegenheit", "<P>Text der Vorschrift.</P>")))

        def update(event="legal_source_update"):
            with self.step(event):
                self.assertEqual(legal_decisions.import_decisions("ris").result, "complete")

        def arrive(number):
            courts.federal[number], courts.changed = samples.judgment(number, file=number), [number]
            update()

        with patch.object(legal_import, "fetch", web), patch.object(legal_decisions, "fetch", courts), patch.object(legal_decisions, "PACES", {"ris": 10 ** 6}):
            legal_import.import_act(act("vvg"))
            update()
            draft = self.draft()
            review = self.order()
            self.call("reject_finding", [self.find(review)], reason)
            first = self.find(review)
            second = self.find(review, replaces=first)
            self.approve(review, second)
            third = self.find(review, replaces=second)
            self.approve(review, third)
            arrive("KORE2")
            self.approve(review, third)
            arrive("KORE3")
            fourth = self.find(review, replaces=third)
            self.approve(review, fourth)
            self.call("reject_finding", [fourth], reason)
            # Der Befund folgt seiner Interpretation.
            proposal = self.interpret()
            self.approve(review, self.find(review, proposal))
            released = self.interpret(proposal)
            self.confirm(released)
            self.approve(review, self.find(review, released))
            arrive("KORE4")
            self.confirm(released)
            newer = self.interpret(released)
            self.approve(review, self.find(review, newer))
            self.confirm(newer)
            self.approve(review, self.find(review, newer))
            self.call("reject_interpretation", [newer], reason)
            last = self.interpret()
            self.confirm(last)
            self.approve(review, self.find(review, last))
            courts.deleted = ["KORE1"]
            update("legal_decision_withdrawal")
            number = self.find(review)
            self.approve(review, number)
            self.draft(draft, "Vertragsnummer")
            self.call("reject_finding", [number], reason)
        self.assert_complete()
        affected, restored = ("compliance_finding", "released", "recheck"), ("compliance_finding", "recheck", "released")
        for event in ("legal_source_update", "legal_decision_withdrawal", "legal_interpretation_proposal", "legal_interpretation_rejection"):
            self.saw(event, affected)
        self.saw("legal_interpretation_release", affected, restored)


class OpinionTests(ProcessCase):
    codes = ("legal_opinion_proposal", "legal_opinion_release", "legal_opinion_rejection")
    USER = {"username": "bernd", "roles": ["internal", "legal"]}

    def decide(self, action, number):
        shown = handlers.legal_opinion(handlers.Request(["G1"], {}, None, self.USER))["versions"]
        body = {"reasons": next(item["reasons"] for item in shown if item["id"] == number)} if action == "release" else {"reason": "Die Herleitung ist zu kurz."}
        with self.step(f"legal_opinion_{'release' if action == 'release' else 'rejection'}"):
            getattr(handlers, f"{action}_opinion")(handlers.Request([str(number)], {}, body, self.USER))

    def test_all_paths(self):
        web, courts = samples.Web(), samples.Courts()
        courts.federal["KORE1"] = samples.judgment()
        web.german(act("vvg"), samples.german(("§ 28", "Obliegenheit", "<P>Text der Vorschrift.</P>")))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        written = []

        def propose():
            written.append(f"Fassung {len(written) + 1} des Sachverhalts.")
            opinion_samples.write(Path(temp.name), "G1", sources=(opinion_samples.VVG, opinion_samples.DECISION), facts=written[-1])
            with self.step("legal_opinion_proposal"):
                self.assertEqual(legal_opinions.take_over(), (["G1"], {}))
            return len(written)

        def update(event="legal_source_update"):
            with self.step(event):
                self.assertEqual(legal_decisions.import_decisions("ris").result, "complete")

        def arrive(number):
            courts.federal[number], courts.changed = samples.judgment(number, file=number), [number]
            update()

        with patch.object(legal_import, "fetch", web), patch.object(legal_decisions, "fetch", courts), patch.object(legal_decisions, "PACES", {"ris": 10 ** 6}), \
                patch.object(opinion_texts, "TEXTS", Path(temp.name)):
            legal_import.import_act(act("vvg"))
            update()
            self.decide("reject", propose())
            propose()
            first = propose()
            self.decide("release", first)
            second = propose()
            self.decide("release", second)
            arrive("KORE2")
            self.decide("release", second)
            arrive("KORE3")
            third = propose()
            self.decide("release", third)
            self.decide("reject", third)
            fourth = propose()
            self.decide("release", fourth)
            arrive("KORE4")
            self.decide("reject", fourth)
            self.decide("release", propose())
            courts.deleted = ["KORE1"]
            update("legal_decision_withdrawal")
        self.assert_complete()
        for event in ("legal_source_update", "legal_decision_withdrawal"):
            self.saw(event, ("legal_opinion", "released", "recheck"))


class AgentTests(ProcessCase):
    codes = ("agent_order", "agent_run", "model_check", "ai_model_release", "ai_model_revocation", "prediction_set_creation", "model_prediction")
    USER = {"username": "bernd", "roles": ["internal", "legal"]}

    def test_all_paths(self):
        web, courts = samples.Web(), samples.Courts()
        courts.federal["KORE1"] = samples.judgment()
        web.german(act("vvg"), samples.german(("§ 28", "Obliegenheit", "<P>Text der Vorschrift.</P>")))
        good = {"reasoning": "Folgt aus der Vorschrift.", "provisions": [{"provision": "V1", "quote": "Text der Vorschrift."}], "interpretations": [], "result": "fulfilled",
                "statement": "Der Ablauf ist zulässig.", "uncertainty": "", "to_clarify": ""}
        model = FakeModel(lambda body: good)

        def order(name, *params):
            with self.step("agent_order"):
                getattr(handlers, name)(handlers.Request([str(item) for item in params], {}, {}, self.USER))

        def work(result):
            with self.step("agent_run"):
                self.assertEqual(legal_agent.run_pending(), [result])

        def measure(passed, application="legal-review"):
            with self.step("model_check"), patch.object(measurements.measurement, "judge", lambda rows: (passed, {})):
                measurements.measure(application, legal_agent.own_server.configured(), actor="tina")

        def fail_to_measure():
            model.status = 503
            with self.step("model_check"), self.assertRaises(ModelUnavailable):
                measurements.measure("legal-review", legal_agent.own_server.configured(), actor="tina")
            model.status = 200

        def decide(outcome, application="legal-review", label=LABEL):
            number = max(item["id"] for item in measurement_store.measurements(application, case_sets.basis(application)) if item["model"] == label)
            with self.step("ai_model_release", "ai_model_revocation"):
                handlers.decide_ai_release(handlers.Request([], {}, {"application": application, "path": "rented", "model": label, "outcome": outcome, "measurement": number, "reason": "Test"}, self.USER))
        with (patch.object(legal_import, "fetch", web), patch.object(legal_decisions, "fetch", courts), patch.object(legal_decisions, "PACES", {"ris": 10 ** 6}), serve(model),
              patch.object(legal_agent, "wake", lambda: None)):
            legal_import.import_act(act("vvg"))
            legal_decisions.import_decisions("ris")
            fail_to_measure()
            measure(False)
            fail_to_measure()
            measure(True)
            decide("released")
            decide("revoked")
            decide("released")
            measure(False)
            measure(True)
            decide("released")
            measure(True, "legal-interpretation")
            decide("released", "legal-interpretation")
            handlers.save_process_draft(handlers.Request([], {}, {"title": "Beratung per Chat", "purpose": "Fragen beantworten.", "flow": "Fragen beantworten.", "decisions": "", "data": "",
                                                                  "replaces": None}, self.USER))
            review = handlers.create_review(handlers.Request([], {}, {"kind": "draft", "code": "entwurf-1", "question": "Ist das zulässig?", "provisions": "§ 28 VVG",
                                                                      "on_date": str(TODAY)}, self.USER))["id"]
            order("order_agent_review", review)
            work("complete")
            with patch.dict("os.environ", {"KIV_MODEL_VERSION": "Q8"}):
                assign(model="testmodell · Q8")
                measure(True)
                decide("released", label="testmodell · Q8")
                order("order_agent_review", review)
                work("complete")
            assign()
            quote = "Nach § 28 Abs. 2 VVG ist er frei."
            model.reply = lambda body: {"interpretations": [{"reasoning": "Folgt aus dem Urteil.", "statement": "Der Versicherer ist frei.", "evidence": [
                {"source": next(item["nummer"] for item in data(body)["quellen"] if quote in item["text"]), "direction": "supports", "quote": quote}]}]}
            order("order_agent_interpretation", "vvg", "p28")
            work("complete")
            model.reply = lambda body: {}
            order("order_agent_interpretation", "vvg", "p28")
            work("partial")
            model.status = 503
            order("order_agent_interpretation", "vvg", "p28")
            for _ in range(5):
                work("interrupted")
            model.status = 200
            test_urteilsvorhersage.stock()

            def predict(reply, better=None, **settings):
                model.reply = reply
                rated = patch.object(legal_prediction.prediction, "verdict", lambda figures: better) if better is not None else nullcontext()
                with self.step("model_prediction"), rated, patch("builtins.print"), patch.dict("os.environ", settings):
                    legal_prediction.main([])
            with self.step("prediction_set_creation"), patch("builtins.print"):
                legal_prediction.main(["--cases", "3"])
            answer = test_urteilsvorhersage.guess()
            for better in (True, False):
                predict(answer, better)
                model.status = 503
                predict(answer)
                model.status = 200
                predict(answer, better)
        self.assert_complete()


class ExperimentTests(ProcessCase):
    codes = ("element_catalogue_release", "experiment_registration", "experiment_approval", "experiment_start", "experiment_shutdown", "experiment_end", "experiment_evaluation",
             "experiment_kind_approval", "experiment_kind_revocation", "experiment_assignment", "experience_observation", "experiment_objection", "experiment_data_deletion")
    WANTED = {"title": "Test", "hypothesis": "Test", "element": "portal.mailbox.new_form", "primary_metric": "interaction", "secondary_metrics": [],
              "usual_share": 10, "relevant_share": 50, "days": 30, "stop_rule": "Keine"}

    def approved(self, **changes):
        with self.step("experiment_registration"):
            number = experiment_store.add({**self.WANTED, **changes}, "anna")
        for actor, legal in (("anna", False), ("berta", True)):
            with self.step("experiment_approval"):
                experiment_store.approve(number, {"reason": "ok", **({"assessment": "Test"} if legal else {})}, actor, legal)
        return number

    def test_all_paths(self):
        with self.step("element_catalogue_release"):
            experiment_store.release_elements("berta")
        number = self.approved()
        with self.step("experiment_shutdown"):
            experiment_store.shut_down(number, "Test", "anna")
        first, second = self.approved(), self.approved(element="portal.dispute.file_button")
        for number in (first, second):
            with self.step("experiment_start"):
                experiment_store.start(number, "Test", "anna")
        for objected in (True, False):
            with self.step("experiment_objection"):
                experiment_store.object_to(self.ada, objected, "ada")
        with self.at(ahead(1)):
            third = self.approved()
            with self.step("experiment_shutdown"):
                experiment_store.shut_down(first, "Test", "anna")
            with self.step("experiment_start"):
                experiment_store.start(third, "Test", "anna")
            for _ in range(2):
                with self.step("experiment_assignment"):
                    variant = experiment_store.variants_for(self.ada)["portal.mailbox.new_form"]
            with self.step("experience_observation"):
                experiment_store.observe(self.ada, {"visit": "a" * 32, "events": [{"element": "portal.mailbox.new_form", "variant": variant, "kind": "view"}]})
            with self.step("experiment_objection"):
                experiment_store.object_to(self.ada, True, "ada")
            experiment_store.object_to(self.ada, False, "ada")
            fourth = self.approved(element="portal.dispute.file_button")
            experiment_store.shut_down(second, "Test", "anna")
            experiment_store.start(fourth, "Test", "anna")
            experiment_store.variants_for(self.ada)
        with self.at(ahead(40)):
            with self.step("experiment_end", today=ahead(40)):
                daily.run_experiments(ahead(40))
            for number in (first, third):
                with self.step("experiment_evaluation", today=ahead(40)):
                    experiment_store.evaluate(number, "anna")
        with self.at(ahead(420)), self.step("experiment_data_deletion", today=ahead(420)):
            daily.run_experiments(ahead(420))
        kind = {"title": "Art", "elements": ["portal.mailbox.new_form"], "max_days": 30, "metrics": ["interaction"], "abort_points": 10,
                "stop_rule": "Keine", "reason": "ok", "assessment": "Test"}
        with self.at(ahead(430)):
            with self.step("experiment_kind_approval", today=ahead(430)):
                first_kind = experiment_store.add_kind(kind, "anna", False)
            with self.step("experiment_kind_approval", today=ahead(430)):
                experiment_store.approve_kind(first_kind, {"reason": "ok", "assessment": "Test"}, "berta", True)
            experiment_store.add(self.WANTED, "anna")
            with self.step("experiment_start", today=ahead(430)):
                experiment_store.start_within_kinds(ahead(430))
            with self.step("experiment_kind_revocation", "experiment_shutdown", today=ahead(430)):
                experiment_store.revoke_kind(first_kind, "Test", "anna")
            with self.step("experiment_kind_approval", today=ahead(430)):
                draft = experiment_store.add_kind(kind, "anna", False)
            with self.step("experiment_kind_revocation", today=ahead(430)):
                experiment_store.revoke_kind(draft, "Test", "anna")
        self.assert_complete()


class MarketTests(ProcessCase):
    codes = ("market_source_registration", "market_source_review", "market_capture", "market_fetch", "market_register_import", "market_provider_import", "market_page_registration", "market_page_check",
             "market_place_registration", "market_tariff_recognition", "market_tariff_decision", "market_provider_link")

    def source(self, start):
        """Neue Quelle im gewünschten Zustand."""
        self.number = getattr(self, "number", 0) + 1
        url = f"https://markt.example/{self.number}"
        with self.step("market_source_registration"):
            source = market_store.add_source({"name": "Beispiel", "kind": "product_page", "url": url}, "anna")
        if start != "registered":
            self.review(source, "approved" if start == "blocked" else start)
        if start == "blocked":
            self.assertEqual(market_fetch.fetch(source, url, "anna", lambda *_: (b"Captcha", "text/html")), "blocked")
        return source, url

    def review(self, source, decision):
        limits = {"max_per_day": 5, "min_interval": 10} if decision == "approved" else {}
        market_store.review_source(source, {"robots": "allowed", "terms": "silent", "decision": decision, "reason": "Geprüft.", **limits}, "berta")

    def pages(self, product):
        source, url = self.source("approved")
        add = lambda item: market_store.add_page(item, {"source_id": source, "url": url, "kind": "product_page"}, "anna")
        with self.step("market_page_registration"):
            page = add(product)
        for day, content in ((0, b"Eins"), (1, b"Zwei")):
            with self.at(ahead(day)):
                with self.step("market_fetch"):
                    market_fetch.fetch(source, url, "anna", lambda *_: (content, "text/html"))
                with self.step("market_page_check"):
                    market_store.check_page(page, market_store.page_content(page)[0]["snapshot_id"], "anna")
        other = market_store.add_product({"provider": "Beispiel AG", "name": "Plus"}, "anna")
        with self.step("market_page_registration"):
            add(other)

    def tariffs(self, product):
        entries = [{"entry": f"tarif:{number}", "name": f"Beispiel {number}", "website": "https://tarife.example/", "lines": ["privathaftpflicht"]} for number in (1, 2)]
        place = {"site": "tarife.example", "url": "https://tarife.example/phv", "kind": "product", "line": "privathaftpflicht", "title": "Privathaftpflicht", "documents": 0, "method": "visit"}
        with market_store.writing() as db:
            providers.import_file(db, "tarife", json.dumps({"read_on": "2026-12-26", "sources": [], "providers": entries, "places": [place]}), "anna", str(TODAY))
        with self.step("market_place_registration"):
            market_store.add_place_sources("anna")
        source = max(item["id"] for item in market_store.overview()["sources"])
        self.review(source, "approved")
        page = "<table><tr><th></th><th>Eins</th><th>Zwei</th><th>Drei</th></tr><tr><td>Mietsachschäden</td><td>ja</td><td>ja</td><td>ja</td></tr><tr><td>Forderungsausfall</td><td>ja</td><td>ja</td><td>ja</td></tr></table>"
        with self.step("market_fetch", "market_tariff_recognition"):
            market_fetch.fetch(source, place["url"], "anna", lambda *_: (page.encode(), "text/html"))
        first, second, third = [item["id"] for item in market_store.tariff_suggestions()["open"]]
        codes = ("market_tariff_decision", "market_capture", "market_page_registration", "market_provider_link")
        with self.step(*codes):
            created = market_store.decide_tariff(first, {"decision": "new", "name": "Eins", "entry": "tarif:1"}, "anna")
        with self.step(*codes):
            market_store.decide_tariff(second, {"decision": "assign", "product_id": product}, "anna")
        with self.step(*codes):
            market_store.decide_tariff(third, {"decision": "reject", "reason": "Kein Tarif"}, "anna")
        with self.step("market_provider_link"):
            market_store.link_product(created, "tarif:2", "anna")

    def insurers(self):
        market_store.import_captures("anna")
        entry = {"entry": "test:1", "name": "Beispiel AG", "website": None, "lines": []}
        for number, entries in enumerate(([entry], [entry, {**entry, "entry": "test:2"}], [entry], [entry, {**entry, "entry": "test:2"}])):
            with self.step("market_provider_import"), market_store.writing() as db:
                providers.import_file(db, str(number), json.dumps({"read_on": "2026-12-26", "sources": [], "providers": entries, "places": []}), "anna", str(TODAY))
        for rows in (BASIC, BASIC[:2], BASIC):
            with self.step("market_register_import"):
                market_store.import_register_file(table(*rows), "anna")

    def test_all_paths(self):
        for start in ("registered", "manual", "approved", "rejected", "blocked"):
            for decision in ("approved", "manual", "rejected"):
                source, _ = self.source(start)
                with self.step("market_source_review"):
                    self.review(source, decision)
        for content in (b"Inhalt", b"Captcha"):
            source, url = self.source("approved")
            with self.step("market_fetch"):
                market_fetch.fetch(source, url, "anna", lambda *_: (content, "text/html"))
        product = market_store.add_product({"provider": "Beispiel AG", "name": "Basis"}, "anna")
        for state in ("unknown", "insured"):
            with self.step("market_capture"):
                market_store.add_value(product, {"source_id": source, "topic": "abroad", "state": state, "url": url, "location": "Tabelle", "read_on": str(TODAY)}, "anna")
        self.pages(product)
        self.tariffs(product)
        self.insurers()
        self.assert_complete()


class ProductDevelopmentTests(ProcessCase):
    codes = ("claim_sample_creation", "benefit_idea", "benefit_simulation", "tariff_sample_creation", "benefit_price_estimation")

    def test_every_path(self):
        with self.step("claim_sample_creation"):
            sample = analysis_store.add_claims({"contracts": 200, "years": 1, "seed": 1}, "anna")
        with self.step("benefit_idea"):
            idea = analysis_store.add_idea({"title": "Verschleiß", "requires": {"wear": ["yes"]}, "lifts": [], "limit": "1000", "deductible": None}, "anna")
        with self.step("benefit_simulation"):
            analysis_store.simulate(idea, sample, "anna")
        with self.step("tariff_sample_creation"):
            tariffs = analysis_store.add_tariffs({"providers": 8, "seed": 1}, "anna")
        with self.step("benefit_price_estimation"):
            analysis_store.estimate(tariffs, "anna")
        self.assert_complete()


class ClaimAnalysisTests(ProcessCase):
    codes = ("claim_analysis", "claim_analysis_review")

    def test_every_path(self):
        text = "Ihre Vase fiel herunter und zerbrach."
        empty = {"source": "", "quote": "", "value": analysis.NOT_STATED, "confidence": "low"}
        found = {"features": {key: dict(empty) for key in FEATURES} | {
            "damage_type": {"source": "A1", "quote": "zerbrach", "value": "property", "confidence": "high"}, "object": {"source": "A1", "quote": "Ihre Vase", "value": "third_party", "confidence": "high"}}}
        unclear = {"reasoning": "Wer den Schaden verursacht hat, fehlt.", "terms": [], "opinion": "unclear", "open_questions": ["Wer hat die Vase umgestoßen?"], "confidence": "low"}
        with serve(FakeModel(lambda body: unclear if "bedingungen" in data(body) else found, assigned=False), KIV_MODEL_LOCATION="own") as model:
            measured(path="own", applications=claim_analysis.APPLICATIONS)
            assign("own", applications=claim_analysis.APPLICATIONS)
            claim = store.report_claim(self.policy(), {"occurred_on": str(TODAY), "description": text, "location": None, "items": [{"damage_kind": "property_damage", "description": "Vase"}]}, "anna")
            store.start_claim_review(claim["id"], "anna")
            model.status = 503
            for result in ("failed", "completed"):
                with self.step("claim_analysis"):
                    claim_analysis.start(claim["id"], True, "anna")
                with self.step("claim_analysis"):
                    self.assertEqual(claim_analysis.run_pending(), [result])
                model.status = 200
            item, = claim_analysis_store.view(claim["id"], "anna")["run"]["items"]
            stated = [entry["id"] for entry in item["features"] if entry["stated"]]
            for finding, outcome in (*((number, "accepted") for number in stated), (item["opinion"]["id"], "accepted"), (item["opinion"]["id"], "rejected")):
                with self.step("claim_analysis_review"):
                    claim_analysis_store.review(claim["id"], finding, outcome, None, "Test", "anna")
        self.assert_complete()

    def policy(self):
        """Vertrag mit gegliederten Bedingungen."""
        known = {item["id"] for item in store.list_policies()}
        issuance.submit({"inputs": INPUTS, "effective_at": str(TODAY), "customer": self.person("Vera"), "product": NEW.product.id, "version": NEW.version})
        return next(item["id"] for item in store.list_policies() if item["id"] not in known)


class SmallClaimTests(ProcessCase):
    codes = ("claim_grant_check", "claim_hint_review", "claim_hint_deletion")

    def setUp(self):
        super().setUp()
        known = {item["id"] for item in store.list_policies()}
        issuance.submit({"inputs": INPUTS, "effective_at": str(TODAY), "customer": self.person("Vera"), "product": NEW.product.id, "version": NEW.version})
        self.policy = next(item for item in store.list_policies() if item["id"] not in known)
        self.files = {}

    def claim(self):
        """Versicherter, eindeutig zugeordneter Sachschaden mit eigenem Beleg."""
        claim = store.report_claim(self.policy["id"], {"occurred_on": str(TODAY), "description": f"Testfall {len(self.files)}", "items": [
            {"damage_kind": "property_damage", "description": "Vase", "claimant": "Erika Beispiel"}]}, "anna")
        while question := claim["items"][0]["dialogue"]["next"]:
            claim = store.answer_claim_question(claim["id"], 1, question["question"], VASE[question["question"]], "vera")
        store.complete_claim_dialogue(claim["id"], 1, "vera")
        self.files[claim["id"]] = store.attach_to_claim(claim["id"], "beleg.png", png(claim["id"].encode()), "vera", customer_id=self.policy["customer_id"])["id"]
        return claim["id"]

    def demand(self, claim, granted="0", hints=()):
        """Ohne ``hints`` ist der Fall unverdächtig, ``granted`` ist die heutige Summe aller Zusagen."""
        item, = store.claim_details(claim)["items"]
        values = {"items": [{"position": 1, "assessment_id": item["assessment_id"], "amount": "80", "invoice_number": f"R-{claim}", "issuer": "Glas GmbH", "attachment_id": self.files[claim]}],
                  "recipient": "claimant", "recipient_name": "Erika Beispiel", "course_confirmed": True, "liability": "accepted", "child": "no", "notice_version": demands.NOTICE_VERSION}
        with patch.object(small_claim_journal, "find_hints", return_value=list(hints)), patch.object(small_claim_journal, "granted_on", return_value=Decimal(granted)):
            store.confirm_claim_demand(claim, values, "vera", customer_id=self.policy["customer_id"])

    def check(self, *args, **more):
        with self.step("claim_grant_check", "claim_demand"):
            self.demand(*args, **more)

    def test_every_path(self):
        first, second, third, fourth, other = (self.claim() for _ in range(5))
        for granted in ("0", "0", "5000", "5000", "0"):
            self.check(first, granted)
        self.check(second, "5000")
        self.check(other, hints=[(kind, first) for kind in small_claims.HINTS])
        store.start_claim_review(other, "anna")
        for hint, outcome in zip(store.claim_details(other)["small_claim"]["hints"], ("confirmed", "dismissed")):
            with self.step("claim_hint_review"):
                store.review_claim_hint(other, hint["id"], outcome, "Geprüft", "anna", "Der Kunde wurde gehört")
        release(register.SMALL_CLAIMS, small_claims.RULES.version)
        self.check(fourth, "5000")
        for claim in (first, second, third):
            self.check(claim)
        with patch.object(store.clock, "today", return_value=ahead(400)), self.step("claim_hint_deletion"):
            small_claim_store.forget_hints()
        self.assert_complete()


class MailReadingTests(ProcessCase):
    begins_in = -200
    codes = ("conversation_review", "message_triage", "message_answer", "proceeding_letter", "letter_reading", "proceeding_letter_check")

    def setUp(self):
        super().setUp()
        auth.create_user("ada", PASSWORD, ["customer"], self.ada)
        for name in ("anton", "bea"):
            auth.create_user(name, PASSWORD, ["internal", "legal"])

    def read(self, code, application, subject, reply, *more):
        """Ein Lauf scheitert, der nächste gelingt."""
        self.model.reply = reply
        for status, result in ((503, "failed"), (200, "completed")):
            self.model.status = status
            with self.step(code):
                readings.start(application, subject, True, "bea")
            with self.step(code, *(more if status == 200 else ())):
                self.assertEqual(readings.run_pending(), [result])

    def test_every_path(self):
        with serve(FakeModel(None, assigned=False), KIV_MODEL_LOCATION="own") as self.model:
            measured(path="own", applications=tuple(readings.TASKS))
            assign("own", applications=tuple(readings.TASKS))
            entry = lambda name, code, confidence: {name: code, "source": "N1", "quote": "Beitrag", "confidence": confidence}
            for confidence in ("low", "high"):  # Erst bleibt ein Entwurf, dann antwortet die Regel.
                item = store.start_conversation(self.ada, "general", confidence, "Wie hoch ist mein Beitrag?", "ada", by_customer=True)["id"]
                self.read("message_triage", "message-triage", item, lambda body: {"matters": [entry("matter", "question", confidence)], "questions": [entry("question", "premium", confidence)]}, "message_answer")
            self.assertEqual(store.conversation_details(item)["state"], "replied")
            store.send_message(item, "Hiermit kündige ich.", "ada", customer_id=self.ada)
            with self.step("conversation_review"):
                store.review_message(item, ["termination"], None, "bea")
            dispute = store.file_dispute(f"complaint:{self.pid}", "Falsch", "ada", customer_id=self.ada, by_customer=True)["id"]
            proceeding = store.open_proceeding(dispute, "lawsuit", "Stelle", "Gegenstand", str(TODAY), "anton")["proceedings"][-1]["id"]
            letter = lambda: store.dispute_details(dispute)["proceedings"][-1]["letters"][0]
            with self.step("proceeding_letter"):
                store.add_letter(proceeding, "Stelle", str(TODAY), str(TODAY), "Antwort binnen zwei Wochen.\n\nBitte unverzüglich melden.", "anton")
            self.read("letter_reading", "letter-reading", letter()["id"], lambda body: {"reference_quote": "", "deadlines": []})
            first, second = (found["id"] for found in letter()["findings"])
            with self.step("proceeding_letter_check", "deadline_entry"):
                store.adopt_finding(letter()["id"], first, "Antwort", ahead(14), "anton")
            with self.step("proceeding_letter_check"):
                store.dismiss_finding(letter()["id"], second, "Nur eine Bitte", "anton")
            with self.step("proceeding_letter_check"):
                store.close_letter(letter()["id"], "anton")
        self.assert_complete()


class InjuryProcessTests(ProcessCase, InjuryCase):
    begins_in = -200
    codes = ("health_staff_admission", "health_case_opening", "health_entry", "health_member_change", "health_consent_record", "health_consent_withdrawal", "health_document",
             "annuity_proposal", "annuity_change", "annuity_reserve", "annuity_decision", "annuity_payment", "annuity_review",
             "expert_admission", "expert_ending", "expert_commissioning", "expert_result", "expert_invoice")

    def health(self):
        for outcome in ("admitted", "ended", "admitted"):
            with self.step("health_staff_admission"):
                health_store.admit("anna", outcome, "Aufgabe", "lena", STAFF)
        self.admit("bernd")
        claim = self.injury()["id"]
        with self.step("health_case_opening"):
            health_store.open_case(claim, 1, "anna")
        with self.step("health_entry"):
            health_store.add_entry(claim, 1, "injury", "Armbruch", "anna")
        with self.step("health_member_change"):
            health_store.set_member(claim, 1, "bernd", "granted", "Vertretung", "anna")
        with self.step("health_consent_record"):
            health_store.add_consent(claim, 1, "general", "Klinik", str(TODAY), str(TODAY), "anna")
        with self.step("health_document"):
            health_store.add_document(claim, 1, 1, "befund.pdf", pdf(), "anna")
        with self.step("health_consent_withdrawal"):
            health_store.withdraw_consent(claim, 1, 1, "Brief", "anna")

    def annuities_of(self, claim):
        past = clock.effective_date(annuity_store.annuities.after(str(TODAY), -3))
        over = annuity_store.annuities.before(annuity_store.annuities.after(past, 3))
        for end, outcome in ((None, "approved"), (over, "approved"), (None, "rejected"), (None, "approved")):
            with self.step("annuity_proposal"):
                item = self.annuity(claim, starts_on=past, ends_on=end)
            with self.step("annuity_reserve"):
                item = self.reserve(item)
            with self.step("annuity_decision"):
                item = self.decide_open(item, outcome, None if outcome == "approved" else "Unklar")
        with self.step("annuity_change"):  # Die zuletzt freigegebene Rente endet, bevor eine Rate fließt.
            item = annuity_store.change(item["id"], "end", "Erwerbsfähig", "anna", ends_on=over)
        with self.step("annuity_decision"):
            self.decide_open(item)
        with self.step("annuity_payment"):
            self.assertEqual(annuity_store.pay_due()[2], 0)
        item = self.annuities(claim)[0]
        with self.step("annuity_review"):
            annuity_store.review(item["id"], str(TODAY), "unchanged", "Geprüft", ahead(100), "anna")
        with self.step("annuity_change"):
            item = annuity_store.change(item["id"], "change", "Mehr Bedarf", "anna", "150", IBAN, item["next_due"])
        with self.step("annuity_reserve"):
            item = self.reserve(item)
        with self.step("annuity_decision"):
            self.decide_open(item)

    def experts(self, claim):
        for name in ("Büro Nord", "Büro West"):
            with self.step("expert_admission"):
                self.expert(name)
        for outcome in ("report", "withdrawn"):
            with self.step("expert_commissioning"):
                item = self.commission(claim)
            for number in ("1", "2"):
                with self.step("expert_invoice"):
                    expert_store.record_invoice(item["id"], number, "800", "anna")
                if number == "1":
                    with self.step("expert_result"):
                        expert_store.record_result(item["id"], outcome, "open" if outcome == "report" else None, "Unklar", "anna")
        with self.step("expert_ending"):
            expert_store.end(1, "Vertrag beendet", "lena")

    def test_every_path(self):
        self.health()
        self.annuities_of(self.injury(day=101))
        self.experts(self.reviewed(day=102))
        self.assert_complete()


class RecourseProcessTests(ProcessCase, RecourseCase):
    begins_in = -200
    codes = ("claim_party_report", "recourse_check", "recourse_demand", "recourse_drop", "recourse_answer", "recourse_receipt", "claim_hint_scan", "claim_hint_switch")

    def fresh(self, **more):
        """Gezahlter Schaden mit einem Beteiligten und dem Fall, den die Regel anlegt."""
        self.offset = getattr(self, "offset", 20) + 1
        claim = self.paid(amount="200", day=self.offset)
        with self.step("claim_party_report"):
            self.party(claim, **more)
        with self.step("recourse_check"):
            self.check()
        return claim, self.cases()[-1]["id"]

    def ask(self, case, **more):
        with self.step("recourse_demand"):
            self.demand(case, **more)

    def drop(self, case):
        with self.step("recourse_drop"):
            recourse_store.drop(case, "Kein Erfolg zu erwarten", "anton")

    def reply(self, case, *outcomes):
        for outcome in outcomes:
            with self.step("recourse_answer"):
                recourse_store.answer(case, outcome, "Schreiben", str(TODAY), "anna")

    def receive(self, case, *amounts):
        for amount in amounts:
            with self.step("recourse_receipt"):
                recourse_store.receive(case, "payment", amount, "Beleg", "anna")

    def exclude(self, claim):
        with self.step("claim_party_report"):
            self.party(claim, root=self.parties(claim)[0]["root_id"], relation="household")

    def cases_by_people(self):
        for state in ("open", "demanded", "disputed", "settled"):
            _, case = self.fresh()
            if state != "open":
                self.ask(case)
            if state == "disputed":
                self.reply(case, "disputed")
            if state == "settled":
                self.receive(case, "100")
            if state != "settled":
                self.drop(case)
        self.ask(case, share=60)
        self.receive(case, "5", "15")
        self.assertEqual(self.case(case)["state"], "settled")
        _, case = self.fresh()
        self.ask(case)
        self.ask(case, share=40)
        self.reply(case, "accepted", "disputed", "disputed", "accepted", "disputed")
        self.receive(case, "5")
        self.ask(case)
        self.reply(case, "disputed")
        self.receive(case, "95")

    def exclusions(self):
        for steps in ((), ("demand",), ("demand", "answer")):
            claim, case = self.fresh()
            if "demand" in steps:
                self.ask(case)
            if "answer" in steps:
                self.reply(case, "disputed")
            self.exclude(claim)

    def by_rule(self):
        claim, case = self.fresh(liable="unknown")
        with self.at(self.day(150)):
            self.redecide(store.claim_details(claim["id"]), amount="60")
        store.record_claim_repayment(claim["id"], 1, "140", "anna")
        with self.step("recourse_check"):
            self.check()
        self.assertEqual(self.case(case)["state"], "dropped")
        claim, case = self.fresh(liable="unknown", kind="company")
        self.release()
        with self.step("claim_party_report"):
            self.party(claim, root=self.parties(claim)[0]["root_id"], kind="company")
        with self.step("recourse_check"):
            self.check()
        self.assertEqual(self.case(case)["state"], "demanded")
        self.fresh(kind="company")

    def hints(self):
        for text in ("Vase", "Tisch"):
            self.report(90, text=text)
        with self.step("claim_hint_scan"):
            small_claim_store.scan_hints()
        for active in (False, True):
            with self.step("claim_hint_switch"):
                store.switch_hint("same_day", active, "Nach Auswertung", "lena")
        with patch.object(small_claims, "useless", return_value=True), self.step("claim_hint_switch"):
            store.switch_hint("same_day", True, "Bewusst beibehalten", "lena")

    def test_every_path(self):
        auth.create_user("anton", PASSWORD, ["internal", "legal"])
        self.cases_by_people()
        self.exclusions()
        self.by_rule()
        self.hints()
        self.settle_and_drop()
        self.lost_in_court()
        self.assert_complete()

    def lost_in_court(self):
        """Das Gericht weist ab. Die Umsetzung verzichtet auf den Rest und erledigt den Rückgriff."""
        auth.create_user("bea", PASSWORD, ["internal", "legal"])
        for number, disputed in enumerate((True, False)):
            claim, case = self.fresh()
            self.ask(case)
            if disputed:
                self.reply(case, "disputed")
            with self.at(ahead(31 + number)):
                keys = next(entry for entry in store.list_recoveries()["receivables"] if entry["recourse_id"] == case)["items"]
                item = store.propose_recovery(claim["policy_id"], self.ada, "recovery", "Nicht gezahlt", [entry["key"] for entry in keys], "anna", claim_id=claim["id"], recourse_id=case)
                item = store.approve_recovery(item["id"], "bea")
                key = store.file_recovery(item["id"], "Gericht", item["residence"], ahead(31 + number), "anton")["proceedings"][-1]["id"]
                store.record_proceeding_result(key, "repelled", "Tenor", ahead(31 + number), "anton")
                store.record_proceeding_effect(key, "final", "Vermerk", ahead(31 + number), "anton")
                with self.step("proceeding_implementation"):
                    store.implement_proceeding(key, "Verzicht", "anton")
            self.assertEqual(self.case(case)["state"], "settled")
        self.saw("proceeding_implementation", ("recourse", "demanded", "settled"), ("recourse", "disputed", "settled"))

    def settle_and_drop(self):
        """Nach der Erledigung zahlt der Versicherer zurückgefordertes Geld nicht mehr, der Fall endet durch eine Person."""
        claim, case = self.fresh()
        self.ask(case)
        self.receive(case, "100")
        with self.at(self.day(150)):
            self.redecide(store.claim_details(claim["id"]), amount="150")
        store.record_claim_repayment(claim["id"], 1, "50", "anna")
        self.check()
        self.drop(case)


class CoverageTests(unittest.TestCase):
    def test_every_implemented_process_event_is_walked_through(self):
        walked = {code for case in ProcessCase.__subclasses__() for code in case.codes}
        # Die Beispielprüfung speichert nichts, daher gibt es keinen Zustand zu vergleichen.
        self.assertEqual(walked | {"compliance_assessment"}, {e.code for e in general_events.EVENTS if e.state == "implemented"})


if __name__ == "__main__":
    unittest.main()
