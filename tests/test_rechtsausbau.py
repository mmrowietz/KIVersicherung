"""Weitere Rechtsquellen: Gerichte in Nordrhein-Westfalen, Datenschutzkonferenz und EDSA. Alle Seiten sind erfunden, kein Test ruft das Internet ab."""
import os
import tempfile
import unittest
from unittest.mock import patch

import legal_samples as samples
from backend.api import handlers
from backend.database import clock, legal_store
from backend.jobs import legal_decisions, legal_pdf, legal_positions, legal_web
from backend.modules.law_compliance_reporting.legal import decisions, formats, positions

NUMBER = "nrw-olgs-koeln-j2020-9_U_1_20_Urteil_20200506"
NOW = "2026-12-20T10:00:00.000000+00:00"


def norms(text):
    return [(item.name, item.label) for item in decisions.state_decision(samples.state_page("Text.", norms=text)).norms]


class StateDecisionTests(unittest.TestCase):
    def test_fields_sections_and_numbers(self):
        found = decisions.state_decision(samples.state_page("<u>Tatbestand</u>", "Der Klä\u00adger klagt.", "<strong>Entscheidungsgrün</strong><strong>de</strong>", "Er hat<br>recht.",
                                                            "Zitat:</p><p class='absatzLinks'>eingerückt", lead="<ol><li>Erster Satz.</li><li>Zweiter Satz.</li></ol>"))
        self.assertEqual((found.court, found.panel, found.kind, found.decided_on, found.file_numbers), ("OLG Köln", "9. Zivilsenat", "Urteil", "2020-05-06", "9 U 1/20"))
        self.assertEqual([(item.section, item.number, item.text) for item in found.passages], [
            ("Leitsatz", "", "Erster Satz.\nZweiter Satz."), ("Tenor", "", "Die Berufung wird zurückgewiesen."), ("Tatbestand", "2", "Der Kläger klagt."),
            ("Entscheidungsgründe", "4", "Er hat\nrecht."), ("Entscheidungsgründe", "5", "Zitat:\neingerückt")])

    def test_norms_named_before_the_number(self):
        self.assertEqual(norms("VVG § 38 VVG § 206 Abs. 3 StVO § 7 DSGVO Art. 15 Abs. 1"), [("VVG", "§ 38"), ("VVG", "§ 206 Abs. 3"), ("EUV 2016/679", "Art 15 Abs. 1")])
        self.assertEqual(norms("DS-GVO Art. 4 Nr. 11, 6 Abs. 1 , 7, Art. 9"), [("EUV 2016/679", label) for label in ("Art 4 Nr. 11", "Art 6 Abs. 1", "Art 7", "Art 9")])
        self.assertEqual(norms("VVG § 28 Abs. 2, 3, § 81"), [("VVG", "§ 28 Abs. 2"), ("VVG", "§ 81")])  # „3“ ist ein Absatz.

    def test_norms_named_after_the_number_stay_text(self):
        found = decisions.state_decision(samples.state_page("Text.", norms="§§ 7 Abs. 1, 17 StVG, § 28 Abs. 2 VVG"))
        self.assertEqual((found.norms, found.passages[0].section), ((), "Normen"))

    def test_reasons_entered_as_operative_part_are_separated(self):
        found = decisions.state_decision(samples.state_page(operative="Die Berufung wird zurückgewiesen.</p><p><strong>G r ü n d e :</strong></p><p>Der Kläger klagt."))
        self.assertEqual([(item.section, item.text) for item in found.passages], [("Tenor", "Die Berufung wird zurückgewiesen."), ("Gründe", "Der Kläger klagt.")])

    def test_unreadable_pages_are_rejected(self):
        for page in (samples.state_page("Text.").replace(b"absatzRechts", b"absatzNeu"), samples.state_page("Text.", day=""), samples.state_page("Text.", file=""), b"<html></html>"):
            with self.subTest(page[:40]), self.assertRaises(formats.FormatError):
                decisions.state_decision(page)


class SourceCase(unittest.TestCase):
    def setUp(self):
        self.courts, self.authorities, self.pdf = samples.StateCourts(), samples.DataProtection(), {"available": True}
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for item in (patch.dict(os.environ, {"KIV_DATA_DIR": temp.name}), patch.object(legal_decisions, "fetch", self.courts), patch.object(legal_decisions, "PACES", {"nrw": 10 ** 6}),
                     patch.object(legal_web, "RETRY_SECONDS", 0), patch.object(legal_positions, "fetch", self.authorities),
                     patch.object(legal_positions, "LIMITS", dict.fromkeys(("dsk", "edsa"), (10 ** 6, 2, 0, 1))),
                     patch.object(legal_pdf, "available", lambda: self.pdf["available"]), patch.object(legal_pdf, "text", lambda content, columns=False: content.decode())):
            item.start()
            self.addCleanup(item.stop)

    def run_at(self, source, now=NOW):
        job = legal_decisions.import_decisions if source == "nrw" else legal_positions.import_positions
        with patch.object(clock, "utc_now", lambda: now):
            return job(source)

    def position(self, position_id):
        return legal_store.position_details(position_id, "2026-12-20")


