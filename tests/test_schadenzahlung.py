"""Schadenzahlung mit Freigabe durch eine zweite Person, Rückforderung und Kündigung nach Schaden."""
import sqlite3
import threading
import unittest
from datetime import date, timedelta
from contextlib import closing
from unittest.mock import patch

from api_client import USERS, request
from test_schadenentscheidung import DecisionCase
import reasons
from backend.modules.policies.periods import months_later
from backend.database import applications as store
from backend.modules.customers.privacy import inventory, retention


class PaymentCase(DecisionCase):
    def decided(self, amount="80.50", day=100, **more):
        claim = self.confirmed(self.reviewed(day=day, **more))
        return self.decide(claim, self.entry(claim, amount=amount))

    def redecide(self, claim, outcome="partial", amount="50", reason="Neu"):
        return self.decide(claim, self.entry(claim, outcome=outcome, amount=amount, reason=reason))

    def propose(self, claim, position=1, recipient="customer", name=None, actor="anna"):
        return store.propose_claim_payment(claim["id"], position, claim["items"][position - 1]["decision_id"], recipient, actor, name)

    def approve(self, claim, actor="bernd", position=1):
        return store.approve_claim_payment(claim["id"], str(claim["items"][position - 1]["payments"][-1]["id"]), actor)

    def reject(self, claim, actor="bernd", reason="Falscher Empfänger"):
        return store.reject_claim_payment(claim["id"], str(claim["items"][0]["payments"][-1]["id"]), reason, actor)

    def paid(self, **more):
        return self.approve(self.propose(self.decided(**more)))

    def money(self, claim, position=1):
        return tuple(claim["items"][position - 1][key] for key in ("paid", "payable", "reclaim"))


