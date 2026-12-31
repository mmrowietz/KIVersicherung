"""Prüfaufträge: Gegenstände, Entwürfe, Zitatprüfung, Freigabe, Wirkung geänderter Grundlagen und Schnittstelle für den Agenten."""
import dataclasses
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, timedelta
from unittest.mock import patch

import legal_samples as samples
from test_interpretationen import LAWYER, InterpretationCase
from backend.database import clock, legal_store
from backend.database.paths import legal_path
from backend.jobs import legal_import
from backend.modules.law_compliance_reporting.legal import reviews
from backend.modules.law_compliance_reporting.legal.register import act
from backend.processes import review_subjects

EVENT = ("event", "general:offer_creation")
PLANNED = ("event", "general:supervisory_report_draft")
WORDING = "Der Versicherer ist zur Leistung verpflichtet."
DRAFT = {"title": "Beratung per Chat", "purpose": "Fragen zum Vertrag beantworten.", "flow": "Frage erfassen.\nAntwort senden.", "decisions": "", "data": "Vertragsnummer", "replaces": None}


class ReviewCase(InterpretationCase):
    def setUp(self):
        super().setUp()
        self.law(WORDING)
        self.catalog = review_subjects.catalog()
        self.change(PLANNED, state="planned")  # Ein Stellvertreter: Zurzeit ist jeder Vorgang umgesetzt.
        changed = patch.object(review_subjects, "catalog", lambda: self.catalog)
        changed.start()
        self.addCleanup(changed.stop)

    def order(self, subject=EVENT, **changes):
        return self.send("reviews", {"kind": subject[0], "code": subject[1], "question": "Entspricht der Ablauf dem Gesetz?", "provisions": "§ 28 VVG", "on_date": clock.today()} | changes)

    def ordered(self, subject=EVENT, **changes):
        status, answer = self.order(subject, **changes)
        self.assertEqual(status, 200, answer)
        return answer["id"]

    def body(self, **changes):
        return {"point": "consequence-1", "result": "fulfilled", "statement": "Der Ablauf entspricht der Vorschrift.", "reasoning": "Die Leistung ist vorgesehen.", "uncertainty": "",
                "to_clarify": "", "provisions": [{"act": "vvg", "key": "p28", "quote": WORDING}], "interpretations": [], "replaces": None} | changes

    def find(self, review, **changes):
        return self.send(f"reviews/{review}/findings", self.body(**changes))

    def found(self, review, **changes):
        status, answer = self.find(review, **changes)
        self.assertEqual(status, 200, answer)
        return answer["id"]

    def details(self, review):
        return self.send(f"reviews/{review}")[1]

    def finding(self, review, number):
        return next(item for thread in self.details(review)["findings"] for item in thread["versions"] if item["id"] == number)

    def approve(self, review, number, user=LAWYER, reasons=None):
        return self.send(f"findings/{number}/release", {"reasons": self.finding(review, number)["reasons"] if reasons is None else reasons}, user)

    def approved(self, review, **changes):
        number = self.found(review, **changes)
        self.assertEqual(self.approve(review, number)[0], 200)
        return number

    def change(self, subject, **values):
        self.catalog = self.catalog | {subject: dataclasses.replace(self.catalog[subject], **values)}

    def assert_recheck(self, review, number, text, broken):
        item = self.finding(review, number)
        self.assertEqual((item["state"]["id"], item["broken"]), ("recheck", broken))
        self.assertIn(text, " ".join(item["reasons"]))


class SubjectTests(unittest.TestCase):
    def test_every_event_workflow_and_product_is_a_subject_without_customer_data(self):
        catalog = review_subjects.catalog()
        self.assertEqual({kind for kind, _ in catalog}, {"event", "workflow", "product"})
        self.assertEqual(catalog[EVENT].state, "implemented")
        self.assertLessEqual({subject.state for subject in catalog.values()}, {"planned", "implemented"})
        for subject in catalog.values():
            with self.subTest(subject.code):
                self.assertTrue(subject.points and all(all(point) for point in subject.points))
                self.assertEqual(len({point[0] for point in subject.points}), len(subject.points))

    def test_rules_of_the_product_are_included(self):
        points = {code: text for code, _, text in review_subjects.catalog()["product", "phv-demo:demo-3"].points}
        self.assertIn("application_withdrawal_days: 14", points["termination_terms"])
        self.assertIn("age_band", points["premium_model"])


