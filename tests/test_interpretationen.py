"""Interpretationen: Belegprüfung, Leitsätze, Freigabe, Wirkung neuer Quellen und Schnittstelle."""
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, timedelta
from unittest.mock import patch

import legal_samples as samples
from api_client import USERS, request
from backend.database import clock, legal_store
from backend.database.paths import legal_path
from backend.jobs import legal_decisions, legal_import, legal_positions, legal_web
from backend.modules.law_compliance_reporting.legal import interpretations
from backend.modules.law_compliance_reporting.legal.register import act

LAWYER = {"username": "recht", "roles": ["internal", "legal"], "customer_id": None}
QUOTE = "Nach § 28 Abs. 2 VVG ist der Versicherer frei."
REASONS = ("Der Kläger verlangt Leistung aus dem Vertrag.", QUOTE)
BASE = "/api/internal/legal/"
PATH = "acts/vvg/provisions/p28/interpretations"


class InterpretationCase(unittest.TestCase):
    def setUp(self):
        self.web, self.courts, self.supervisors = samples.Web(), samples.Courts(), samples.Supervisors()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for item in (patch.dict(os.environ, {"KIV_DATA_DIR": temp.name}), patch.object(legal_import, "fetch", self.web), patch.object(legal_web, "RETRY_SECONDS", 0),
                     patch.object(legal_decisions, "fetch", self.courts), patch.object(legal_decisions, "PACES", {"ris": 10 ** 6, "eu": 10 ** 6}),
                     patch.object(legal_positions, "fetch", self.supervisors), patch.object(legal_positions, "LIMITS", {"bafin": (10 ** 6, 2, 0, 1)})):
            item.start()
            self.addCleanup(item.stop)
        self.law("Alter Wortlaut.")
        self.decide("KORE1", reasons=REASONS)

    def law(self, text, key="28"):
        self.web.german(act("vvg"), samples.german(("§ 1", "Zweck", "<P>Zweck.</P>"), (f"§ {key}", "Obliegenheit", f"<P>{text}</P>")))
        self.assertNotEqual(legal_import.import_act(act("vvg")), ["failed"])

    def decide(self, number, *, deleted=False, **content):
        self.courts.deleted = [number] if deleted else []
        if not deleted:
            self.courts.federal[number] = samples.judgment(number, **content)
            self.courts.changed = [number]
        self.assertEqual(legal_decisions.import_decisions("ris").result, "complete")

    def supervise(self, text="1 Nach § 28 VVG gilt das Muster ohne Ausnahme."):
        self.supervisors.pages[self.supervisors.BAFIN + self.supervisors.CIRCULAR] = samples.bafin("Rundschreiben 09/2025 (VA) – Muster", text)
        legal_positions.import_positions("bafin")

    def evidence(self, **changes):
        return {"source": "decision", "id": "KORE1", "place": "2", "quote": QUOTE, "direction": "supports"} | changes

    def send(self, path=PATH, body=None, user=USERS["internal"]):
        answer = request(BASE + path, body, user)
        return answer.status, answer.json()

    def propose(self, *evidence, replaces=None, **changes):
        return self.send(body={"statement": "Der Versicherer ist leistungsfrei.", "reasoning": "Folgt aus der Entscheidung.", "replaces": replaces,
                               "evidence": list(evidence) or [self.evidence()]} | changes)

    def proposed(self, *evidence, **changes):
        status, answer = self.propose(*evidence, **changes)
        self.assertEqual(status, 200, answer)
        return answer["id"]

    def version(self, number):
        return next(item for thread in self.send()[1]["interpretations"] for item in thread["versions"] if item["id"] == number)

    def state(self, number):
        return self.version(number)["state"]["id"]

    def release(self, number, user=LAWYER, reasons=None):
        return self.send(f"interpretations/{number}/release", {"reasons": self.version(number)["reasons"] if reasons is None else reasons}, user)

    def released(self, *evidence):
        number = self.proposed(*evidence)
        self.assertEqual(self.release(number)[0], 200)
        return number