class ApprovalTests(PaymentCase):
    def test_second_person_pays_and_closes_the_claim(self):
        claim = self.propose(self.decided())
        self.assertEqual((claim["status"], self.money(claim), len(self.letters())), ("decided", ("0.00", "80.50", "0.00"), 2))
        self.assertEqual([(p["number"], p["amount"], p["proposed_by"]) for p in store.list_claims()["pending_payments"]],
                         [(claim["number"], "80.50", "anna")])
        claim = self.approve(claim)
        self.assertEqual((claim["status"], self.money(claim)), ("closed", ("80.50", "0.00", "0.00")))
        self.assertEqual((claim["items"][0]["payments"][0]["state_label"], claim["items"][0]["reserve"]["amount"]), ("Gezahlt", "0.00"))
        self.assertEqual(store.list_claims()["pending_payments"], [])
        letter = self.letters()[-1]
        self.assertIn("80.50 EUR an Sie gezahlt", letter["content"])
        self.assertIn("abgeschlossen", letter["content"])

    def test_neither_decider_nor_proposer_can_approve(self):
        claim = self.propose(self.decided(amount="0.01"), actor="clara")
        for actor in ("anna", "clara"):
            with self.subTest(actor=actor), self.assertRaisesRegex(ValueError, "zweite Person"):
                self.approve(claim, actor)
        self.assertEqual(self.approve(claim)["status"], "closed")

    def test_claimant_is_named_internally_but_not_in_the_letter(self):
        claim = self.approve(self.propose(self.decided(), recipient="claimant", name="Nora Nachbarin"))
        self.assertEqual(claim["items"][0]["payments"][0]["recipient_name"], "Nora Nachbarin")
        self.assertIn("an die geschädigte Person", self.letters()[-1]["content"])
        self.assertNotIn("Nora", self.letters()[-1]["content"])

    def test_invalid_proposals_store_nothing(self):
        claim = self.decided()
        decision = claim["items"][0]["decision_id"]
        for position, decision_id, recipient, name in (
                (2, decision, "customer", None), (True, decision, "customer", None), ("1", decision, "customer", None),
                (1, decision + 1, "customer", None), (1, None, "customer", None), (1, decision, "bank", None), (1, decision, [], None),
                (1, decision, "claimant", None), (1, decision, "claimant", " "), (1, decision, "customer", "Nora"),
                (1, decision, "claimant", "x" * 201)):
            with self.subTest(position=position, recipient=recipient, name=name), self.assertRaises(ValueError):
                store.propose_claim_payment(claim["id"], position, decision_id, recipient, "anna", name)
        open_claim, rejected = self.reviewed(text="Offen"), self.reviewed(text="Abgelehnt")
        rejected = self.decide(rejected, self.entry(rejected, outcome="rejected"))
        for other in (open_claim, rejected):
            with self.assertRaises(ValueError):
                self.propose(other)
        self.assertEqual(self.count("claim_payments"), 0)

    def test_only_one_payment_per_decision(self):
        claim = self.propose(self.decided())
        with self.assertRaisesRegex(ValueError, "wartet bereits"):
            self.propose(claim)
        claim = self.approve(claim)
        with self.assertRaisesRegex(ValueError, "nichts zu zahlen"):
            self.propose(claim)
        with self.assertRaisesRegex(ValueError, "nicht mehr offen"):
            self.approve(claim)

    def test_parallel_approvals_pay_once(self):
        claim, results, start = self.propose(self.decided()), [], threading.Barrier(2)

        def run(actor):
            start.wait()
            try:
                self.approve(claim, actor)
                results.append("ok")
            except ValueError as error:
                results.append(str(error))
        threads = [threading.Thread(target=run, args=(actor,)) for actor in ("bernd", "clara")]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual((results.count("ok"), self.count("claim_payment_decisions"), len(self.letters())), (1, 1, 3), results)

    def test_rejection_allows_a_new_proposal(self):
        claim = self.propose(self.decided())
        with self.assertRaisesRegex(ValueError, "Begründung"):
            self.reject(claim, reason=" ")
        claim = self.reject(claim, "anna")
        self.assertEqual((claim["items"][0]["payments"][0]["state"], claim["status"], len(self.letters())), ("rejected", "decided", 2))
        self.assertEqual([p["state"] for p in self.propose(claim)["items"][0]["payments"]], ["rejected", "pending"])

    def test_new_decision_or_assignment_outdates_an_open_proposal(self):
        for change in (self.redecide, self.assign):
            with self.subTest(change=change.__name__):
                claim = self.propose(self.decided(text=change.__name__))
                changed = change(claim)
                self.assertEqual(changed["items"][0]["payments"][0]["state"], "outdated")
                self.assertEqual(store.list_claims()["pending_payments"], [])
                with self.assertRaisesRegex(ValueError, "Überholt"):
                    self.approve(claim)

    def test_changed_cover_stops_proposal_and_approval(self):
        claim = self.decided()
        with patch("backend.modules.claims.service._stand", return_value=None), self.assertRaisesRegex(ValueError, "Zuordnung"):
            self.propose(claim)
        claim = self.propose(claim)
        with patch("backend.modules.claims.service._stand", return_value=None), self.assertRaisesRegex(ValueError, "Zuordnung"):
            self.approve(claim)
        self.assertEqual(self.count("claim_payment_decisions"), 0)

    def test_a_failing_letter_books_nothing(self):
        claim = self.propose(self.decided())
        with patch("backend.modules.documents.service.create_claim_payment_document", side_effect=RuntimeError), \
                self.assertRaises(RuntimeError):
            self.approve(claim)
        self.assertEqual(self.money(store.claim_details(claim["id"])), ("0.00", "80.50", "0.00"))

    def test_premium_account_stays_untouched(self):
        before = store.policy_account(self.pid)
        self.paid()
        self.assertEqual(store.policy_account(self.pid), before)

    def test_database_enforces_second_person_and_single_payment(self):
        claim = self.propose(self.decided())
        item, payment = claim["items"][0], claim["items"][0]["payments"][0]["id"]
        insert = """INSERT INTO claim_payments (item_id, decision_id, recipient, amount, currency, recorded_by, recorded_at, effective_at)
                    VALUES (?, ?, 'customer', '1', 'EUR', 'x', 'x', 'x')"""
        approve = """INSERT INTO claim_payment_decisions (payment_id, outcome, recorded_by, recorded_at, effective_at)
                     VALUES (?, 'approved', ?, 'x', 'x')"""
        with closing(store.open_store()) as db, db:  # Ohne Zahlungsauftrag scheitert jede Freigabe schon vorher, siehe test_sanktionen.py.
            db.execute("DROP TRIGGER claim_payment_decisions_ordered")
        with closing(store.open_store()) as db:
            for sql, values, message in ((insert, (item["id"], item["decision_id"]), "already has a payment"),
                                         (insert, (item["id"], 999), "benefit decision"), (approve, (payment, "anna"), "second person")):
                with self.subTest(message=message), self.assertRaisesRegex(sqlite3.IntegrityError, message):
                    db.execute(sql, values)
        self.redecide(claim)
        with closing(store.open_store()) as db:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "outdated"):
                db.execute(approve, (payment, "bernd"))
            with self.assertRaisesRegex(sqlite3.IntegrityError, "final"):
                db.execute("UPDATE claim_payments SET amount = '9'")


