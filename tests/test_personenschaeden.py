"""Gesundheitsakte, Großschäden, Renten und Sachverständige, siehe docs/schaden/personenschaeden-renten.md."""
import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from api_client import Handler, USERS, request
import large_loss
from file_samples import pdf
from test_datenschutz import PrivacyCase
from injury_case import BASE, IBAN, INTERNAL, STAFF, TODAY, InjuryCase, ahead
from backend.api import routes
from backend.database import annuity_store, applications as store, claim_store, expert_store, governance_store, health_store, injury_store, large_loss_store, paths, sanctions_store, worklist_store
from backend.database.store import open_store
from backend.jobs import daily
from backend.modules.claims import decisions, repository
from backend.modules.injuries import annuities, experts, large_losses


class HealthFileTests(InjuryCase):
    def log(self):
        return [(entry["recorded_by"], entry["action"], entry["outcome"]) for entry in reversed(health_store.access_log())]

    def consent(self, claim, scope="general", source="Klinik am See"):
        health_store.add_consent(claim["id"], 1, scope, source, str(TODAY), str(TODAY), "anna")
        return health_store.read(claim["id"], 1, "anna")["consents"][-1]["id"]

    def test_only_admitted_and_responsible_people_read_the_file(self):
        claim = self.file()
        health_store.add_entry(claim["id"], 1, "injury", "Bruch des Unterarms", "anna")
        self.assertEqual([entry["content"] for entry in health_store.read(claim["id"], 1, "anna")["entries"]], ["Bruch des Unterarms"])
        self.admit("bernd")
        for person in ("bernd", "carla", "lena"):  # Zugelassen ohne Zuständigkeit, nicht zugelassen, Geschäftsleitung
            with self.subTest(person), self.assertRaises(health_store.Refused):
                health_store.read(claim["id"], 1, person)
        self.assertEqual(self.log(), [("anna", "open", "allowed"), ("anna", "entry", "allowed"), ("anna", "read", "allowed"),
                                      ("bernd", "read", "refused"), ("carla", "read", "refused"), ("lena", "read", "refused")])

    def test_every_action_on_a_foreign_file_is_refused_and_logged(self):
        claim = self.file()
        number, before = self.consent(claim), len(self.log())
        attempts = (lambda: health_store.add_entry(claim["id"], 1, "other", "x", "carla"), lambda: health_store.add_consent(claim["id"], 1, "single", "Praxis", str(TODAY), str(TODAY), "carla"),
                    lambda: health_store.withdraw_consent(claim["id"], 1, number, "Brief", "carla"), lambda: health_store.set_member(claim["id"], 1, "carla", "granted", "Vertretung", "carla"),
                    lambda: health_store.add_document(claim["id"], 1, None, "befund.pdf", pdf(), "carla"), lambda: health_store.download(claim["id"], 1, "fremd", "carla"),
                    lambda: health_store.require_releasable(claim["id"], 1, [], "carla"))
        for attempt in attempts:
            with self.assertRaises(health_store.Refused):
                attempt()
        self.assertEqual([entry[2] for entry in self.log()[before:]], ["refused"] * len(attempts))

    def test_opening_needs_admission_review_and_an_injury(self):
        claim = self.injury("property_damage")
        with self.assertRaises(health_store.Refused):
            health_store.open_case(claim["id"], 1, "anna")
        self.admit("anna", "bernd")
        with self.assertRaisesRegex(ValueError, "selbst in Prüfung"):
            health_store.open_case(claim["id"], 1, "bernd")
        with self.assertRaisesRegex(ValueError, "Personenschaden"):
            health_store.open_case(claim["id"], 2, "anna")
        health_store.open_case(claim["id"], 1, "anna")
        with self.assertRaisesRegex(ValueError, "schon eine"):
            health_store.open_case(claim["id"], 1, "anna")

    def test_management_admits_others_but_never_itself(self):
        for person, outcome, error in (("lena", "admitted", "eigene"), ("fremd", "admitted", "kein aktives Konto"), ("anna", "ended", "nicht zugelassen"), ("anna", "x", "wählen")):
            with self.subTest(person=person, outcome=outcome), self.assertRaisesRegex(ValueError, error):
                health_store.admit(person, outcome, "Grund", "lena", STAFF)
        self.admit("anna")
        with self.assertRaisesRegex(ValueError, "schon zugelassen"):
            self.admit("anna")

    def test_end_of_admission_closes_every_file_at_once(self):
        claim = self.file()
        health_store.admit("anna", "ended", "Wechsel", "lena", STAFF)
        with self.assertRaises(health_store.Refused):
            health_store.read(claim["id"], 1, "anna")
        case, = [item for item in worklist_store.overview()["cases"] if item["kind"] == "health-file"]
        self.assertIn(claim["number"], case["title"])
        # Die Geschäftsleitung trägt eine andere Person ein und liest selbst weiterhin nichts.
        self.admit("bernd")
        with self.assertRaisesRegex(ValueError, "Sich selbst"):
            health_store.set_member(claim["id"], 1, "lena", "granted", "Vertretung", "lena", management=True)
        health_store.set_member(claim["id"], 1, "bernd", "granted", "Nachfolge", "lena", management=True)
        self.assertEqual(health_store.read(claim["id"], 1, "bernd")["members"], ["bernd"])
        with self.assertRaises(health_store.Refused):
            health_store.read(claim["id"], 1, "lena")

    def test_documents_of_others_need_a_valid_consent(self):
        claim = self.file()
        with self.assertRaisesRegex(ValueError, "Diese Einwilligung gibt es nicht"):
            health_store.add_document(claim["id"], 1, 7, "befund.pdf", pdf(), "anna")
        general, single = self.consent(claim), self.consent(claim, "single", "Praxis West")
        health_store.add_document(claim["id"], 1, single, "a.pdf", pdf(b"a"), "anna")
        with self.assertRaisesRegex(ValueError, "nur für eine Anfrage"):
            health_store.add_document(claim["id"], 1, single, "b.pdf", pdf(b"b"), "anna")
        health_store.add_document(claim["id"], 1, general, "b.pdf", pdf(b"b"), "anna")
        health_store.withdraw_consent(claim["id"], 1, general, "Brief", "anna")
        with self.assertRaisesRegex(ValueError, "widerrufen"):
            health_store.add_document(claim["id"], 1, general, "c.pdf", pdf(b"c"), "anna")
        health_store.add_document(claim["id"], 1, None, "c.pdf", pdf(b"c"), "anna")
        with self.assertRaisesRegex(ValueError, "bereits gespeichert"):
            health_store.add_document(claim["id"], 1, None, "d.pdf", pdf(b"c"), "anna")
        with health_store.writing() as db, self.assertRaisesRegex(sqlite3.IntegrityError, "Ohne gültige Einwilligung"):
            db.execute("""INSERT INTO health_documents (id, case_id, origin, consent_id, file_name, media_type, size, sha256, content, ruleset, recorded_by, recorded_at)
                          VALUES ('x', 1, 'provider', ?, 'x', 'x', 1, 'x', x'00', 'x', 'x', 'x')""", (general,))

    def test_consent_requires_information_before_it(self):
        claim = self.file()
        for informed, given in ((str(TODAY), ahead(-1)), (str(TODAY), ahead(1))):
            with self.subTest(given=given), self.assertRaisesRegex(ValueError, "vor ihrer Einwilligung"):
                health_store.add_consent(claim["id"], 1, "general", "Klinik", informed, given, "anna")

    def test_a_rejected_file_is_not_stored(self):
        claim = self.file()
        with patch.object(health_store.file_checks, "check", return_value=("blocked", "Enthält Programmcode.", None)), self.assertRaisesRegex(ValueError, "Programmcode"):
            health_store.add_document(claim["id"], 1, None, "a.pdf", pdf(), "anna")
        self.assertEqual(health_store.read(claim["id"], 1, "anna")["documents"], [])

    def test_health_data_stays_in_its_own_database(self):
        claim = self.file()
        health_store.add_entry(claim["id"], 1, "injury", "Zweifacher Wadenbeinbruch", "anna")
        for path in paths.data_dir().glob("*.db*"):
            if not path.name.startswith("health.db"):
                self.assertNotIn("Wadenbein".encode(), path.read_bytes(), path.name)
        self.assertEqual(paths.health_path().stat().st_mode & 0o077, 0)
        self.assertNotIn("Wadenbein", json.dumps([injury_store.of_claim(claim["id"], "anna"), injury_store.overview("lena", True), store.claim_details(claim["id"])], default=str))

    def test_entries_cannot_be_changed(self):
        claim = self.file()
        health_store.add_entry(claim["id"], 1, "injury", "Text", "anna")
        for table in ("health_entries", "health_access", "health_staff", "health_members"):
            with self.subTest(table), health_store.writing() as db, self.assertRaises(sqlite3.IntegrityError):
                db.execute(f"UPDATE {table} SET recorded_by = 'x'")


