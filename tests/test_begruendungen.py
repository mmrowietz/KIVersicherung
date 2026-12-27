"""Fallaufbereitung nach Regeln, Wahl aus dem Begründungskatalog und Pflege des Katalogs."""
import json
import sqlite3
import unittest
from contextlib import closing

import reasons
from api_client import USERS, request
from backend.database import applications as store
from backend.modules.customers.privacy import inventory
from backend.modules.reasons import demo_catalog, journal, templates
from test_schadenentscheidung import DecisionCase
from test_versichererkuendigung import InsurerCase

LAWYER = {"username": "eva", "roles": ["internal", "legal"], "customer_id": None}
NEW = {"code": "claim-late-notice", "event_code": "claim_decision", "outcome": "rejected", "title": "Zu spät gemeldet",
       "text": "Der Schaden wurde erst spät gemeldet. {explanation}", "provisions": "§ 104 VVG", "condition": "Die Meldung kam spät"}


class TemplateTests(unittest.TestCase):
    def test_every_demo_reason_fits_its_event(self):
        covered = {(item["event_code"], item["outcome"]) for item in demo_catalog.REASONS}
        self.assertEqual(covered, {(code, outcome) for code, (_, outcomes) in templates.EVENTS.items() for outcome in outcomes})

    def test_invalid_templates(self):
        for change in ({"code": "Claim"}, {"code": "x" * 61 + "-a"}, {"event_code": "revocation"}, {"outcome": "ended"}, {"text": "{unknown}"}, {"text": "{open_premium}"},
                       {"text": "Offen { Klammer"}, {"text": ""}, {"text": "x" * 501}, {"condition": None}, {"provisions": ""}, {"title": " "}, {"title": 3}):
            with self.subTest(change), self.assertRaises(ValueError):
                templates.read(NEW | change)

    def test_fields_are_checked_by_kind(self):
        text = "Anteil {share} Prozent am {promised_on} wegen {exclusion}"
        entered = {"share": "50", "promised_on": "2026-02-01", "exclusion": "a"}
        choices = {"exclusion": {"a": "Vorsatz."}}
        self.assertEqual(templates.render(text + ".", entered, {}, choices), "Anteil 50 Prozent am 2026-02-01 wegen Vorsatz.")
        for change in ({"share": "0"}, {"share": "100"}, {"share": "5,5"}, {"promised_on": "1.2.2026"}, {"promised_on": "20260201"}, {"exclusion": "b"}, {"more": "x"}):
            with self.subTest(change), self.assertRaises(ValueError):
                templates.render(text, entered | change, {}, choices)
        with self.assertRaisesRegex(ValueError, "genau die Angaben"):
            templates.render(text, {"share": "50"}, {}, choices)

    def test_values_cannot_insert_further_placeholders(self):
        self.assertEqual(templates.render("Es fehlt: {missing}.", {"missing": "{limit}"}, {"limit": "1 EUR"}, {}), "Es fehlt: {limit}.")