class OrderTests(ReviewCase):
    def test_order_keeps_subject_and_wording(self):
        review = self.ordered()
        found = self.details(review)
        self.assertEqual((found["interface"], found["provisions"][0]["name"], found["provisions"][0]["text"], found["can_decide"]), ("pruefauftrag-v1", "§ 28 VVG", WORDING, False))
        points = found["review"]["subject"]["points"]
        self.assertEqual(len(points), len(self.catalog[EVENT].points))
        self.change(EVENT, points=(("trigger", "Auslöser", "Neu"),))
        self.law("Ein ganz anderer Wortlaut.")
        later = self.details(review)
        self.assertEqual((later["review"]["subject"]["points"], later["provisions"][0]["text"], later["provisions"][0]["changed"]), (points, WORDING, True))
        self.assertIn("hat sich geändert", later["review"]["outdated"])

    def test_invalid_orders(self):
        yesterday = str(date.fromisoformat(clock.today()) - timedelta(days=1))
        for changes in ({"provisions": "VVG"}, {"provisions": "§ 99 VVG"}, {"provisions": "§ 28 VVG aF"}, {"question": "kurz"}, {"on_date": "morgen"}, {"on_date": yesterday}, {"kind": "x"},
                        {"mehr": "x"}, {"code": None}):
            with self.subTest(changes):
                self.assertEqual(self.order(**changes)[0], 400)
        for subject in (("event", "general:fremd"), ("draft", "entwurf-9")):
            self.assertEqual(self.order(subject)[0], 404)
        for number in ("9", "x"):
            self.assertEqual(self.send(f"reviews/{number}")[0], 404)

    def test_drafts_keep_their_history(self):
        first = self.send("drafts", DRAFT)[1]["id"]
        review = self.ordered(("draft", "entwurf-1"))
        self.assertEqual([item["text"] for item in self.details(review)["review"]["subject"]["points"]],
                         ["Fragen zum Vertrag beantworten.", "Frage erfassen.", "Antwort senden.", "Vertragsnummer"])
        self.assertEqual(self.send("drafts", DRAFT | {"replaces": first})[1]["id"], first)  # unverändert
        second = self.send("drafts", DRAFT | {"replaces": first, "decisions": "Keine."})[1]["id"]
        self.assertEqual(self.send("drafts", DRAFT | {"replaces": first, "decisions": "Andere."})[0], 400)
        self.assertEqual(self.send("drafts", DRAFT | {"replaces": 99})[0], 404)
        for changes in ({"title": "x"}, {"flow": "kurz"}, {"data": None}, {"replaces": "1"}, {"mehr": ""}):
            self.assertEqual(self.send("drafts", DRAFT | changes)[0], 400)
        self.send("drafts", DRAFT | {"title": "Zweiter Entwurf"})
        found = self.send("reviews")[1]
        self.assertEqual([(item["code"], item["decisions"]) for item in found["drafts"]], [("entwurf-2", ""), ("entwurf-1", "Keine.")])
        self.assertEqual((found["drafts"][1]["id"], found["subjects"][0]["kind"], found["subjects"][0]["state"]), (second, "draft", "planned"))
        self.assertIn("hat sich geändert", found["reviews"][0]["outdated"])