class LargeLossTests(InjuryCase):
    def test_more_than_the_limit_needs_management(self):
        claim = self.reviewed()
        self.assertEqual(self.decide(claim, self.entry(claim, amount="50000"))["status"], "decided")
        with self.assertRaisesRegex(ValueError, "Über 50000.00 EUR entscheiden zwei Personen der Geschäftsleitung. Ihre Zustimmung fehlt"):
            self.redecide(claim, "full", "50000.01")
        large_loss_store.submit(claim["id"], "60000", "Teures Gemälde", "anna")
        with self.assertRaisesRegex(ValueError, "fehlt noch"):
            self.redecide(claim, "full", "60000")
        large_loss.adopt(claim["id"])
        with self.assertRaisesRegex(ValueError, "bis 60000.00 EUR"):
            self.redecide(claim, "full", "60000.01")
        claim = self.redecide(claim, "full", "60000")
        self.assertEqual(self.approve(self.propose(claim))["status"], "closed")

    def test_all_items_count_together_and_a_reduction_is_always_possible(self):
        claim = self.reviewed("property_damage", "property_damage")
        claim = self.decide(claim, self.entry(claim, amount="30000"))
        with self.assertRaisesRegex(ValueError, "60000.00 EUR"):
            self.decide(claim, self.entry(claim, 2, amount="30000"))
        self.allow(claim, "60000")
        claim = self.decide(claim, self.entry(claim, 2, amount="30000"))
        with patch.object(large_losses, "approved", return_value=large_losses.ZERO):
            self.assertEqual(self.decide(claim, self.entry(claim, 2, amount="25000"))["items"][1]["decision"]["amount"], "25000.00")

    def test_a_court_decides_but_payment_waits(self):
        claim = self.reviewed()
        with closing(open_store()) as db, db:
            decided = decisions.for_judgment(claim["items"], {claim["items"][0]["id"]}, {"1": "70000"}, "70000", "Urteil", partial=False)
            claim_store.decide(db, repository.get(db, claim["id"]), decided, "anna", store.clock.utc_now(), judged=True)
        claim = self.propose(store.claim_details(claim["id"]))
        with self.assertRaisesRegex(ValueError, "Großschaden"):
            self.approve(claim)
        self.allow(claim, "70000")
        self.assertEqual(self.approve(claim)["status"], "closed")

    def test_submission_rules(self):
        claim = self.reviewed()
        for up_to, actor, error in (("50000", "anna", "über 50000.00"), ("60000", "bernd", "selbst in Prüfung"), ("x", "anna", "Zahl")):
            with self.subTest(up_to=up_to, actor=actor), self.assertRaisesRegex(ValueError, error):
                large_loss_store.submit(claim["id"], up_to, "Grund", actor)
        large_loss_store.submit(claim["id"], "60000", "Grund", "anna")
        with self.assertRaisesRegex(ValueError, "wartet schon"):
            large_loss_store.submit(claim["id"], "70000", "Grund", "anna")
        resolution, = governance_store.overview()["resolutions"]
        self.assertEqual(resolution["kind"], "large_loss")
        self.assertIn(claim["number"], resolution["content"])

    def test_general_proposal_route_rejects_this_kind(self):
        answer = request("/api/internal/governance/resolutions", {"kind": "large_loss", "title": "x", "content": "x"}, INTERNAL["anna"])
        self.assertEqual(answer.status, 400)