class ClaimPreparationTests(DecisionCase):
    def suggested(self, claim, key="1"):
        target = next(item for item in reasons.of_claim(claim["id"])["targets"] if item["key"] == key)
        return [item["code"] for item in target["suggestions"]]

    def choose(self, claim, code, outcome="full", amount="80.50", **fields):
        return self.decide(claim, self.entry(claim, outcome=outcome, amount=amount, reason=reasons.pick(reasons.of_claim(claim["id"]), code, **fields)))

    def test_every_claim_has_a_preparation_before_anyone_decides(self):
        claim = self.report()
        case = reasons.of_claim(claim["id"])
        self.assertEqual((case["claim_id"], case["policy_id"], [target["key"] for target in case["targets"]]), (claim["id"], self.pid, ["1"]))
        self.assertIn({"label": "Schadentag", "value": self.day(100)}, case["facts"])
        self.assertEqual(self.count("case_preparations"), 0)

    def test_customer_texts_are_only_counted(self):
        claim = self.report(text="Geheimer Hergang", claimant="Tante Erna")
        case = json.dumps(reasons.of_claim(claim["id"]), ensure_ascii=False)
        self.assertNotIn("Geheimer Hergang", case)
        self.assertNotIn("Tante Erna", case)

    def test_suggestions_follow_the_state_of_the_case(self):
        self.assertIn("claim-covered", self.suggested(self.report(estimated_amount="80.50")))
        high = self.reviewed(day=99, estimated_amount="99999999")
        # Solange die Leistung offen ist, gibt es keinen Vorschlag, sondern die Aufforderung, sie zu bestätigen.
        self.assertEqual(self.suggested(high), [])
        self.assertIn("ist offen", reasons.of_claim(high["id"])["targets"][0]["questions"][0])
        self.assertEqual(self.suggested(self.confirmed(high))[0], "claim-limit")
        early = self.report(day=-1)
        self.assertIn("claim-no-cover", self.suggested(early))
        self.assertNotIn("claim-covered", self.suggested(early))
        for target in reasons.of_claim(early["id"])["targets"]:
            self.assertLessEqual(len(target["suggestions"]), 3)
            self.assertTrue(all(item["why"] and item["favour"] in ("customer", "insurer", "neutral") for item in target["suggestions"]))

    def test_chosen_reason_reaches_the_customer_and_is_stored_with_its_basis(self):
        claim = self.choose(self.reviewed(estimated_amount="80.50"), "claim-covered")
        decision = claim["items"][0]["decision"]
        self.assertIn("Ihr Tarif deckt diesen Schaden", decision["reason"])
        self.assertNotIn("{", decision["reason"])
        self.assertIn(decision["reason"], self.letters()[-1]["content"])
        self.assertEqual((claim["decisions"][-1]["basis"]["code"], claim["decisions"][-1]["basis"]["version"], claim["decisions"][-1]["basis"]["suggested"]), ("claim-covered", 1, 1))
        case, = self.rows("SELECT * FROM case_preparations")
        chosen, = self.rows("SELECT * FROM case_reasons")
        self.assertEqual((case["claim_id"], case["origin"], case["ruleset"], case["recorded_by"]), (claim["id"], "rules", "case-preparation-demo-v1", "anna"))
        self.assertEqual((chosen["text"], chosen["missing"], chosen["preparation_id"]), (decision["reason"], None, case["id"]))
        self.assertIn("claim-covered", case["suggestions"])

    def test_a_reason_that_was_not_suggested_is_possible_and_marked(self):
        claim = self.choose(self.reviewed(), "claim-not-liable", "rejected", None, explanation="Ein Dritter war es.")
        self.assertEqual(claim["decisions"][-1]["basis"]["suggested"], 0)
        self.assertIn("Ein Dritter war es", claim["decisions"][-1]["reason"])

    def test_wrong_choices_store_nothing(self):
        claim = self.reviewed()
        case = reasons.of_claim(claim["id"])
        good = reasons.pick(case, "claim-covered")
        for bad in (dict(good, version=2), dict(good, version="1"), dict(good, code="unbekannt"), dict(good, fields={"evidence": "x"}), dict(good, text="Eigener Text"),
                    reasons.pick(case, "claim-no-benefit"), reasons.pick(case, "claim-no-cover"), reasons.pick(case, "advance-proven", evidence="x"),
                    {"code": None, "text": "Ohne Lücke"}, reasons.free("Text", " "), reasons.free(" "), reasons.free("x" * 1001), None, [], "Text"):
            with self.subTest(bad), self.assertRaises(ValueError):
                store.decide_claim(claim["id"], [self.entry(claim, reason=bad)], case["fingerprint"], "anna")
        self.assertEqual([self.count(name) for name in ("claim_decisions", "case_preparations", "case_reasons")], [0, 0, 0])

    def test_a_changed_case_needs_a_new_look(self):
        claim = self.reviewed()
        seen = reasons.of_claim(claim["id"])["fingerprint"]
        entry = self.entry(claim, reason=reasons.free())
        self.item(claim)
        with self.assertRaisesRegex(ValueError, "hat sich geändert"):
            store.decide_claim(claim["id"], [entry], seen, "anna")
        for missing in (None, "", 7):
            with self.assertRaisesRegex(ValueError, "nennt die Aufbereitung"):
                store.decide_claim(claim["id"], [entry], missing, "anna")
        self.assertEqual(self.count("claim_decisions"), 0)

    def test_customer_never_sees_preparation_or_basis(self):
        claim = self.choose(self.reviewed(), "claim-covered")
        answer = request(f"/api/customer/claims/{claim['id']}", user=dict(USERS["customer"], customer_id=self.ada)).json()["claim"]
        self.assertFalse({"preparation", "decisions"} & set(answer))
        self.assertNotIn("claim-covered", json.dumps(answer))

    def test_free_text_becomes_a_gap_and_disappears_with_the_contract(self):
        claim = self.reviewed()
        self.decide(claim, self.entry(claim, reason=reasons.free("Tante Erna war es", "Verwandte")))
        gap, = store.reason_overview()["gaps"]
        self.assertEqual((gap["claim_id"], gap["text"], gap["missing"]), (claim["id"], "Tante Erna war es", "Verwandte"))
        with closing(store.open_store()) as db, db:
            inventory.erase(db, inventory.subject(db, [self.ada], self.pid), ("contract",))
        left = str([self.rows(f"SELECT * FROM {name}") for name in ("case_preparations", "case_reasons", "case_reason_reviews")])
        self.assertNotIn("Erna", left)
        self.assertNotIn("Verwandte", left)
        self.assertEqual(store.reason_overview()["gaps"], [])


