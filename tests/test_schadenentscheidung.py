"""Prüfung von Schäden und Entscheidungen je Teilschaden."""
import sqlite3
import threading
import unittest
from contextlib import closing
from dataclasses import replace
from unittest.mock import patch

from api_client import USERS, request
from test_schadenmeldung import ClaimCase
import reasons
from large_loss import allow
from backend.database import applications as store
from backend.modules.customers.privacy import inventory, retention
from backend.modules.products.demo_tariff import DEMO_VERSION


class DecisionCase(ClaimCase):
    def review(self, claim, actor="anna"):
        return store.start_claim_review(claim["id"], actor)

    def reviewed(self, *kinds, day=100, **more):
        return self.review(self.report(day, *kinds, **more))

    def entry(self, claim, position=1, outcome="full", amount="80.50", reason="Belegt", **more):
        entry = {"position": position, "assessment_id": claim["items"][position - 1]["assessment_id"], "outcome": outcome,
                 "reason": reason, **more}
        return entry if amount is None or outcome not in ("full", "partial") else dict(entry, amount=amount)

    def confirmed(self, claim, actor="anna"):
        """Bestätigt die Leistung, wo die Regel sie offen lässt, etwa bei einem Schaden nach Ablauf der letzten Mahnfrist."""
        for item in claim["items"]:
            if item["finding"]["outcome"] == "review":
                claim = store.confirm_claim_coverage(claim["id"], item["position"], item["assessment_id"], [item["coverage_id"]], "Geprüft", actor)
        return claim

    def decide(self, claim, *entries, actor="anna"):
        return reasons.decide_claim(claim["id"], list(entries) or [self.entry(claim)], actor)


class ReviewTests(DecisionCase):
    def test_review_is_required_and_visible(self):
        claim = self.report()
        with self.assertRaisesRegex(ValueError, "zuerst in Prüfung"):
            self.decide(claim)
        claim = self.review(claim)
        self.assertEqual((claim["status"], claim["status_label"], claim["reviewer"]), ("in_review", "In Prüfung", "anna"))
        with self.assertRaisesRegex(ValueError, "bereits"):
            self.review(claim)
        self.assertEqual(len(self.letters()), 1)

    def test_only_the_reviewing_person_decides(self):
        claim = self.reviewed()
        with self.assertRaisesRegex(ValueError, "prüft anna"):
            self.decide(claim, actor="bernd")
        claim = self.review(claim, "bernd")
        self.assertEqual([r["recorded_by"] for r in claim["reviews"]], ["anna", "bernd"])
        self.assertEqual(self.decide(claim, actor="bernd")["status"], "decided")

    def test_new_information_is_marked_until_someone_checks_it(self):
        claim = self.decide(self.reviewed())
        self.assertFalse(claim["new_information"])
        store.supplement_claim(claim["id"], "Rechnung liegt vor", "kunde", customer_id=self.ada)
        claim = store.claim_details(claim["id"])
        self.assertEqual((claim["new_information"], claim["status"]), (True, "decided"))
        self.assertFalse(self.review(claim)["new_information"])