class QuoteTests(InterpretationCase):
    def test_only_literal_quotes_are_accepted(self):
        for changes in ({"quote": "Nach § 28 Abs. 2 VVG ist der Versicherer nicht frei."}, {"quote": "Nach § 28 Abs. 3 VVG ist der Versicherer frei."},
                        {"quote": QUOTE.replace("Versicherer", "versicherer")}, {"quote": "ach § 28 Abs. 2 VVG ist der Versicherer frei."},
                        {"quote": "Leistung aus dem Vertrag. Nach § 28 Abs. 2 VVG"}, {"quote": "Der Kläger […] Leistung aus dem Vertrag."}):
            with self.subTest(changes):
                status, answer = self.propose(self.evidence(place="", **changes))
                self.assertEqual(status, 400)
                self.assertIn("Beleg 1: Das Zitat steht", answer["error"])
        self.assertEqual(self.send()[1]["interpretations"], [])

    def test_the_named_place_must_match(self):
        self.assertIn("„1“", self.propose(self.evidence(place="Rn. 1"))[1]["error"])
        for place in ("2", "Rn. 2", "Entscheidungsgründe", ""):
            (item,) = self.version(self.proposed(self.evidence(place=place)))["evidence"]
            self.assertEqual((item["place"], item["place_label"], item["quote"], item["cites"]), ("2", "Rn. 2", QUOTE, True))

    def test_whitespace_may_differ_and_the_stored_wording_is_shown(self):
        (item,) = self.version(self.proposed(self.evidence(quote=f"  {QUOTE.replace(' ', chr(10) + ' ')} ")))["evidence"]
        self.assertEqual(item["quote"], QUOTE)

    def test_sources_are_found_by_file_number_and_must_be_unique(self):
        (item,) = self.version(self.proposed(self.evidence(id="IV ZR 1/20")))["evidence"]
        self.assertEqual((item["id"], item["name"]), ("KORE1", "BGH IV ZR 1/20 vom 2020-05-06"))
        self.decide("KORE2", reasons=REASONS)
        self.assertIn("nicht eindeutig", self.propose(self.evidence(id="IV ZR 1/20"))[1]["error"])
        self.assertIn("nicht im Bestand", self.propose(self.evidence(id="KORE9"))[1]["error"])

    def test_supervisory_positions_are_evidence_too(self):
        self.supervise()
        quote = self.evidence(source="position", id="bafin-rs-09-25-va", place="1", quote="Nach § 28 VVG gilt das Muster ohne Ausnahme.", direction="limits")
        items = self.version(self.proposed(self.evidence(), quote))["evidence"]
        self.assertEqual([(item["source"], item["direction"]["id"], item["quote"]) for item in items], [("decision", "supports", QUOTE), ("position", "limits", quote["quote"])])

    def test_enumerations_in_supervisory_positions_are_not_shown_as_marginal_numbers(self):
        self.supervise()
        number = self.proposed(self.evidence(source="position", id="bafin-rs-09-25-va", place="1", quote="Nach § 28 VVG gilt das Muster ohne Ausnahme."))
        self.assertEqual(self.version(number)["evidence"][0]["place_label"], "")
        with patch("backend.modules.law_compliance_reporting.legal.interpretations.MIN_MARGINALS", 1):
            self.assertEqual(self.version(number)["evidence"][0]["place_label"], "Rn. 1")

    def test_invalid_input_is_rejected(self):
        for body in ({"statement": "kurz"}, {"reasoning": None}, {"evidence": "x"}, {"evidence": [None]}, {"evidence": [self.evidence()] * 21}, {"replaces": True}, {"replaces": "1"},
                     {"mehr": 1}):
            with self.subTest(body):
                self.assertEqual(self.propose(**body)[0], 400)
        for changes in ({"source": "x"}, {"direction": "x"}, {"quote": "VVG"}, {"id": " "}, {"place": None}, {"direction": "limits"}, {"mehr": "x"}):
            with self.subTest(changes):
                self.assertEqual(self.propose(self.evidence(**changes))[0], 400)
        self.assertEqual(self.send(body={"statement": "x"})[0], 400)
        self.assertEqual(self.propose(replaces=99)[0], 404)
        for path in ("acts/vvg/provisions/p99/interpretations", "acts/fremd/provisions/p28/interpretations"):
            body = {"statement": "Der Versicherer ist frei.", "reasoning": "Folgt daraus.", "replaces": None, "evidence": [self.evidence()]}
            self.assertEqual(self.send(path, body)[0], 404)