class TerminationPreparationTests(InsurerCase):
    def test_proposal_carries_the_preparation(self):
        self.default()
        self.propose()
        with self.on(40):
            case = store.list_proposals(self.day(40))[0]["preparation"]
            self.assertEqual(case, reasons.of_contract(self.pid))
            suggestions = case["targets"][0]["suggestions"]
            self.assertEqual(suggestions[0]["code"], "default-unpaid")
            self.assertIn("customer", {item["favour"] for item in suggestions})
            reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "eva", reasons.pick(case, "default-unpaid"))
        letter = self.rows("SELECT content FROM documents ORDER BY rowid DESC")
        text, = {row["text"] for row in self.rows("SELECT text FROM case_reasons")}
        self.assertTrue(any(f"Begründung: {text}" in row["content"] for row in letter))

    def test_reason_must_belong_to_the_event(self):
        self.default()
        with self.on(40):
            wrong = reasons.pick(reasons.of_contract(self.pid), "ordinary-term")
            with self.assertRaisesRegex(ValueError, "gibt es für dieses Ergebnis nicht"):
                reasons.insurer_cancel(self.pid, "payment_default", self.day(44), "eva", wrong)
        self.assertEqual(self.rows("SELECT * FROM case_reasons"), [])

    def test_rejecting_a_proposal_names_a_reason(self):
        self.default()
        self.propose()
        with self.on(40):
            chosen = reasons.pick(reasons.of_contract(self.pid), "keep-payment-promised", promised_on=self.day(50))
            reasons.reject_proposal(self.pid, chosen, "eva")
        entry, = self.rows("SELECT event_code, outcome, text FROM case_reasons")
        self.assertEqual((entry["event_code"], entry["outcome"]), ("termination_proposal_rejection", "kept"))
        self.assertIn(self.day(50), entry["text"])