class DifferenceTests(PaymentCase):
    def test_higher_decision_pays_only_the_difference(self):
        claim = self.redecide(self.paid(), "full", "100")
        self.assertEqual((claim["status"], self.money(claim)), ("decided", ("80.50", "19.50", "0.00")))
        claim = self.approve(self.propose(claim))
        self.assertEqual((claim["status"], self.money(claim)), ("closed", ("100.00", "0.00", "0.00")))

    def test_lower_decision_is_reclaimed_until_repaid(self):
        claim = self.redecide(self.paid())
        self.assertEqual((claim["status"], self.money(claim)), ("decided", ("80.50", "0.00", "30.50")))
        self.assertIn("fordern wir 30.50 EUR zurück", self.letters()[-1]["content"])
        self.assertNotIn("Vor einer Auszahlung", self.letters()[-1]["content"])
        for amount in ("30.51", "0", "-1", None, 30, "x"):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                store.record_claim_repayment(claim["id"], 1, amount, "anna")
        claim = store.record_claim_repayment(claim["id"], 1, "10", "anna")
        self.assertEqual(self.money(claim), ("70.50", "0.00", "20.50"))
        claim = store.record_claim_repayment(claim["id"], 1, "20.50", "anna")
        self.assertEqual((claim["status"], self.money(claim)), ("closed", ("50.00", "0.00", "0.00")))

    def test_revoked_decision_reclaims_nothing_until_decided_again(self):
        claim = self.assign(self.paid())
        self.assertEqual((claim["status"], self.money(claim)), ("in_review", ("80.50", "0.00", "0.00")))
        self.assertEqual(claim["items"][0]["reserve"]["amount"], "1419.50")
        self.assertEqual(self.decide(claim)["status"], "closed")
        self.assertEqual(self.money(self.redecide(claim, "rejected", None)), ("80.50", "0.00", "80.50"))


class PaymentPrivacyTests(PaymentCase):
    begins_in = -100

    def blocked(self):
        with closing(store.open_store()) as db:
            return next(u for u in retention.customer_units(db, self.ada, self.day(6000)) if u.kind == "contract").blocked

    def test_paid_claim_allows_erasure_and_reclaim_blocks_it(self):
        claim = self.propose(self.decided(day=50))
        with self.at(self.day(101)):
            store.cancel(self.pid, self.day(140), reason="customer_request")
        self.assertEqual(self.blocked(), "Offener Schaden")
        claim = self.approve(claim)
        self.assertNotEqual(self.blocked(), "Offener Schaden")
        self.redecide(claim)
        self.assertEqual(self.blocked(), "Offener Schaden")

    def test_names_and_reasons_are_withheld_and_erased(self):
        claim = self.reject(self.propose(self.decided(day=50), recipient="claimant", name="Nora Nachbarin"), reason="Zeugin Zoe")
        self.propose(claim, recipient="claimant", name="Nora Nachbarin")
        disclosed = str(store.disclose(self.ada, "Anfrage", "tester"))
        self.assertIn("Zahlungen zu Schäden", disclosed)
        with closing(store.open_store()) as db, db:
            inventory.erase(db, inventory.subject(db, [self.ada], self.pid), ("contract",))
        left = str([self.rows(f"SELECT * FROM {t}") for t in ("claim_payments", "claim_payment_decisions")])
        for hidden in ("Nora", "Zoe"):
            self.assertNotIn(hidden, disclosed)
            self.assertNotIn(hidden, left)
        self.assertIn("80.50", left)