class StateImportTests(SourceCase):
    def test_a_decision_is_stored_once_and_linked(self):
        run = self.run_at("nrw")
        self.assertEqual((run.result, run.found, run.counts["new"], run.errors), ("complete", 1, 1, []))
        self.assertEqual((self.run_at("nrw").counts["new"], len(self.courts.calls)), (0, 1))
        (item,) = legal_store.citing_decisions("vvg", "p28", 1)["decisions"]
        self.assertEqual((item["id"], item["court"], item["given"], item["places"], item["unclear"]), (NUMBER, "OLG Köln", True, ["Rn. 2"], []))
        self.assertEqual(legal_store.decision_overview()["runs"][-1]["source"], "Justiz Nordrhein-Westfalen")

    def test_added_details_create_a_version(self):
        self.run_at("nrw")
        self.courts.listed[self.courts.PATH] = "Normen: VVG § 28 Leitsätze: Neu."
        self.courts.pages[self.courts.PATH] = samples.state_page("Nach § 28 Abs. 2 VVG ist er frei.", lead="Neu.")
        self.assertEqual(self.run_at("nrw").counts["changed"], 1)
        self.assertEqual((legal_store.decision_details(NUMBER)["lead"], legal_store.decision_details(NUMBER)["versions"]), ("Neu.", 2))

    def test_missing_page_withdraws_and_a_mere_gap_in_the_list_does_not(self):
        other = "lgs/bonn/lg_bonn/j2021/1_O_1_21_Urteil_20210101"
        self.courts.listed[other], self.courts.pages[other] = "x", samples.state_page("Text.", court="Landgericht Bonn")
        self.run_at("nrw")
        del self.courts.listed[self.courts.PATH]
        self.assertEqual(self.run_at("nrw").counts["withdrawn"], 0)
        page = self.courts.pages.pop(self.courts.PATH)
        self.assertEqual(self.run_at("nrw").counts["withdrawn"], 1)
        self.assertEqual(legal_store.decision_details(NUMBER)["passages"], [])
        self.courts.listed[self.courts.PATH], self.courts.pages[self.courts.PATH] = "x", page
        self.run_at("nrw")
        self.assertTrue(legal_store.decision_details(NUMBER)["passages"])

    def test_a_changed_site_deletes_nothing(self):
        for number in range(3):
            path = f"olgs/koeln/j2021/{number}_U_1_21_Urteil_20210101"
            self.courts.listed[path], self.courts.pages[path] = "x", samples.state_page("Text.")
        self.run_at("nrw")
        self.courts.listed, kept = {"olgs/neu/j2021/1_U_1": "x"}, self.courts.listed
        self.courts.pages = {"olgs/neu/j2021/1_U_1": samples.state_page("Text.")}
        with patch.object(legal_decisions, "MAX_GONE", 3):
            self.assertEqual(self.run_at("nrw").result, "failed")
        self.assertEqual(len(kept), len([1 for path in kept if legal_store.decision_details("nrw-" + path.replace("/", "-"))["passages"]]))

    def test_long_lists_are_paged_and_short_ones_fail(self):
        for number in range(150):
            path = f"olgs/koeln/j2021/{number}_U_1_21_Urteil_20210101"
            self.courts.listed[path], self.courts.pages[path] = "x", samples.state_page("Text.")
        self.assertEqual(self.run_at("nrw").found, 151)
        self.courts.total = 160
        self.assertEqual(self.run_at("nrw").result, "failed")