class AnnuityTests(InjuryCase):
    def test_three_people_then_the_daily_job_pays(self):
        claim = self.injury()
        item = self.annuity(claim)
        self.assertEqual((item["state"], item["amount"]), ("proposed", "300.00"))
        with self.assertRaisesRegex(ValueError, "Vorher bestätigt"):
            self.decide_open(item)
        item = self.reserve(item)
        for actor, error in (("anna", "zweite Person"), ("vera", "gibt die Rente nicht frei")):
            with self.subTest(actor), self.assertRaisesRegex(ValueError, error):
                self.decide_open(item, actor=actor)
        item = self.decide_open(item)
        self.assertEqual((item["state"], item["next_due"], item["review_due"]), ("running", str(TODAY), annuities.after(str(TODAY), 12)))
        run = daily.run_annuities()
        self.assertEqual((run["checked"], run["created"], run["failed"]), (1, 1, 0))
        self.assertEqual(daily.run_annuities()["checked"], 0)
        order, = self.rows("SELECT * FROM payment_orders")
        self.assertEqual((order["kind"], order["recipient"], order["amount"], order["iban"]), ("annuity", "Nora Nachbarin", "300.00", IBAN))
        self.assertEqual(self.annuities(claim)[0]["reserve"]["remaining"], "8700.00")
        letter = self.letters()[-1]
        self.assertIn("Rente von 300.00 EUR", letter["content"])
        self.assertNotIn("Nora", letter["content"])

    def test_only_the_appointed_actuary_confirms_the_reserve(self):
        item = self.annuity(self.injury())
        with self.assertRaisesRegex(ValueError, "Versicherungsmathematik bestellt"):
            annuity_store.confirm_reserve(item["id"], "9000", "Tafel", "bernd")
        other = self.annuity(self.review(self.injury(day=101), "vera"), actor="vera")
        with self.assertRaisesRegex(ValueError, "nicht selbst die Rückstellung"):
            self.reserve(other)

    def test_arrears_change_and_end(self):
        claim = self.injury()
        item = self.running(claim, starts_on=claim["occurred_on"])
        count = len(list(annuities.due_days(claim["occurred_on"], str(TODAY))))
        self.assertGreater(count, 1)
        self.assertEqual(annuity_store.pay_due(), (count, count, 0))
        item, = self.annuities(claim)
        with self.assertRaisesRegex(ValueError, "frühestens ab der nächsten offenen Rate"):
            annuity_store.change(item["id"], "change", "Mehr Bedarf", "anna", "150", IBAN, str(TODAY))
        item = annuity_store.change(item["id"], "change", "Mehr Bedarf", "anna", "150", IBAN, item["next_due"])
        self.assertEqual(item["amount"], "300.00")  # Ohne Freigabe gilt die bisherige Rente.
        with self.assertRaisesRegex(ValueError, "wartet schon"):
            annuity_store.change(item["id"], "end", "Erwerbsfähig", "anna", ends_on=ahead(200))
        item = self.decide_open(self.reserve(item))
        self.assertEqual((item["amount"], annuities.rate(item, item["next_due"])["amount"], annuities.rate(item, str(TODAY))["amount"]), ("450.00", "450.00", "300.00"))
        item = self.decide_open(annuity_store.change(item["id"], "end", "Erwerbsfähig", "anna", ends_on=annuities.before(item["next_due"])))
        self.assertEqual((item["state"], item["next_due"], annuities.open_rates(item, ahead(400))), ("running", None, []))

    def test_rejected_annuity_pays_nothing(self):
        claim = self.injury()
        item = self.annuity(claim)
        with self.assertRaisesRegex(ValueError, "Begründung"):
            self.decide_open(item, "rejected")
        self.assertEqual(self.decide_open(item, "rejected", "Gutachten fehlt")["state"], "rejected")
        self.assertEqual(annuity_store.pay_due(), (0, 0, 0))

    def test_capital_counts_for_the_large_loss_and_the_coverage_limit(self):
        claim = self.injury()
        item = self.reserve(self.annuity(claim), "60000")
        with self.assertRaisesRegex(ValueError, "Großschaden"):
            self.decide_open(item)
        self.allow(claim, "60000")
        self.assertEqual(self.decide_open(item)["state"], "running")
        with self.assertRaisesRegex(ValueError, "60080.50 EUR"):
            self.decide(claim, self.entry(claim))
        item = self.reserve(self.annuity(claim), "9999999")
        self.allow(claim, "99000000")
        with self.assertRaisesRegex(ValueError, "Leistungsgrenze"):
            self.decide_open(item)

    def test_later_decisions_respect_the_cover_used_by_an_annuity(self):
        claim = self.injury("personal_injury")
        item = self.reserve(self.annuity(claim), "9999000")
        self.allow(claim, "99000000")
        self.decide_open(item)
        with self.assertRaisesRegex(ValueError, "Mit den Renten überschreiten"):
            self.decide(claim, self.entry(claim, 2, amount="1000.01"))
        claim = self.decide(claim, self.entry(claim, 2, amount="1000"))
        self.assertEqual(claim["items"][1]["decision"]["amount"], "1000.00")

    def test_invalid_proposals_store_nothing(self):
        claim, other = self.injury("property_damage"), self.reviewed(day=-1)
        propose = lambda found, **more: annuity_store.propose(**{"claim_id": found["id"], "position": 1, "recipient_name": "Nora", "iban": IBAN, "monthly": "100", "starts_on": str(TODAY),
                                                                 "ends_on": None, "reason": "Grund", "actor": "anna", **more})
        for found, more, error in ((claim, {"position": 2}, "versicherten Personenschaden"), (other, {}, "versicherten Personenschaden"), (claim, {"actor": "bernd"}, "selbst in Prüfung"),
                                   (claim, {"iban": "DE00"}, "IBAN"), (claim, {"monthly": "0"}, "über null"), (claim, {"starts_on": ahead(500)}, "höchstens einem Jahr"),
                                   (claim, {"ends_on": ahead(20)}, "letzte Tag eines solchen Zeitraums"), (claim, {"reason": " "}, "Begründung"), (claim, {"starts_on": "morgen"}, "Datum")):
            with self.subTest(more=more), self.assertRaisesRegex(ValueError, error):
                propose(found, **more)
        self.assertEqual(self.count("annuities"), 0)

    def test_review_needs_a_recent_proof_of_life_and_changes_nothing(self):
        item = self.running()
        for alive, following, error in ((ahead(-91), ahead(300), "90 Tage"), (ahead(1), ahead(300), "90 Tage"), (str(TODAY), ahead(400), "spätestens nach 12")):
            with self.subTest(alive=alive), self.assertRaisesRegex(ValueError, error):
                annuity_store.review(item["id"], alive, "unchanged", "Geprüft", following, "anna")
        found = annuity_store.review(item["id"], str(TODAY), "adjust", "Mehr Bedarf", ahead(300), "anna")
        self.assertEqual((found["review_due"], found["amount"], found["state"]), (ahead(300), "300.00", "running"))

    def test_overdue_review_is_reported_and_payment_continues(self):
        item = self.running()
        later = annuities.after(str(TODAY), 13)
        with self.at(later):
            case, = [entry for entry in worklist_store.overview()["cases"] if entry["key"] == f"{item['id']}-review"]
            self.assertEqual(case["due_on"], item["review_due"])
            self.assertEqual(annuity_store.pay_due()[1:], (5, 0))

    def test_sanctions_hit_holds_only_this_rate(self):
        self.running()
        with patch.object(sanctions_store, "require_clear", side_effect=ValueError("Treffer")), patch("builtins.print"):
            self.assertEqual(annuity_store.pay_due(), (1, 0, 1))
        self.assertEqual((self.count("annuity_payments"), self.count("payment_orders")), (0, 0))
        self.assertEqual(annuity_store.pay_due(), (1, 1, 0))

    def test_database_enforces_people_and_orders(self):
        item = self.annuity(self.injury())
        decision = item["open_decision"]["id"]
        other = self.running(self.injury(day=101))
        with closing(open_store()) as db:
            for sql, error in ((f"INSERT INTO annuity_approvals (decision_id, outcome, recorded_by, recorded_at, effective_at) VALUES ({decision}, 'approved', 'bernd', '2026-01-01', '2026-01-01')", "reserve"),
                               (f"INSERT INTO annuity_approvals (decision_id, outcome, recorded_by, recorded_at, effective_at) VALUES ({decision}, 'approved', 'anna', '2026-01-01', '2026-01-01')", "second person"),
                               (f"INSERT INTO annuity_payments (id, annuity_id, decision_id, due_on, amount, currency, ruleset, recorded_by, recorded_at, effective_at) VALUES ('x', {item['id']}, {decision}, '2026-01-01', '1', 'EUR', 'x', 'x', '2026-01-01', '2026-01-01')", "not approved"),
                               (f"INSERT INTO annuity_payments (id, annuity_id, decision_id, due_on, amount, currency, ruleset, recorded_by, recorded_at, effective_at) VALUES ('x', {other['id']}, {decision + 1}, '2026-01-01', '1', 'EUR', 'x', 'x', '2026-01-01', '2026-01-01')", "payment order"),
                               ("DELETE FROM annuities", "final"), ("UPDATE annuity_decisions SET amount = '1'", "final")):
                with self.subTest(error=error, sql=sql[:40]):
                    db.execute("BEGIN")
                    if error == "not approved":  # Ohne die zweite Sperre, damit nur diese greift.
                        db.execute("DROP TRIGGER annuity_payments_ordered")
                    with self.assertRaisesRegex(sqlite3.IntegrityError, error):
                        db.execute(sql)
                    db.rollback()

    def test_a_running_annuity_blocks_erasure(self):
        self.running()
        with closing(open_store()) as db:
            self.assertTrue(annuities.running(db, self.pid, str(TODAY)))
            self.assertEqual(annuities.last_record(db, self.pid), str(TODAY))
            self.assertFalse(annuities.running(db, "fremd", str(TODAY)))