class CancellationTests(PaymentCase):
    def option(self, today):
        return next(o for o in store.insurer_options(self.pid, today) if o["code"] == "insurer_after_claim")

    def earliest(self):
        """Ein Monat, mindestens 30 Tage, ab dem angenommenen Zugang nach vier Tagen."""
        received = date.fromisoformat(self.day(204))
        return str(max(months_later(received, 1), received + timedelta(days=30)))

    def test_only_within_a_month_after_a_benefit(self):
        self.assertFalse(self.option(self.day(200))["allowed"])
        claim = self.decided()
        self.assertEqual((self.option(self.day(200))["allowed"], self.option(self.day(200))["earliest"]), (True, self.earliest()))
        # Das Schreiben muss innerhalb eines Monats zugehen, dafür zählen vier Tage.
        decided = date.fromisoformat(self.day(200))
        last = min(months_later(decided, 1), decided + timedelta(days=30)) - timedelta(days=4)
        self.assertTrue(self.option(str(last))["allowed"])
        self.assertFalse(self.option(str(last + timedelta(days=1)))["allowed"])
        self.redecide(claim, "rejected", None)
        self.assertFalse(self.option(self.day(200))["allowed"])

    def test_cancellation_checks_notice_and_names_the_reason(self):
        self.decided()
        earliest = self.earliest()
        with self.assertRaisesRegex(ValueError, "frühestens"):
            reasons.insurer_cancel(self.pid, "insurer_after_claim", str(date.fromisoformat(earliest) - timedelta(days=1)), "tester")
        reasons.insurer_cancel(self.pid, "insurer_after_claim", earliest, "tester")
        self.assertEqual(store.policy_at(self.pid, earliest)["status"], "cancelled")
        letter = self.rows("SELECT content FROM documents WHERE kind = 'cancellation'")[0]["content"]
        self.assertIn("nach einem Schaden", letter)


class PaymentRouteTests(PaymentCase):
    def test_routes_are_internal_and_customer_sees_only_the_result(self):
        customer, anna, bernd = (dict(USERS["customer"], customer_id=self.ada), dict(USERS["internal"], username="anna"),
                                 dict(USERS["internal"], username="bernd"))
        claim = self.decided()
        own, url = (f"/api/{area}/claims/{claim['id']}" for area in ("customer", "internal"))
        body = {"position": 1, "decision_id": claim["items"][0]["decision_id"], "recipient": "claimant", "recipient_name": "Nora"}
        for path, payload in (("/payments", body), ("/payments/1/approve", {}), ("/payments/1/reject", {"reason": "x"}),
                              ("/repayments", {"position": 1, "amount": "1"})):
            self.assertEqual(request(own + path, payload, customer).status, 404)
            self.assertEqual(request(url + path, payload, customer).status, 403)
        self.assertEqual(request(url + "/payments", dict(body, amount="9999"), anna).status, 400)
        answer = request(url + "/payments", body, anna)
        self.assertEqual(answer.status, 200, answer.json())
        path = f"{url}/payments/{answer.json()['claim']['items'][0]['payments'][0]['id']}"
        self.assertEqual(request(path + "/approve", {}, anna).status, 400)
        self.assertEqual(request(f"{url}/payments/999/approve", {}, bernd).status, 400)
        other = self.report(text="Anderer Schaden")
        self.assertEqual(request(path.replace(claim["id"], other["id"]) + "/approve", {}, bernd).status, 400)
        self.assertNotIn("Nora", request(own, user=customer).wfile.getvalue().decode())
        self.assertEqual(request(path + "/approve", {}, bernd).json()["claim"]["status"], "closed")
        text = request(own, user=customer).wfile.getvalue().decode()
        self.assertEqual(request(own, user=customer).json()["claim"]["items"][0]["paid"], "80.50")
        for hidden in ("Nora", "anna", "bernd", "payments", "payable", "decision_id", "decided_by"):
            self.assertNotIn(hidden, text)


if __name__ == "__main__":
    unittest.main()