class DataProtectionTests(SourceCase):
    def test_lists_name_date_note_and_successor(self):
        entries = positions.dsk_list("".join((
            samples.dsk_item("Beschluss &amp; Muster", "a.pdf"), samples.dsk_item("Monat", "b.pdf", "b_EN.pdf", "b_Anhang.pdf", day="Dezember 2025 - "),
            samples.dsk_item("Alt", "c.pdf", day="29.04.2021 – ", note="<p>Zur aktuellen Version aus November 2026</p>"), samples.dsk_item("1 Ohne Tag", "d.pdf", day=""))).encode())
        self.assertEqual([(item.title, item.published_on, item.repealed) for item in entries],
                         [("Beschluss & Muster", "2026-11-26", False), ("Monat", "2025-12-01", False), ("Alt", "2021-04-29", True), ("Ohne Tag", "", False)])
        self.assertEqual(entries[1].note, "Die Quelle nennt nur den Monat: Dezember 2025.")

    def test_conference_documents_are_loaded_once_and_after_a_change(self):
        self.authorities.lists["kurzpapiere"] = [samples.dsk_item("3 Werbung", "../media/kp/dsk_kpnr_3.pdf", day="")]
        self.authorities.files["/media/kp/dsk_kpnr_3.pdf"] = "Nach Art. 6 DSGVO gilt das Muster.\n\nStand: 17.12.2018"
        self.authorities.lists["orientierungshilfen"].append(samples.dsk_item("Vor der DSGVO", "../media/oh/alt.pdf", day="19.02.2014 - "))
        run = self.run_at("dsk")
        self.assertEqual((run.result, run.counts["new"], run.errors), ("complete", 4, []))
        paper = self.position("dsk-dsk-kpnr-3")
        self.assertEqual((paper["title"], paper["kind"], paper["published_on"], paper["binding"]["id"], [item["name"] for item in paper["citations"]]),
                         ("Werbung", "Kurzpapier", "2018-12-17", "guidance", ["Art. 6 DSGVO"]))
        self.assertEqual(self.run_at("dsk").counts["unchanged"], 0)
        self.authorities.lists["kurzpapiere"] = [samples.dsk_item("3 Werbung", "../media/kp/dsk_kpnr_3.pdf", day="", size=120)]
        self.authorities.files["/media/kp/dsk_kpnr_3.pdf"] = "Neu gefasst.\n\nStand: 01.02.2026"
        self.assertEqual(self.run_at("dsk").counts["changed"], 1)

    def test_document_without_any_date_stays_open(self):
        self.authorities.lists["kurzpapiere"] = [samples.dsk_item("Ohne Tag", "../media/kp/x.pdf", day="")]
        run = self.run_at("dsk")
        self.assertEqual((run.result, run.open), ("partial", 1))

    def test_guidelines_keep_language_and_stage(self):
        self.authorities.guidelines = {
            "guideline/einwilligung": (samples.edpb("Leitlinien 05/2020 zur Einwilligung", "/system/files/g_202005_de.pdf"), "2026-01-01", "de"),
            "guidelines/offen": (samples.edpb("Guidelines 2/2026", "/system/files/g_202602_v1_en.pdf", stage="consultation_ongoing"), "2026-01-01", "en"),
            "guidelines/wartend": (samples.edpb("Guidelines 3/2026", "/system/files/g_202603_v1_en.pdf", stage="consultation_closed"), "2026-01-01", "en"),
            "guidelines/fertig": (samples.edpb("Guidelines 1/2024", "/system/files/g_202401_v2_en.pdf", "/system/files/g_202401_v1_en.pdf", stage="consultation_closed"), "2026-01-01", "en"),
            "opinion-of-the-board-art-64/opinion-on-ai-models": (samples.edpb("Opinion 28/2024 on AI models", "/system/files/o_en.pdf"), "2026-01-01", "en"),
            "opinion-of-the-board-art-64/opinion-on-the-draft-decision-of-the-x": (b"", "2026-01-01", "en"), "news/x": (b"", "2026-01-01", "en")}
        run = self.run_at("edsa")
        self.assertEqual((run.result, run.found, run.errors), ("complete", 5, []))
        self.assertEqual({name: self.position("edsa-" + name)["state"] for name in ("einwilligung", "offen", "wartend", "fertig")},
                         {"einwilligung": "current", "offen": "draft", "wartend": "draft", "fertig": "current"})
        found = self.position("edsa-einwilligung")
        self.assertEqual((found["reference"], found["language"], found["kind"], found["binding"]["id"], found["published_on"]), ("EDSA 5/2020", "de", "Leitlinie des EDSA", "practice", "2020-05-04"))
        self.assertTrue(self.position("edsa-fertig")["document_url"].endswith("v2_en.pdf"))
        calls = len(self.authorities.calls)
        self.run_at("edsa")
        self.assertEqual(len(self.authorities.calls), calls + 2)  # Nur die Seitenübersicht

    def test_stated_day_ignores_cited_laws(self):
        for text, address, day in (("Verordnung vom 27. April 2016, Stand: 17.12.2018", "kp.pdf", "2018-12-17"), ("Gesetz vom 09.02.2000", "x.pdf", ""),
                                   ("Stand: 13.10.2017 und Stand 14. Mai 2024", "x.pdf", "2024-05-14"), ("Version 2.0 (21.06.2022), Stand Mai 2023", "x.pdf", "2022-06-21"),
                                   ("Stand Februar 2018", "x.pdf", "2018-02-01"), ("Stand: 23.09.26", "x.pdf", "2026-09-23"), ("Stand: 01.01.2020", "m/20191106_x.pdf", "2019-11-06"), ("", "230904_x.pdf", "2023-09-04")):
            with self.subTest(text or address):
                self.assertEqual(positions.stated_day(text, address), day)

    def test_older_guidelines_come_from_the_commission(self):
        item, files = "https://ec.europa.eu/newsroom/article29/item-detail.cfm?item_id=1", "https://ec.europa.eu/newsroom/article29/redirection/document/"
        self.authorities.guidelines = {"guideline/profiling": (samples.edpb("Profiling") + f'<a href="{item}">x</a>'.encode(), "2026-01-01", "de")}
        self.authorities.files = {item: f'<a href="{files}1">EN</a><a href="{files}2">Sprachen</a>'.encode(), files + "1": b"1. Article 22 GDPR applies.",
                                  files + "2": samples.archive({"wp251_de.pdf": "1. Art. 22 DSGVO gilt.", "wp251_fr.pdf": "x"})}
        self.assertEqual(self.run_at("edsa").errors, [])
        found = self.position("edsa-profiling")
        self.assertEqual((found["language"], found["passages"][0]["text"], found["document_url"]), ("de", "Art. 22 DSGVO gilt.", item))

    def test_blocked_files_of_the_commission_are_not_loaded(self):
        item, blocked = "https://ec.europa.eu/newsroom/article29/item-detail.cfm?item_id=2", "https://ec.europa.eu/newsroom/dae/redirection/document/1"
        self.authorities.guidelines = {"guideline/portability": (samples.edpb("Portability") + f'<a href="{item}">x</a>'.encode(), "2026-01-01", "de")}
        self.authorities.files = {item: f'<a href="{blocked}">EN</a>'.encode()}
        self.assertEqual(self.run_at("edsa").result, "complete")
        self.assertEqual((self.position("edsa-portability")["passages"], blocked in self.authorities.calls), ([], False))

    def test_annex_in_the_name_of_the_only_file(self):
        page, _ = positions.edpb_page(samples.edpb("Leitlinien", "/a_annex_de.pdf"))
        self.assertEqual(page.documents[0][1:], ("de", "/a_annex_de.pdf"))
        page, _ = positions.edpb_page(samples.edpb("Leitlinien", "/b_annex_de.pdf", "/a_de.pdf"))
        self.assertNotIn("annex", page.documents[0][2])
        older = b'<div class="document-full__files-group"><div class="file__title"><a href="/old_en.pdf">x</a></div></div></main>'
        page, _ = positions.edpb_page(samples.edpb("Leitlinien", "/a_annex_de.pdf").replace(b"</main>", older))
        self.assertEqual(page.documents[0][2], "/a_annex_de.pdf")

    def test_without_pdf_program_the_text_follows_later(self):
        self.authorities.guidelines = {"guideline/muster": (samples.edpb("Leitlinien 1/2020", "/a_de.pdf"), "2026-01-01", "de")}
        self.pdf["available"] = False
        self.run_at("edsa")
        self.assertEqual(self.position("edsa-muster")["passages"], [])
        self.pdf["available"] = True
        self.assertEqual(self.run_at("edsa").counts["changed"], 1)

    def test_empty_overview_fails(self):
        self.assertEqual(self.run_at("edsa").result, "failed")
        self.authorities.lists["kurzpapiere"] = []
        self.assertEqual(self.run_at("dsk").result, "failed")

    def test_interface_filters_the_new_sources(self):
        self.run_at("dsk")
        user = {"username": "a", "roles": ["internal"]}
        found = handlers.legal_positions(handlers.Request([], {"source": ["dsk"]}, {}, user))
        self.assertEqual((found["total"], set(found["filters"]["source"])), (4, {"bafin", "eiopa", "dsk", "edsa"}))


class FetchTests(unittest.TestCase):
    def test_form_fields_are_sent_as_post(self):
        sent = []

        class Opener:
            def open(self, request, timeout):
                sent.append((request.get_method(), request.data))
                raise TimeoutError
        with patch.object(legal_web.urllib.request, "build_opener", lambda *_: Opener()):
            for data in (None, {"q": "VVG §"}):
                with self.assertRaises(TimeoutError):
                    legal_web.fetch("https://nrwesuche.justiz.nrw.de/index.php", data=data)
        self.assertEqual(sent, [("GET", None), ("POST", b"q=VVG+%C2%A7")])


if __name__ == "__main__":
    unittest.main()
