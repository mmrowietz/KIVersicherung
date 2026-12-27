"""Einwilligung in die Sofortbearbeitung von Schäden durch KI: Einstellung, Wahl je Schaden, Widerruf und Nachweis."""
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from api_client import request
from test_schadenmeldung import ClaimCase
from backend.database import applications as store
from backend.modules.claims import consents

NOTICE = consents.CURRENT


class ConsentCase(ClaimCase):
    def claim_state(self, claim):
        return store.claim_details(claim["id"], customer_id=self.ada)["instant_decision"]

    def details(self, day=100, description="Vase zerbrochen"):
        return {"occurred_on": self.day(day), "description": description, "items": [{"damage_kind": "property_damage", "description": "Vase"}]}

    def own_report(self, text="Vase zerbrochen", **choice):
        return store.report_claim(self.pid, self.details(description=text), "ada", customer_id=self.ada, **choice)

    def rows(self, sql="SELECT * FROM instant_decision_consents ORDER BY id"):
        with closing(store.open_store()) as db:
            return [dict(row) for row in db.execute(sql)]


class SettingTests(ConsentCase):
    def test_is_off_by_default_everywhere(self):
        self.assertFalse(store.instant_decision(self.ada)["granted"])
        self.assertFalse(self.claim_state(self.own_report())["granted"])
        self.assertFalse(self.claim_state(store.report_claim(self.pid, self.details(description="Intern"), "anna"))["granted"])
        self.assertEqual(self.rows(), [])

    def test_setting_covers_later_claims_only_and_a_claim_can_be_excluded(self):
        before = self.own_report("Vorher")
        store.change_instant_decision(self.ada, True, "ada", NOTICE)
        covered, excluded = self.own_report("Danach"), self.own_report("Ausgenommen", instant_decision=False)
        self.assertEqual([self.claim_state(claim)["granted"] for claim in (before, covered, excluded)], [False, True, False])
        self.assertEqual(self.claim_state(covered)["origin"], "setting")
        internal = store.report_claim(self.pid, self.details(description="Intern erfasst"), "anna")
        self.assertFalse(self.claim_state(internal)["granted"])

    def test_switching_off_withdraws_every_claim(self):
        single = self.own_report("Einzeln", instant_decision=True, notice_version=NOTICE)
        store.change_instant_decision(self.ada, True, "ada", NOTICE)
        covered = self.own_report("Danach")
        self.assertFalse(store.change_instant_decision(self.ada, False, "ada")["granted"])
        self.assertFalse(self.claim_state(single)["granted"] or self.claim_state(covered)["granted"])

    def test_same_choice_changes_nothing(self):
        for _ in range(2):
            store.change_instant_decision(self.ada, True, "ada", NOTICE)
        self.assertEqual(len(self.rows()), 1)

    def test_consent_needs_the_current_notice(self):
        for version in (None, "alt"):
            with self.subTest(version), self.assertRaisesRegex(ValueError, "Hinweistext"):
                store.change_instant_decision(self.ada, True, "ada", version)
        with self.assertRaisesRegex(ValueError, "Hinweistext"):
            self.own_report(instant_decision=True)
        self.assertEqual(store.own_claims(self.ada), [])
        self.assertEqual(self.rows(), [])

    def test_a_new_notice_ends_earlier_consents(self):
        store.change_instant_decision(self.ada, True, "ada", NOTICE)
        claim = self.own_report()
        with patch.object(consents, "CURRENT", "neu"), patch.dict(consents.NOTICES, {"neu": consents.NOTICES[NOTICE]}):
            self.assertEqual((store.instant_decision(self.ada)["granted"], store.instant_decision(self.ada)["outdated"]), (False, True))
            self.assertFalse(self.claim_state(claim)["granted"])
            self.assertFalse(self.claim_state(self.own_report("Zweiter"))["granted"])
            self.assertTrue(store.change_instant_decision(self.ada, True, "ada", "neu")["granted"])