class FindingTests(ReviewCase):
    def test_findings_need_literal_quotes_from_the_order(self):
        review = self.ordered()
        quote = lambda text, key="p28": {"provisions": [{"act": "vvg", "key": key, "quote": text}]}
        for changes in (quote("Der Versicherer ist nicht zur Leistung verpflichtet."), quote("Zweck. Zweck.", "p1"), {"provisions": []}, {"provisions": "x"}, {"provisions": [{}]},
                        {"point": "fremd"}, {"point": None}, {"result": "x"}, {"result": []}, {"statement": "kurz"}, {"reasoning": None}, {"uncertainty": None}, {"interpretations": [True]},
                        {"interpretations": [99]}, {"replaces": "1"}, {"result": "unclear"}, {"mehr": 1}):
            with self.subTest(changes):
                self.assertEqual(self.find(review, **changes)[0], 400)
        self.assertEqual(self.find(review, replaces=99)[0], 404)
        self.assertEqual(self.find(99)[0], 404)
        self.assertEqual(self.details(review)["findings"], [])
        item = self.finding(review, self.found(review))
        self.assertEqual((item["provisions"][0]["quote"], item["result"]["label"], item["author_kind"], item["reservation"]), (WORDING, "Erfüllt", "person", False))
        self.assertTrue(item["point_text"].startswith("Folge: "))
        self.found(review, point="", result="unclear", provisions=[], uncertainty="Wer prüft die Angaben?")

    def test_planned_processes_need_open_points(self):
        review = self.ordered(PLANNED)
        self.assertEqual(self.find(review, result="deviation")[0], 400)
        number = self.approved(review, result="deviation", to_clarify="Menschliche Prüfung vorsehen.")
        self.change(PLANNED, state="implemented")
        self.assert_recheck(review, number, "ist inzwischen umgesetzt", True)

    def test_release_revision_and_rejection(self):
        review = self.ordered()
        first = self.found(review)
        self.assertEqual(self.approve(review, first, {"username": "internal", "roles": ["internal"], "customer_id": None})[0], 403)
        self.assertEqual(self.approve(review, first)[0], 200)
        second = self.found(review, replaces=first, result="deviation")
        self.assertEqual(self.find(review, replaces=first)[0], 400)
        self.assertEqual((self.finding(review, first)["state"]["id"], self.finding(review, second)["state"]["id"]), ("released", "proposed"))
        self.assertEqual(self.approve(review, second)[0], 200)
        self.assertEqual(self.finding(review, first)["state"]["id"], "superseded")
        for reason, status in (("kurz", 400), ("Die Vorschrift passt nicht.", 200), ("Die Vorschrift passt nicht.", 400)):
            self.assertEqual(self.send(f"findings/{second}/reject", {"reason": reason}, LAWYER)[0], status)
        self.assertEqual(self.send("findings/99/reject", {"reason": "Die Vorschrift passt nicht."}, LAWYER)[0], 404)
        self.assertEqual([item["outcome"] for item in self.finding(review, second)["decisions"]], ["released", "rejected"])
        self.assertEqual(self.send("reviews")[1]["reviews"][0]["counts"], {"proposed": 0, "released": 0, "recheck": 0})

    def test_stored_reviews_cannot_be_changed(self):
        self.send("drafts", DRAFT)
        review = self.ordered()
        self.approved(review, interpretations=[self.released()])
        with closing(sqlite3.connect(legal_path())) as db:
            for table in legal_store._IMMUTABLE_V6:
                column = db.execute(f"SELECT name FROM pragma_table_info('{table}')").fetchone()[0]
                for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET {column} = {column}"):
                    with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                        db.execute(sql)