class DecisionTests(DecisionCase):
    def test_every_item_gets_its_own_decision(self):
        claim = self.reviewed("property_damage", "key_loss", "personal_injury")
        claim = self.decide(claim, self.entry(claim), self.entry(claim, 2, "rejected", reason="Nicht im Tarif"))
        self.assertEqual(claim["status"], "in_review")
        letter = self.letters()[-1]
        for text in ("Entscheidung zum Schaden", "Nr. 1, Sachschaden: Leistung, 80.50 EUR", "Begründung: Belegt",
                     "Nr. 2, Schlüsselverlust: Ablehnung", "interne Freigabe", "Weitere Teilschäden"):
            self.assertIn(text, letter["title"] + letter["content"])
        self.assertNotIn("anna", letter["content"])
        claim = self.decide(claim, self.entry(claim, 3, "partial", "10"))
        self.assertEqual((claim["status"], claim["items"][2]["decision"]["amount"]), ("decided", "10.00"))
        self.assertNotIn("Weitere Teilschäden", self.letters()[-1]["content"])

    def test_claim_without_benefit_is_closed(self):
        claim = self.reviewed("property_damage", "property_damage")
        claim = self.decide(claim, self.entry(claim, 1, "rejected"), self.entry(claim, 2, "closed", reason="Irrtümlich gemeldet"))
        self.assertEqual((claim["status"], claim["status_label"]), ("closed", "Abgeschlossen"))
        self.assertNotIn("interne Freigabe", self.letters()[-1]["content"])

    def test_no_benefit_without_cover(self):
        claim = self.reviewed(day=-1)
        for outcome in ("full", "partial"):
            with self.assertRaisesRegex(ValueError, "kein Versicherungsschutz"):
                self.decide(claim, self.entry(claim, outcome=outcome))
        self.assertEqual(self.decide(claim, self.entry(claim, outcome="rejected"))["status"], "closed")

    def test_limit_applies_to_all_items_of_a_claim(self):
        claim = self.reviewed("property_damage", "personal_injury", "property_damage")
        allow(claim["id"], "10000001")
        claim = self.decide(claim, self.entry(claim, amount="6000000"))
        with self.assertRaisesRegex(ValueError, "überschreiten die Leistungsgrenze"):
            self.decide(claim, self.entry(claim, 2, amount="4000000.01"))
        claim = self.decide(claim, self.entry(claim, 2, amount="4000000"))
        with self.assertRaisesRegex(ValueError, "Leistungsgrenze"):
            self.decide(claim, self.entry(claim, 3, amount="0.01"))
        # Eine ersetzte Entscheidung zählt nicht mehr mit.
        claim = self.decide(claim, self.entry(claim, 1, amount="1"), self.entry(claim, 3, amount="5999999"))
        self.assertEqual(claim["status"], "decided")

    def test_later_decision_replaces_the_earlier_one(self):
        claim = self.decide(self.reviewed())
        with self.assertRaisesRegex(ValueError, "bereits gespeichert"):
            self.decide(claim)
        claim = self.decide(claim, self.entry(claim, outcome="partial", amount="40", reason="Zeitwert"))
        self.assertEqual([(d["outcome"], d["amount"]) for d in claim["decisions"]], [("full", "80.50"), ("partial", "40.00")])
        self.assertEqual(claim["items"][0]["decision"]["reason"], "Zeitwert")
        self.assertIn("ersetzt unsere frühere Entscheidung", self.letters()[-1]["content"])

    def test_later_item_reopens_the_claim(self):
        claim = self.item(self.decide(self.reviewed()))
        self.assertEqual((claim["status"], claim["items"][0]["decision"]["amount"], claim["items"][1]["decision"]),
                         ("in_review", "80.50", None))

    def test_reassignment_revokes_decisions_and_informs_the_customer(self):
        claim = self.decide(self.reviewed())
        old = self.entry(claim, reason="Neu")
        claim = self.assign(claim)
        self.assertEqual((claim["status"], claim["items"][0]["decision"], len(claim["decisions"])), ("in_review", None, 1))
        self.assertIn("gilt nicht mehr", self.letters()[-1]["content"])
        with self.assertRaisesRegex(ValueError, "neu geprüft"):
            self.decide(claim, old)
        self.assertEqual(self.decide(claim)["status"], "decided")

    def test_changed_cover_stops_the_decision(self):
        claim = self.reviewed()
        with patch("backend.modules.claims.service._stand", return_value=None), \
                self.assertRaisesRegex(ValueError, "Zuordnung neu speichern"):
            self.decide(claim)
        self.assertEqual(self.count("claim_decisions"), 0)

    def test_invalid_entries_store_nothing(self):
        claim = self.reviewed("property_damage", "property_damage")
        good = self.entry(claim)
        for bad in ([], "x", [good, good], [good, self.entry(claim, 2, reason=" ")], [good, {}], [dict(good, position=3)],
                    [dict(good, position=True)], [dict(good, assessment_id="1")], [dict(good, outcome="paid")], [dict(good, outcome=[])],
                    [dict(good, amount="0")], [dict(good, amount="-1")], [dict(good, amount="1.005")], [dict(good, amount=80)],
                    [self.entry(claim, amount=None)], [dict(good, outcome="rejected")], [dict(good, reason="x" * 1001)],
                    [dict(good, extra=1)]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                reasons.decide_claim(claim["id"], bad, "anna")
        self.assertEqual((self.count("claim_decisions"), len(self.letters())), (0, 1))

    def test_a_failing_letter_stores_no_decision(self):
        claim = self.reviewed()
        with patch("backend.modules.documents.service.create_claim_decision_document", side_effect=RuntimeError), \
                self.assertRaises(RuntimeError):
            self.decide(claim)
        self.assertEqual(self.count("claim_decisions"), 0)

    def test_parallel_decisions_respect_the_limit(self):
        claim = self.reviewed("property_damage", "property_damage")
        allow(claim["id"], "12000000")
        results, start = [], threading.Barrier(2)

        def run(position):
            start.wait()
            try:
                self.decide(claim, self.entry(claim, position, amount="6000000"))
                results.append("ok")
            except ValueError as error:
                results.append(str(error))
        threads = [threading.Thread(target=run, args=(n,)) for n in (1, 2)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual((results.count("ok"), self.count("claim_decisions")), (1, 1), results)

    def test_database_enforces_the_rules(self):
        insured, refused, unreviewed = self.reviewed(), self.reviewed(day=-1), self.report(101)
        insert = """INSERT INTO claim_decisions (assessment_id, outcome, amount, currency, reason, recorded_by, recorded_at, effective_at)
                    VALUES (?, ?, ?, 'EUR', 'x', 'x', 'x', 'x')"""
        outdated = insured["items"][0]["assessment_id"]
        current = self.assign(insured)["items"][0]["assessment_id"]
        self.decide(store.claim_details(insured["id"]))
        with closing(store.open_store()) as db:
            for values, message in (((refused["items"][0]["assessment_id"], "full", "1"), "insurance cover"),
                                    ((unreviewed["items"][0]["assessment_id"], "rejected", None), "not under review"),
                                    ((outdated, "rejected", None), "outdated"), ((current, "full", None), "CHECK"),
                                    ((current, "rejected", "1"), "CHECK"), ((current, "full", "0"), "CHECK")):
                with self.subTest(values=values), self.assertRaisesRegex(sqlite3.IntegrityError, message):
                    db.execute(insert, values)
            for change in ("amount = '1'", "outcome = 'partial'", "assessment_id = 1"):
                with self.subTest(change=change), self.assertRaisesRegex(sqlite3.IntegrityError, "final"):
                    db.execute(f"UPDATE claim_decisions SET {change}")


class DecisionPrivacyTests(DecisionCase):
    begins_in = -100

    def blocked(self):
        with closing(store.open_store()) as db:
            return next(u for u in retention.customer_units(db, self.ada, self.day(6000)) if u.kind == "contract").blocked

    def test_only_closed_claims_allow_erasure(self):
        claim = self.reviewed(day=50)
        with self.at(self.day(101)):
            store.cancel(self.pid, self.day(140), reason="customer_request")
        claim = self.decide(claim)
        self.assertEqual(self.blocked(), "Offener Schaden")
        self.decide(claim, self.entry(claim, outcome="rejected"))
        self.assertNotEqual(self.blocked(), "Offener Schaden")
        store.supplement_claim(claim["id"], "Neue Rechnung", "kunde")
        self.assertEqual(self.blocked(), "Offener Schaden")

    def test_reason_is_disclosed_and_erased(self):
        self.decide(claim := self.reviewed(day=50), self.entry(claim, reason="Vase der Tante"))
        self.assertIn("Vase der Tante", str(store.disclose(self.ada, "Anfrage", "tester")))
        with closing(store.open_store()) as db, db:
            inventory.erase(db, inventory.subject(db, [self.ada], self.pid), ("contract",))
        left = str([self.rows(f"SELECT * FROM {t}") for t in ("claim_decisions", "documents")])
        self.assertNotIn("Tante", left)
        self.assertIn("80.50", left)

    def test_restricted_processing_blocks_review_and_decision(self):
        claim = self.reviewed(day=50)
        with patch("backend.modules.customers.privacy.measures.active", return_value={"id": 1}):
            for action in (lambda: self.review(claim, "bernd"), lambda: self.decide(claim)):
                with self.assertRaisesRegex(ValueError, "eingeschränkt"):
                    action()


class DecisionRouteTests(DecisionCase):
    def test_internal_routes_and_customer_view(self):
        customer, staff = dict(USERS["customer"], customer_id=self.ada), dict(USERS["internal"], username="staff-anna")
        claim = self.report()
        own, url = (f"/api/{area}/claims/{claim['id']}" for area in ("customer", "internal"))
        body = {"items": [self.entry(claim, reason=reasons.free("Belegt"))], "preparation": "0" * 64}
        for path, payload in (("/review", {}), ("/decisions", body)):
            self.assertEqual(request(own + path, payload, customer).status, 404)
            self.assertEqual(request(url + path, payload, customer).status, 403)
        self.assertEqual(request(url + "/decisions", body, staff).status, 400)
        self.assertEqual(request(url + "/review", {"actor": "x"}, staff).status, 400)
        self.assertEqual(request(url + "/review", {}, staff).status, 200)
        self.assertIn("Fall hat sich geändert", request(url + "/decisions", body, staff).json()["error"])
        body["preparation"] = request(url, user=staff).json()["claim"]["preparation"]["fingerprint"]
        self.assertEqual(request(url + "/decisions", body, staff).json()["claim"]["status"], "decided")
        self.assertEqual(request("/api/internal/claims/unbekannt/review", {}, staff).status, 404)
        for path in (own, "/api/customer/claims"):
            answer = request(path, user=customer)
            text = answer.wfile.getvalue().decode()
            self.assertIn("Belegt", text)
            for hidden in (staff["username"], "reviewer", "reviews", "assessment_id", "decisions", "new_information", "preparation", "fingerprint"):
                self.assertNotIn(hidden, text)


class DecisionCatalogTests(unittest.TestCase):
    def test_claims_need_the_decision_events(self):
        events = DEMO_VERSION.business_events
        for code in ("claim_review", "claim_decision"):
            with self.assertRaisesRegex(ValueError, "Schadenregel"):
                replace(DEMO_VERSION, business_events=replace(events, codes=tuple(c for c in events.codes if c != code)))


if __name__ == "__main__":
    unittest.main()