class ClaimChoiceTests(ConsentCase):
    def test_choice_for_one_claim_can_be_given_and_withdrawn(self):
        claim = self.own_report(instant_decision=True, notice_version=NOTICE)
        self.assertEqual((self.claim_state(claim)["granted"], self.claim_state(claim)["origin"]), (True, "claim"))
        self.assertFalse(store.instant_decision(self.ada)["granted"])
        change = lambda granted, **more: store.change_claim_instant_decision(claim["id"], granted, "ada", customer_id=self.ada, **more)["instant_decision"]
        self.assertFalse(change(False)["granted"])
        with self.assertRaisesRegex(ValueError, "Hinweistext"):
            change(True)
        self.assertTrue(change(True, notice_version=NOTICE)["granted"])
        self.assertEqual([row["granted"] for row in self.rows()], [1, 0, 1])

    def test_only_open_claims_accept_consent(self):
        uninsured = store.report_claim(self.pid, self.details(-1, description="Zu früh"), "ada", customer_id=self.ada)
        self.assertFalse(self.claim_state(uninsured)["available"])
        with self.assertRaisesRegex(ValueError, "schon entschieden"):
            store.change_claim_instant_decision(uninsured["id"], True, "ada", customer_id=self.ada, notice_version=NOTICE)

    def test_consent_does_not_decide_anything(self):
        plain, given = self.own_report("Ohne"), self.own_report("Mit", instant_decision=True, notice_version=NOTICE)
        for claim in (plain, given):
            shown = store.claim_details(claim["id"])
            self.assertEqual((shown["status"], shown["items"][0]["decision"], shown["items"][0]["outcome"]), ("reported", None, "insured"))


class StaffTests(ConsentCase):
    def test_staff_withdraw_with_a_reason_but_never_consent(self):
        store.change_instant_decision(self.ada, True, "ada", NOTICE)
        self.own_report()
        with self.assertRaisesRegex(ValueError, "Begründung"):
            store.withdraw_instant_decision(self.ada, " ", "anna")
        shown = store.withdraw_instant_decision(self.ada, "Anruf des Kunden", "anna")
        self.assertEqual((shown["granted"], shown["claims"]), (False, 0))
        self.assertEqual([(entry["granted"], entry["channel"]) for entry in shown["changes"]],
                         [(False, "internal"), (False, "internal"), (True, "portal"), (True, "portal")])
        with self.assertRaisesRegex(ValueError, "nur der Kunde"):
            store.report_claim(self.pid, self.details(), "anna", instant_decision=True, notice_version=NOTICE)

    def test_records_are_final_and_staff_consent_is_refused_by_the_database(self):
        store.change_instant_decision(self.ada, True, "ada", NOTICE)
        with closing(store.open_store()) as db:
            for sql in ("UPDATE instant_decision_consents SET granted = 0", "UPDATE instant_decision_consents SET notice_version = 'x'", "DELETE FROM instant_decision_consents",
                        "INSERT INTO instant_decision_consents (customer_id, granted, origin, channel, reason, notice_version, ruleset, recorded_by, recorded_at, effective_at) "
                        "SELECT customer_id, 1, origin, 'internal', 'x', notice_version, ruleset, recorded_by, recorded_at, effective_at FROM instant_decision_consents"):
                with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)

    def test_every_notice_is_complete(self):
        self.assertIn(consents.CURRENT, consents.NOTICES)
        for text in consents.NOTICES.values():
            self.assertTrue(text["summary"] and text["details"])


class RouteTests(ConsentCase):
    def test_portal_and_staff_routes(self):
        ada, anna = {"username": "ada", "roles": ["customer"], "customer_id": self.ada}, {"username": "anna", "roles": ["internal"]}
        url = "/api/customer/instant-decision"
        shown = request(url, user=ada).json()["consent"]
        self.assertFalse(shown["granted"])
        version = shown["notice"]["version"]
        self.assertTrue(request(url, {"granted": True, "notice_version": version}, ada).json()["consent"]["granted"])
        for body in ({}, {"granted": "ja"}, {"granted": True}, {"granted": False, "reason": "x"}):
            with self.subTest(body):
                self.assertEqual(request(url, body, ada).status, 400)
        report = {"policy_id": self.pid, **self.details()}
        claim = request("/api/customer/claims", {**report, "instant_decision": False}, ada).json()["claim"]
        self.assertFalse(claim["instant_decision"]["granted"])
        path = f"/api/customer/claims/{claim['id']}/instant-decision"
        self.assertTrue(request(path, {"granted": True, "notice_version": version}, ada).json()["claim"]["instant_decision"]["granted"])
        self.assertEqual(request("/api/internal/claims", {**report, "description": "Neu", "instant_decision": True, "notice_version": version}, anna).status, 400)
        self.assertEqual(request(f"/api/internal/claims/{claim['id']}/instant-decision", {"granted": True}, anna).status, 404)
        internal = f"/api/internal/customers/{self.ada}/instant-decision"
        self.assertEqual(request(internal, user=anna).json()["consent"]["claims"], 1)
        self.assertFalse(request(internal + "/withdrawal", {"reason": "Anruf"}, anna).json()["consent"]["granted"])


if __name__ == "__main__":
    unittest.main()