class ReviewTests(InterpretationCase):
    def test_release_replacement_and_history(self):
        first = self.proposed()
        self.assertEqual(self.release(first, USERS["internal"])[0], 403)
        self.assertEqual(self.release(first)[0], 200)
        self.assertEqual(self.release(first)[0], 400)
        second = self.proposed(replaces=first, statement="Der Versicherer ist meist frei.")
        self.assertEqual((self.state(first), self.state(second)), ("released", "proposed"))
        self.assertEqual(self.propose(replaces=first)[0], 400)  # nicht mehr die neueste Fassung
        third = self.proposed(replaces=second)
        self.assertEqual(self.state(second), "superseded")
        self.assertEqual(self.release(second)[0], 400)
        self.assertEqual(self.release(third)[0], 200)
        (thread,) = self.send()[1]["interpretations"]
        self.assertEqual([(item["id"], item["state"]["id"]) for item in thread["versions"]], [(third, "released"), (second, "superseded"), (first, "superseded")])
        self.assertEqual([(item["outcome"], item["actor"]) for item in self.version(first)["decisions"]], [("released", "recht")])

    def test_rejection_needs_a_reason_and_keeps_the_released_version(self):
        first = self.released()
        second = self.proposed(replaces=first)
        for reason, user, status in (("kurz", LAWYER, 400), (None, LAWYER, 400), ("Die Aussage ist zu weit.", USERS["internal"], 403), ("Die Aussage ist zu weit.", LAWYER, 200),
                                     ("Die Aussage ist zu weit.", LAWYER, 400)):
            self.assertEqual(self.send(f"interpretations/{second}/reject", {"reason": reason}, user)[0], status)
        self.assertEqual((self.state(first), self.state(second)), ("released", "rejected"))
        for number in ("99", "x"):
            self.assertEqual(self.send(f"interpretations/{number}/reject", {"reason": "Die Aussage ist zu weit."}, LAWYER)[0], 404)

    def test_stored_interpretations_cannot_be_changed(self):
        self.released()
        with closing(sqlite3.connect(legal_path())) as db:
            for table in legal_store._IMMUTABLE_V5:
                for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET rowid = rowid" if table != "legal_interpretation_evidence" else f"UPDATE {table} SET start = 0"):
                    with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                        db.execute(sql)


class NewSourceTests(InterpretationCase):
    def assert_recheck(self, number, text):
        item = self.version(number)
        self.assertEqual(item["state"]["id"], "recheck")
        self.assertIn(text, " ".join(item["reasons"]))
        return item

    def test_unrelated_and_known_sources_change_nothing(self):
        number = self.released()
        self.decide("KORE2", norms=(("VVG", "§ 1", ""),), lead="Zu § 1 VVG.", reasons=("Ohne Bezug.",), file="IV ZR 2/20")
        self.web.german(act("vvg"), samples.german(("§ 1", "Zweck", "<P>Neuer Zweck.</P>"), ("§ 28", "Obliegenheit", "<P>Alter Wortlaut.</P>")))
        self.assertEqual(legal_import.import_act(act("vvg")), ["new"])
        self.assertEqual((self.state(number), self.version(number)["reasons"]), ("released", []))

    def test_new_decision_requires_a_check_until_it_is_confirmed(self):
        number = self.released()
        self.decide("KORE2", file="IV ZR 2/24", day="2024-02-02")
        self.assert_recheck(number, "IV ZR 2/24")
        self.assertEqual(self.release(number, reasons=[])[0], 400)  # Anlass wurde nicht angezeigt
        self.assertEqual(self.release(number)[0], 200)
        self.assertEqual((self.state(number), len(self.version(number)["decisions"])), ("released", 2))

    def test_new_wording_and_removal_of_the_provision(self):
        number = self.released()
        self.law("Neuer Wortlaut.")
        self.assert_recheck(number, "§ 28 VVG hat einen neuen Wortlaut.")
        self.law("Ohne die Vorschrift.", key="29")
        self.assert_recheck(number, "§ 28 VVG ist entfallen.")

    def test_announced_wording_counts_when_recorded_and_again_when_in_force(self):
        item, today = act("dsgvo"), date.fromisoformat(clock.today())
        past, future = str(today - timedelta(days=30)), str(today + timedelta(days=30))
        versions = {past: samples.european(("22", "Muster", '<p class="norm">Alt.</p>'))}
        self.web.european(item, versions)
        legal_import.import_act(item)
        path = f"acts/{item.id}/provisions/art22/interpretations"
        number = self.send(path, {"statement": "Der Versicherer ist frei.", "reasoning": "Folgt daraus.", "replaces": None, "evidence": [self.evidence()]})[1]["id"]
        shown = lambda day=str(today): legal_store.provision_interpretations(item.id, "art22", 1, day)["interpretations"][0]["versions"][0]
        self.web.european(item, versions | {future: samples.european(("22", "Muster", '<p class="norm">Neu.</p>'))})
        legal_import.import_act(item)
        self.assertIn(f"ab {future} einen neuen Wortlaut", shown()["reasons"][0])
        self.assertEqual(self.send(f"interpretations/{number}/release", {"reasons": shown()["reasons"]}, LAWYER)[0], 200)
        self.assertEqual(shown()["state"]["id"], "released")
        self.assertEqual((shown(future)["state"]["id"], shown(future)["reasons"][0].endswith("hat einen neuen Wortlaut.")), ("recheck", True))

    def test_new_supervisory_position_requires_a_check(self):
        number = self.released()
        self.supervise()
        self.assert_recheck(number, "Neue Aufsichtsposition zu dieser Vorschrift: Rundschreiben 09/2025")

    def test_changed_source_blocks_only_when_the_quote_is_gone(self):
        number = self.released()
        self.decide("KORE1", reasons=(*REASONS, "Ergänzung."))
        self.assertFalse(self.assert_recheck(number, "Neue Fassung einer belegten Quelle")["broken"])
        self.assertEqual(self.release(number)[0], 200)
        self.decide("KORE1", reasons=("Berichtigter Text ohne das Zitat.",))
        self.assertTrue(self.assert_recheck(number, "nicht mehr wörtlich")["broken"])
        self.assertEqual(self.release(number)[0], 400)

    def test_withdrawal_deletes_the_quote_and_blocks_the_release(self):
        number, proposal = self.released(), self.proposed()
        self.decide("KORE1", deleted=True)
        item = self.assert_recheck(number, "zurückgezogen")
        self.assertEqual((item["evidence"][0]["quote"], item["evidence"][0]["place"], self.release(number)[0], self.release(proposal)[0]), (None, "", 400, 400))
        self.assertIn("zurückgezogen", self.propose()[1]["error"])
        with closing(sqlite3.connect(legal_path())) as db:
            self.assertNotIn(QUOTE, "\n".join(db.iterdump()))
        self.assertNotIn(QUOTE.encode(), legal_path().read_bytes())

    def test_classification_notices_a_new_wording(self):
        self.supervise()
        body = {"version_id": 1, "adoption": "open", "relation": "open", "stance": "watch", "reasoning": "Betrifft uns noch nicht.", "scopes": {}}
        self.assertEqual(self.send("positions/bafin-rs-09-25-va/classifications", body)[0], 200)
        recheck = lambda: legal_store.position_details("bafin-rs-09-25-va", clock.today())["recheck"]
        self.assertEqual(recheck(), [])
        self.law("Neuer Wortlaut.")
        self.assertEqual(recheck(), ["§ 28 VVG hat einen neuen Wortlaut."])