class ExpertTests(InjuryCase):
    def test_rule_selects_the_least_busy_unrelated_expert(self):
        self.expert("Nora Nachbarin Gutachten")
        self.expert("Büro Süd", "building")
        claim = self.confirmed(self.reviewed("property_damage", "property_damage", claimant="Nora Nachbarin"))
        with self.assertRaisesRegex(ValueError, "keine geeignete Stelle"):
            self.commission(claim)
        self.expert("Büro Nord")
        self.expert("Büro West")
        first, second = self.commission(claim), self.commission(claim, 2)
        self.assertEqual(len({first["expert_name"], second["expert_name"]}), 2)

    def test_the_commission_contains_only_the_released_fields(self):
        self.expert()
        claim = self.reviewed(claimant="Nora Nachbarin")
        item = self.commission(claim)
        self.assertEqual(set(item["content"]), set(experts.CONTENT))
        text = json.dumps(item["content"], ensure_ascii=False)
        for secret in (self.pid, claim["number"], "Nora", "Nachbarin", "Beim Umzug ist eine fremde"):
            self.assertNotIn(secret, text)
        self.assertEqual(item["sha256"], experts.checksum(item["content"]))

    def test_names_contacts_and_health_data_are_rejected(self):
        self.expert()
        claim = self.reviewed(claimant="Nora Nachbarin")
        customer = store.own_customer(self.ada)
        for facts, error in ((f"{customer['first_name']} ließ sie fallen", "Namen"), ("Nora war dabei", "Namen"), (f"Vertrag {self.pid}", "Vertragsnummer"), ("Bitte an a@example.invalid", "Kontaktdaten"),
                             ("Anruf unter 0170 1234567", "Kontaktdaten"), ("Die Person ist schwer verletzt", "Gesundheitsangaben")):
            with self.subTest(facts), self.assertRaisesRegex(ValueError, error):
                expert_store.preview(claim["id"], 1, self.order(facts=facts), "anna")

    def test_invalid_orders(self):
        self.expert()
        claim = self.reviewed()
        for more, error in (({"field": "x"}, "Fachgebiet"), ({"questions": []}, "Frage"), ({"questions": ["lasting"]}, "Frage"), ({"questions": [["a"]]}, "Frage"), ({"fee": "5000.01"}, "Honorar"), ({"fee": "0"}, "Honorar"),
                            ({"due_on": str(TODAY)}, "Frist"), ({"due_on": ahead(91)}, "Frist"), ({"documents": ["x"]}, "medizinisches"), ({"documents": "x"}, "Auswahl")):
            with self.subTest(more), self.assertRaisesRegex(ValueError, error):
                expert_store.preview(claim["id"], 1, self.order(**more), "anna")
        with self.assertRaisesRegex(ValueError, "seit der Vorschau geändert"):
            expert_store.commission(claim["id"], 1, self.order(), "0" * 64, "anna")
        with self.assertRaisesRegex(ValueError, "selbst in Prüfung"):
            expert_store.preview(claim["id"], 1, self.order(), "bernd")

    def test_medical_documents_need_access_and_are_noted(self):
        self.expert("Praxis Mitte", "medical")
        claim = self.file()
        health_store.add_document(claim["id"], 1, None, "befund.pdf", pdf(), "anna")
        document = health_store.read(claim["id"], 1, "anna")["documents"][0]["id"]
        order = {"field": "medical", "questions": ["lasting"], "documents": [document], "facts": "Sturz auf einer Treppe."}
        item = self.commission(claim, **order)
        self.assertEqual(item["content"]["documents"], 1)
        self.assertEqual(health_store.read(claim["id"], 1, "anna")["documents"][0]["released_for"], [item["number"]])
        other = self.review(store.claim_details(claim["id"]), "bernd")
        expert_store.record_result(item["id"], "withdrawn", None, "Zu spät", "bernd")
        self.expert("Praxis Ost", "medical")
        found = expert_store.preview(other["id"], 1, self.order(**order), "bernd")
        with self.assertRaises(health_store.Refused):
            expert_store.commission(other["id"], 1, self.order(**order), found["sha256"], "bernd")
        self.assertEqual(len(self.commissions(claim)), 1)

    def test_invoice_is_paid_once_and_only_as_agreed(self):
        self.expert()
        item = self.commission(self.reviewed())
        outcomes = []
        for before, number, amount in ((None, "R-1", "800"), ("report", "R-1", "800.01"), (None, "R-2", "790"), (None, "R-3", "1")):
            if before:
                expert_store.record_result(item["id"], "report", "contradicts", "Der Schaden ist älter.", "anna")
            expert_store.record_invoice(item["id"], number, amount, "anna")
            with closing(open_store()) as db:
                outcomes.append(experts.find(db, item["id"])["invoices"][-1]["outcome"])
        self.assertEqual(outcomes, ["refused", "refused", "paid", "refused"])
        order, = self.rows("SELECT * FROM payment_orders")
        self.assertEqual((order["kind"], order["amount"], order["recipient"]), ("expert", "790.00", "Gutachterbüro Nord"))

    def test_a_report_never_changes_the_claim(self):
        self.expert()
        claim = self.reviewed()
        item = self.commission(claim)
        expert_store.record_result(item["id"], "report", "contradicts", "Der Schaden ist älter.", "anna")
        after = store.claim_details(claim["id"])
        self.assertEqual((after["status"], after["items"][0]["decision"]), ("in_review", None))
        with self.assertRaisesRegex(ValueError, "schon fest"):
            expert_store.record_result(item["id"], "withdrawn", None, "x", "anna")

    def test_health_details_do_not_enter_the_result(self):
        self.expert()
        item = self.commission(self.reviewed())
        with self.assertRaisesRegex(ValueError, "Gesundheitsakte"):
            expert_store.record_result(item["id"], "report", "supports", "Diagnose bestätigt", "anna")

    def test_ended_experts_get_no_new_commission_and_overdue_reports_are_cases(self):
        self.expert()
        item = self.commission(self.reviewed())
        expert_store.end(1, "Vertrag beendet", "lena")
        with self.assertRaisesRegex(ValueError, "schon beendet"):
            expert_store.end(1, "Vertrag beendet", "lena")
        with self.assertRaisesRegex(ValueError, "keine geeignete Stelle"):
            self.commission(self.reviewed(day=101))
        with self.at(ahead(21)):
            case, = [entry for entry in worklist_store.overview()["cases"] if entry["kind"] == "expert"]
        self.assertEqual((case["due_on"], case["key"]), (item["due_on"], str(item["id"])))