class CatalogTests(DecisionCase):
    def released(self, code):
        return [(item["version"], item["state"]) for item in store.reason_overview()["reasons"] if item["code"] == code]

    def test_only_released_reasons_can_be_chosen(self):
        claim = self.reviewed()
        proposal = store.propose_reason(NEW, "anna")
        self.assertNotIn(NEW["code"], {item["code"] for item in reasons.of_claim(claim["id"])["reasons"]})
        store.release_reason(proposal["id"], "eva")
        chosen = reasons.pick(reasons.of_claim(claim["id"]), NEW["code"], explanation="Drei Jahre danach.")
        claim = self.decide(claim, self.entry(claim, outcome="rejected", reason=chosen))
        self.assertIn("Drei Jahre danach", claim["decisions"][-1]["reason"])

    def test_new_version_replaces_the_old_and_keeps_past_wording(self):
        claim = self.reviewed()
        claim = self.decide(claim, self.entry(claim, reason=reasons.pick(reasons.of_claim(claim["id"]), "claim-covered")))
        before = claim["decisions"][-1]["reason"]
        old = reasons.pick(reasons.of_claim(claim["id"]), "claim-covered")
        values = {key: next(item for item in demo_catalog.REASONS if item["code"] == "claim-covered")[key] for key in NEW}
        proposal = store.propose_reason(values | {"text": "Neue Worte zu „{coverage}“."}, "anna")
        self.assertEqual(self.released("claim-covered"), [(2, "proposed"), (1, "released")])
        store.release_reason(proposal["id"], "eva")
        self.assertEqual(self.released("claim-covered"), [(2, "released"), (1, "superseded")])
        self.assertEqual(store.claim_details(claim["id"])["decisions"][-1]["reason"], before)
        with self.assertRaisesRegex(ValueError, "nicht mehr"):
            self.decide(claim, self.entry(claim, amount="70", reason=old))
        store.retire_reason(proposal["id"], "Unklar", "eva")
        # Eine abgelöste Fassung lebt nicht wieder auf.
        self.assertEqual(self.released("claim-covered"), [(2, "retired"), (1, "superseded")])

    def test_order_of_steps_is_enforced(self):
        proposal = store.propose_reason(NEW, "anna")
        with self.assertRaisesRegex(ValueError, "wartet schon"):
            store.propose_reason(NEW, "anna")
        with self.assertRaisesRegex(ValueError, "nicht möglich"):
            store.retire_reason(proposal["id"], "Nein", "eva")
        with self.assertRaises(ValueError):
            store.reject_reason(proposal["id"], " ", "eva")
        store.reject_reason(proposal["id"], "Zu ungenau", "eva")
        with self.assertRaisesRegex(ValueError, "nicht möglich"):
            store.release_reason(proposal["id"], "eva")
        with self.assertRaisesRegex(ValueError, "letzten Fassung"):
            store.propose_reason(NEW, "anna")
        with self.assertRaisesRegex(ValueError, "anderen Vorgang"):
            store.propose_reason(NEW | {"outcome": "partial"}, "anna")
        with self.assertRaises(store.UnknownReason):
            store.release_reason(9999, "eva")

    def test_a_gap_is_closed_once_and_never_copied(self):
        claim = self.reviewed("property_damage", "property_damage")
        self.decide(claim, *(self.entry(claim, number, reason=reasons.free("Ein eigener Satz", "Etwas fehlt")) for number in (1, 2)))
        first, second = (gap["id"] for gap in store.reason_overview()["gaps"])
        proposal = store.propose_reason(NEW, "anna", first)
        self.assertNotIn("Ein eigener Satz", proposal["text"])
        store.dismiss_reason_gap(second, "Einzelfall", "anna")
        for number in (first, second, 9999, True):
            with self.subTest(number), self.assertRaises(store.UnknownReason):
                store.dismiss_reason_gap(number, "Noch einmal", "anna")
        with closing(store.open_store()) as db:
            self.assertEqual(journal.gap_states(db), {first: "proposed", second: "dismissed"})

    def test_entries_are_final(self):
        claim = self.reviewed()
        self.decide(claim, self.entry(claim, reason=reasons.free()))
        with closing(store.open_store()) as db:
            for sql in ("UPDATE decision_reasons SET text = 'x'", "DELETE FROM decision_reasons", "DELETE FROM decision_reason_states", "DELETE FROM case_reasons",
                        "UPDATE case_reasons SET outcome = 'rejected'", "DELETE FROM case_preparations"):
                with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)

    def test_roles_and_routes(self):
        base, clerk = "/api/internal/decision-reasons", USERS["internal"]
        for user in (USERS["customer"], USERS["technical"]):
            self.assertEqual(request(base, user=user).status, 403)
        self.assertFalse(request(base, user=clerk).json()["can_decide"])
        self.assertTrue(request(base, user=LAWYER).json()["can_decide"])
        number = request(base, NEW, clerk).json()["reason"]["id"]
        for action, body in (("release", {}), ("reject", {"note": "Nein"}), ("retire", {"note": "Nein"})):
            self.assertEqual(request(f"{base}/{number}/{action}", body, clerk).status, 403, action)
        self.assertEqual(request(f"{base}/{number}/release", {}, LAWYER).json()["reason"]["state"], "released")
        self.assertEqual(request(f"{base}/{number}/retire", {"note": "Überholt"}, LAWYER).json()["reason"]["state"], "retired")
        self.assertEqual(request(f"{base}/9999/release", {}, LAWYER).status, 404)
        self.assertEqual(request(f"{base}/gaps/9999/dismiss", {"note": "x"}, clerk).status, 404)
        self.assertEqual(request(base, NEW | {"extra": 1}, clerk).status, 400)


if __name__ == "__main__":
    unittest.main()