class HeadnoteTests(InterpretationCase):
    def test_headnotes_and_operative_part_name_the_provision(self):
        self.decide("KORE2", lead="Leitsatz ohne Vorschrift.", file="IV ZR 2/20")
        found = self.send()[1]["headnotes"]
        self.assertEqual((found["total"], found["items"][0]["id"], found["items"][0]["place"], found["items"][0]["text"]), (1, "KORE1", "Leitsatz", "Leitsatz zu § 28 Abs. 2 VVG."))
        self.proposed(self.evidence(place="Leitsatz", quote=found["items"][0]["text"]))
        self.courts.union["62021CJ0634"] = ("1", samples.court_page("Erster.", "Zweiter."))
        self.assertEqual(legal_decisions.import_decisions("eu").result, "complete")
        (item,) = self.send("acts/dsgvo/provisions/art22/interpretations")[1]["headnotes"]["items"]
        self.assertEqual((item["section"], item["text"]), ("Tenor", "Art. 22 DSGVO ist weit auszulegen."))


class OverviewTests(InterpretationCase):
    def test_overview_filters_and_counts(self):
        self.released()
        rejected = self.proposed()
        self.send(f"interpretations/{rejected}/reject", {"reason": "Die Aussage ist zu weit."}, LAWYER)
        self.decide("KORE2", file="IV ZR 2/24")
        latest = self.proposed()
        found = self.send("interpretations")[1]
        self.assertEqual([item["state"]["id"] for item in found["interpretations"]], ["recheck", "proposed"])
        self.assertEqual((found["interpretations"][1]["id"], found["interpretations"][0]["name"]), (latest, "§ 28 VVG"))
        self.assertEqual(found["counts"], {"proposed": 1, "released": 0, "recheck": 1, "superseded": 0, "rejected": 1})
        self.assertEqual([item["id"] for item in self.send("interpretations?state=rejected")[1]["interpretations"]], [rejected])
        self.assertEqual(self.send("interpretations?state=x")[0], 400)
        self.assertEqual(self.send("acts")[1]["interpretations"], found["counts"])

    def test_empty_database(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"KIV_DATA_DIR": folder}):
            self.assertEqual(self.send("interpretations")[1]["interpretations"], [])
            found = self.send()[1]
            self.assertEqual((found["interpretations"], found["headnotes"]["total"], found["can_decide"]), ([], 0, False))
            self.assertFalse(legal_path().exists())


class FindQuoteTests(unittest.TestCase):
    def test_word_boundaries_and_special_characters(self):
        self.assertIsNone(interpretations.find_quote("zulässig ist das", "Unzulässig ist das."))
        self.assertIsNone(interpretations.find_quote("zulässig", "unzulässig"))
        self.assertEqual(interpretations.find_quote("(Art. 22)  gilt.", "Ja (Art.\u00a022)\ngilt. So"), (3, 18))


if __name__ == "__main__":
    unittest.main()