class RouteTests(InjuryCase):
    def upload(self, path, user, data, name="befund.pdf"):
        handler = Handler(f"{BASE}{path}", None, {"Content-Type": "application/octet-stream", "X-File-Name": name, "Content-Length": str(len(data)), "Cookie": f"{routes.COOKIE}=sitzung-{user}"})
        handler.rfile.write(data), handler.rfile.seek(0)
        with patch.object(routes.auth, "session_user", lambda token: INTERNAL[user]):
            routes.handle_api_post(handler)
        return handler

    def test_health_file_over_http(self):
        with patch.object(injury_store, "suitable", return_value=list(STAFF)):
            self.assertEqual(self.call("/staff", "anna", {"person": "bernd", "outcome": "admitted", "reason": "x"}).status, 403)
            self.assertEqual(self.call("/staff", "lena", {"person": "anna", "outcome": "admitted", "reason": "Unterwiesen"}).status, 200)
        claim = self.injury()
        path = f"/claims/{claim['id']}/health/1"
        self.assertEqual(self.call(path, "anna", {}).status, 200)
        self.assertEqual(self.call(path + "/entries", "anna", {"kind": "injury", "content": "Armbruch"}).status, 200)
        self.assertEqual(self.upload(path + "/documents/0", "anna", pdf()).status, 200)
        found = self.call(path, "anna").json()["file"]
        self.assertEqual(found["entries"][0]["content"], "Armbruch")
        download = self.call(f"{path}/documents/{found['documents'][0]['id']}", "anna")
        self.assertEqual((download.status, download.wfile.getvalue()), (200, pdf()))
        for user in ("bernd", "lena"):
            self.assertEqual(self.call(path, user).status, 403, user)
        for path, status in ((f"/claims/{claim['id']}/health/2", 404), ("/claims/fremd/health/1", 404), (f"/claims/{claim['id']}/health/x", 400), ("/claims/fremd", 404)):
            self.assertEqual(self.call(path, "anna").status, status, path)
        self.assertEqual(self.call("", "anna").json()["access"], None)
        self.assertIn("refused", [entry["outcome"] for entry in self.call("", "lena").json()["access"]])

    def test_annuity_and_expert_over_http(self):
        claim = self.injury()
        answer = self.call(f"/claims/{claim['id']}/annuities", "anna", {"position": 1, "recipient_name": "Nora", "iban": IBAN, "monthly": "100", "starts_on": str(TODAY), "ends_on": None, "reason": "Gutachten"})
        item = answer.json()["claim"]["annuities"][0]
        self.assertNotIn(IBAN, answer.wfile.getvalue().decode())
        path = f"/annuities/{item['id']}"
        self.assertEqual(self.call(path + "/reserve", "vera", {"amount": "5000", "note": "Tafel"}).json(), {"claim_id": claim["id"]})
        self.assertEqual(self.call(path + "/decision", "bernd", {"decision_id": item["open_decision"]["id"], "outcome": "approved", "reason": ""}).status, 200)
        self.assertEqual(self.call(path + "/review", "anna", {"alive_on": str(TODAY), "outcome": "unchanged", "reason": "Ok", "next_on": ahead(100)}).status, 200)
        self.assertEqual(self.call(path + "/change", "anna", {"kind": "end", "reason": "Ende", "monthly": None, "iban": None, "starts_on": None, "ends_on": ahead(100)}).status, 200)
        self.assertEqual(self.call("/annuities/99/review", "anna", {"alive_on": str(TODAY), "outcome": "unchanged", "reason": "Ok", "next_on": ahead(100)}).status, 404)
        stelle = {"name": "Büro Nord", "field": "course", "contact": "Büro", "iban": IBAN, "qualification": "a", "independence": "b", "privacy": "c"}
        self.assertEqual(self.call("/experts", "anna", stelle).status, 403)
        self.assertEqual(self.call("/experts", "lena", stelle).status, 200)
        order = {"position": 1, **self.order(field="course", questions=["cause"])}
        preview = self.call(f"/claims/{claim['id']}/commissions/preview", "anna", order).json()
        found = self.call(f"/claims/{claim['id']}/commissions", "anna", dict(order, sha256=preview["sha256"])).json()["claim"]["commissions"][0]
        self.assertEqual(found["content"], preview["content"])
        self.assertEqual(self.call(f"/commissions/{found['id']}/result", "anna", {"outcome": "report", "finding": "open", "summary": "Unklar"}).status, 200)
        self.assertEqual(self.call(f"/commissions/{found['id']}/invoice", "anna", {"number": "1", "amount": "800"}).status, 200)
        self.assertEqual(self.call(f"/claims/{claim['id']}/large-loss", "anna", {"up_to": "80000", "reason": "Pflege"}).status, 200)
        self.assertEqual(self.call(f"/experts/{found['expert_id']}/end", "lena", {"reason": "Ende"}).status, 200)
        self.assertNotIn(IBAN, self.call("", "anna").wfile.getvalue().decode())

    def test_customers_cannot_reach_the_page(self):
        self.assertEqual(request(BASE, user=USERS["customer"]).status, 403)