class ChangedBasisTests(ReviewCase):
    def test_changed_subject_needs_a_new_order(self):
        review = self.ordered()
        number = self.approved(review)
        self.change(("event", "general:login"), title="Andere Anmeldung")
        self.assertEqual(self.finding(review, number)["state"]["id"], "released")
        self.change(EVENT, title="Angebot neu")
        self.assert_recheck(review, number, "Ein neuer Prüfauftrag ist nötig", True)
        self.assertEqual((self.approve(review, number)[0], self.find(review)[0], self.find(self.ordered())[0]), (400, 400, 200))
        del self.catalog[EVENT]
        self.assert_recheck(review, number, "steht nicht mehr im Katalog", True)

    def test_new_wording_can_be_confirmed_while_the_quote_remains(self):
        review = self.ordered()
        number = self.approved(review)
        self.law(f"{WORDING} Dies gilt nicht bei Vorsatz.")
        self.assert_recheck(review, number, "§ 28 VVG hat einen neuen Wortlaut", False)
        self.assertIn("anderen Wortlaut", self.find(review)[1]["error"])
        self.assertEqual((self.approve(review, number, reasons=[])[0], self.approve(review, number)[0], self.finding(review, number)["state"]["id"]), (400, 200, "released"))
        self.law("Ein ganz anderer Wortlaut.")
        self.assert_recheck(review, number, "nicht mehr wörtlich", True)

    def test_new_decision_opens_the_interpretation_first(self):
        interpretation, review = self.released(), self.ordered()
        based, plain = self.approved(review, interpretations=[interpretation]), self.approved(review)
        self.decide("KORE2", file="IV ZR 2/24")
        self.assert_recheck(review, plain, "IV ZR 2/24", False)
        self.assert_recheck(review, based, "„Erneut zu prüfen“", True)
        self.assertNotIn("IV ZR 2/24", " ".join(self.finding(review, based)["reasons"]))
        self.assertEqual(self.find(review, interpretations=[interpretation])[0], 400)
        self.assertEqual(self.release(interpretation)[0], 200)
        self.assertEqual(self.finding(review, based)["state"]["id"], "released")
        self.released_again = self.proposed(replaces=interpretation)
        self.assertEqual(self.release(self.released_again)[0], 200)
        self.assert_recheck(review, based, "„Abgelöst“", True)

    def test_unreleased_interpretation_is_a_reservation(self):
        interpretation, review = self.proposed(), self.ordered()
        number = self.approved(review, interpretations=[interpretation])
        self.assertTrue(self.finding(review, number)["reservation"])
        self.assertEqual(self.release(interpretation)[0], 200)
        item = self.finding(review, number)
        self.assertEqual((item["reservation"], item["interpretations"][0]["state_when_cited"], item["state"]["id"]), (False, "proposed", "released"))

    def test_future_date_uses_the_announced_wording(self):
        item, today = act("dsgvo"), date.fromisoformat(clock.today())
        past, future = str(today - timedelta(days=30)), str(today + timedelta(days=30))
        self.web.european(item, {past: samples.european(("22", "Muster", '<p class="norm">Alter Text der Vorschrift.</p>')),
                                 future: samples.european(("22", "Muster", '<p class="norm">Neuer Text der Vorschrift.</p>'))})
        legal_import.import_act(item)
        review = self.ordered(provisions="Art. 22 DSGVO", on_date=future)
        self.assertIn("Neuer Text", self.details(review)["provisions"][0]["text"])
        number = self.approved(review, provisions=[{"act": "dsgvo", "key": "art22", "quote": "Neuer Text der Vorschrift."}])
        self.assertEqual(self.finding(review, number)["reasons"], [])


class AgentTests(ReviewCase):
    """Ein nachgestellter Agent nutzt nur die Unterlagen des Auftrags. Es gibt keinen Modelldienst."""
    AUTHOR = reviews.Author("pruefagent", "agent", "testmodell-1", "regeln-1")

    def submit(self, review, answer):
        return legal_store.propose_finding(review, reviews.check_finding(answer), self.catalog, author=self.AUTHOR, now=clock.utc_now(), today=clock.today())

    def test_package_is_complete_and_findings_stay_drafts(self):
        self.released()
        review = self.ordered()
        package = json.loads(json.dumps(legal_store.review_package(review, self.catalog, clock.today())))
        (provision,) = package["provisions"]
        self.assertEqual((provision["interpretations"][0]["statement"], provision["headnotes"][0]["id"], set(package["results"])),
                         ("Der Versicherer ist leistungsfrei.", "KORE1", {"fulfilled", "deviation", "unclear", "not_applicable"}))
        answer = self.body(point=package["review"]["subject"]["points"][0]["id"], interpretations=[provision["interpretations"][0]["id"]],
                           provisions=[{"act": provision["act"], "key": provision["key"], "quote": provision["text"]}])
        item = self.finding(review, self.submit(review, answer))
        self.assertEqual((item["state"]["id"], item["author_kind"], item["model"], item["ruleset"]), ("proposed", "agent", "testmodell-1", "regeln-1"))

    def test_invented_quotes_are_rejected_and_the_author_is_checked(self):
        review = self.ordered()
        with self.assertRaisesRegex(ValueError, "nicht wörtlich"):
            self.submit(review, self.body(provisions=[{"act": "vvg", "key": "p28", "quote": "Der Versicherer haftet immer und überall."}]))
        for values in (("a", "agent"), ("a", "person", "m", "r"), ("", "person"), ("a", "robot")):
            with self.subTest(values), self.assertRaises(ValueError):
                reviews.Author(*values)


class EmptyTests(InterpretationCase):
    def test_empty_database(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"KIV_DATA_DIR": folder}):
            found = self.send("reviews")[1]
            self.assertEqual((found["reviews"], found["drafts"], self.send("reviews/1")[0], self.send("acts")[1]["reviews"]), ([], [], 404, {"reviews": 0}))
            self.assertFalse(legal_path().exists())


if __name__ == "__main__":
    unittest.main()