class ErasureTests(InjuryCase):
    def test_health_file_leaves_with_the_contract(self):
        claim = self.file()
        health_store.add_entry(claim["id"], 1, "injury", "Text", "anna")
        self.assertEqual(health_store.discard_erased(), 0)
        with patch.object(health_store.erasure_journal, "contract_erased", return_value=True):
            self.assertEqual(health_store.discard_erased(), 1)
        with health_store.reading() as db:
            self.assertEqual([db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("health_cases", "health_entries", "health_members", "health_access")], [0] * 4)


class ErasureRunTests(InjuryCase, PrivacyCase):
    begins_in = -12 * 365

    def test_run_removes_every_personal_entry_and_keeps_the_figures(self):
        start = self.day(105)
        with self.at(self.day(110)):
            claim = self.file()
            health_store.add_entry(claim["id"], 1, "injury", "Wadenbeinbruch", "anna")
            item = self.annuity(claim, starts_on=start, ends_on=annuities.before(annuities.after(start, 3)))
            self.decide_open(self.reserve(item))
            annuity_store.review(item["id"], self.day(110), "unchanged", "Geheimgrund", self.day(200), "anna")
            self.assertEqual(annuity_store.pay_due()[1:], (1, 0))
            self.expert()
            order = self.commission(claim, facts="Geheimgrund", due_on=self.day(130))
            expert_store.record_result(order["id"], "report", "open", "Geheimgrund", "anna")
            expert_store.record_invoice(order["id"], "R-1", "800", "anna")
            self.decide(store.claim_details(claim["id"]), self.entry(claim, outcome="rejected", reason="Geheimgrund"))
        self.expired()
        words = ("Wadenbeinbruch", "Nora Nachbarin", "Geheimgrund", IBAN)
        self.assertEqual(self.found(*words), set(words))
        figures = ("SELECT id, kind, amount FROM payment_orders ORDER BY id", "SELECT annuity_id, due_on, amount FROM annuity_payments", "SELECT commission_id, amount, outcome FROM expert_invoices",
                   "SELECT annuity_id, amount FROM annuity_reserves")
        before = [self.rows(sql) for sql in figures]
        self.assertEqual(self.run_erasure()["failed"], 0)
        self.assertEqual(self.found(*words), set())
        self.assertEqual([self.rows(sql) for sql in figures], before)
        self.assertEqual(len(self.rows("SELECT id FROM experts")), 1)  # Geschäftspartner bleiben.


if __name__ == "__main__":
    unittest.main()
