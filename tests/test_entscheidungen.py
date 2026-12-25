"""Rechtsprechung: Zerlegung, erkannte Vorschriften, Abruf, Rückruf und Schnittstelle."""
import contextlib
import io
import os
import sqlite3
import tempfile
import unittest
import urllib.error
from contextlib import closing
from email.message import Message
from types import SimpleNamespace
from unittest.mock import patch

import legal_samples as samples
from api_client import USERS, request
from backend.database import legal_store
from backend.database.paths import legal_path
from backend.jobs import legal_decisions, legal_import, legal_web
from backend.modules.law_compliance_reporting.legal import citations, decisions
from backend.modules.law_compliance_reporting.legal.formats import FormatError
from backend.modules.law_compliance_reporting.legal.register import act

GDPR = "32016R0679"


class DecisionFormatTests(unittest.TestCase):
    def test_federal_decision_keeps_sections_and_numbers(self):
        item = decisions.german_decision(samples.judgment())
        self.assertEqual((item.court, item.panel, item.kind, item.decided_on, item.file_numbers, item.ecli),
                         ("BGH", "4. Zivilsenat", "Urteil", "2020-05-06", "IV ZR 1/20", "ECLI:DE:BGH:2020:X"))
        self.assertEqual(item.norms, (decisions.Norm("VVG", "§ 28 Abs 2", ""),))
        self.assertEqual([(p.section, p.number) for p in item.passages],
                         [("Titelzeile", ""), ("Leitsatz", ""), ("Tenor", ""), ("Entscheidungsgründe", "1"), ("Entscheidungsgründe", "2")])

    def test_european_decision_ends_before_signatures_and_footnotes(self):
        item = decisions.eu_decision(samples.court_page("Erster.", "Nach Art. 22 DSGVO."), "62021CJ0634", "ECLI:EU:X", "2023-12-07", {(GDPR, "A22")})
        self.assertEqual((item.court, item.kind, item.file_numbers), ("EuGH", "Urteil", "C-634/21"))
        self.assertEqual([(p.section, p.number, p.text) for p in item.passages if p.section != "Einleitung"],
                         [("Titelzeile", "", "Vorlage – Muster"), ("Gründe", "1", "Erster."),
                          ("Gründe", "2", "Nach Art. 22 DSGVO.\nAus diesen Gründen hat der Gerichtshof für Recht erkannt:"),
                          ("Tenor", "", "Art. 22 DSGVO ist weit auszulegen.")])

    def test_older_layout_counts_only_consecutive_paragraphs(self):
        page = "<p>Urteil</p><p>1 Erster Punkt.</p><p>1998 war ein Jahr.</p><p>2 Zweiter Punkt.</p>".encode()
        found = decisions.eu_decision(page, "61998CJ0240", "E", "2000-06-27", ()).passages
        self.assertEqual([(p.number, p.text) for p in found], [("", "Urteil"), ("1", "Erster Punkt.\n1998 war ein Jahr."), ("2", "Zweiter Punkt.")])

    def test_delivery_replaces_a_missing_announcement(self):
        page = samples.judgment(day="2019-07-25").replace(b"entscheidungsdatum", b"datumDerZustellungAnVerkuendungsStatt")
        self.assertEqual(decisions.german_decision(page).decided_on, "2019-07-25")

    def test_unreadable_decisions_are_rejected(self):
        for content in (b"<x/>", b"kein XML", samples.judgment(day="gestern"), samples.judgment(file="")):
            with self.subTest(content[:20]), self.assertRaises(FormatError):
                decisions.german_decision(content)
        for celex, content in (("62021CJ0634", b"<p>leer</p>"), ("62021CC0634", None)):
            with self.subTest(celex), self.assertRaises(FormatError):
                decisions.eu_decision(content, celex, "E", "2023-12-07", ())
        self.assertEqual(decisions.eu_decision(None, "62021CJ0634", "E", "2023-12-07", ()).passages, ())


class CitationTests(unittest.TestCase):
    def found(self, text, decided_on="2020-01-01"):
        return [(item.act_id, item.key, item.unclear) for item in citations.in_text(text, decided_on)]

    def test_sections_lists_and_ranges(self):
        for text, expected in (
                ("§ 28 Abs. 2 VVG", ["p28"]), ("§§ 19 Abs. 2, 28 VVG", ["p19", "p28"]), ("§ 28 Abs. 2 und 3 VVG", ["p28"]),
                ("§§ 74 bis 76 VVG", ["p74", "p75", "p76"]), ("§ 7a VVG", ["p7a"]), ("§ 7 Abs. 1a bis 1c VVG", ["p7"]), ("§ 19 Abs. 2, 28a VVG", ["p19", "p28a"]), ("§ 28 Abs. 2 Satz 1 i.V.m. § 81 VVG", ["p28", "p81"]),
                ("§\u00a028 Abs.\u00a02\u00a0VVG", ["p28"])):
            with self.subTest(text):
                self.assertEqual(self.found(text), [("vvg", key, "") for key in expected])

    def test_european_articles(self):
        self.assertEqual(self.found("Art. 22 Abs. 1 DSGVO"), [("dsgvo", "art22", "")])
        self.assertEqual(self.found("Art. 6 Abs. 1 der Richtlinie 93/13/EWG"), [("klauselrichtlinie", "art6", "")])

    def test_data_protection_and_ai_law(self):
        for text, act_id, key in (
                ("Art. 6 Abs. 2 KI-VO", "ki-verordnung", "art6"), ("Art. 26 der Verordnung (EU) 2024/1689", "ki-verordnung", "art26"), ("§ 2 Abs. 1 KI-MIG", "ki-mig", "p2"),
                ("§ 25 Abs. 1 TDDDG", "tdddg", "p25"), ("§ 25 Abs. 1 TTDSG", "tdddg", "p25"), ("Art. 5 Abs. 3 der Richtlinie 2002/58/EG", "eprivacy", "art5"),
                ("Art. 5 Abs. 3 ePrivacy-Richtlinie", "eprivacy", "art5"), ("§ 31 BDSG", "bdsg", "p31")):
            with self.subTest(text):
                self.assertEqual(self.found(text, "2026-09-01"), [(act_id, key, "")])
        self.assertEqual(self.found("§ 25 TTDSG", "2021-01-01"), [("tdddg", "p25", "before")])

    def test_english_and_french_articles(self):
        for text, act_id, keys in (
                ("Articles 40 to 42 and Article 93(1) of Directive 2009/138/EC", "solvency-2", ["art40", "art41", "art42", "art93"]),
                ("Article 5(1)(a) and (b) of the GDPR", "dsgvo", ["art5"]), ("Article 22 GDPR", "dsgvo", ["art22"]),
                ("l’article 4, paragraphe 2, et l’article 5 de la directive 93/13/CEE", "klauselrichtlinie", ["art4", "art5"]),
                ("Article 5(3) of Directive 2002/58/EC", "eprivacy", ["art5"]), ("Article 6(2) of the AI Act", "ki-verordnung", ["art6"]),
                ("Article 16 of Regulation (EU) 1094/2010", "", []), ("Article 3 of Directive 2016/970", "", [])):
            with self.subTest(text):
                self.assertEqual([(item.act_id, item.key) for item in citations.in_foreign_text(text)], [(act_id, key) for key in keys])

    def test_text_without_a_clear_act_is_not_assigned(self):
        for text in ("§ 28 Abs. 2", "§ 28 AVB", "Prölss/Martin, VVG § 28 Rn. 5", "Art. 28 VVG", "§ 22 DSGVO", "§ 1 BGB", "das VVG"):
            with self.subTest(text):
                self.assertEqual(self.found(text), [])

    def test_doubtful_versions_are_marked(self):
        for text, doubt in (
                ("§ 5a VVG a.F.", "old"), ("§ 5a VVG F.: 1. August 2004", "old"), ("§ 8 VVG in der bis zum 31. Dezember 2007 geltenden Fassung", "old"), ("§ 8 VVG n.F.", ""),
                ("§ 8 VVG in der ab 2008 geltenden Fassung", ""), ("§ 8 VVG i.d.F. des Änderungsgesetzes", "old"), ("§ 8 VVG in der Regel. Eine Fassung", "")):
            with self.subTest(text):
                self.assertEqual([item[2] for item in self.found(text)], [doubt])
        self.assertEqual(self.found("§ 28 VVG", "2005-01-01"), [("vvg", "p28", "before")])

    def test_european_court_may_mean_foreign_laws(self):
        text = "§ 151 des Bürgerlichen Gesetzbuchs und Art. 6 Abs. 1 der Richtlinie 93/13/EWG"
        for court, origin, doubt in (("EuGH", "Bezirksgericht Prešov (Slowakei)", "foreign"), ("EuGH", "Landgericht Muster (Deutschland)", ""), ("BGH", "", "")):
            with self.subTest(origin):
                found = citations.analyse(court, "2014-01-01", (), ((0, origin), (1, text)))
                self.assertEqual([(item.key, item.unclear) for item in found], [("p151", doubt), ("art6", "")])

    def test_norms_given_by_the_source(self):
        for name, label, as_of, expected in (
                ("VVG", "§ 28 Abs 2 S 1", "", ("vvg", "p28", "")), ("VVG", "§ 5a", "1994-07-21", ("vvg", "p5a", "old")), ("VVG", "§ 19ff", "", ("vvg", "p19", "")),
                (GDPR, "A22P1", "", ("dsgvo", "art22", "")), (GDPR, "A06P01", "", ("dsgvo", "art6", "")), ("EUV 2016/679", "Art 22 Abs 1", "", ("dsgvo", "art22", ""))):
            with self.subTest(label):
                item = citations.from_source(name, label, as_of, "2020-01-01")
                self.assertEqual((item.act_id, item.key, item.unclear), expected)
        for name, label in (("ZPO", "§ 1"), ("VVG", ""), (GDPR, "")):
            self.assertIsNone(citations.from_source(name, label, "", "2020-01-01"))


class DecisionCase(unittest.TestCase):
    def setUp(self):
        self.web = samples.Courts()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for item in (patch.dict(os.environ, {"KIV_DATA_DIR": temp.name}), patch.object(legal_decisions, "fetch", self.web),
                     patch.object(legal_decisions, "PACES", {"ris": 10 ** 6, "eu": 10 ** 6}), patch.object(legal_web, "RETRY_SECONDS", 0)):
            item.start()
            self.addCleanup(item.stop)

    def run_at(self, source, now="2026-12-20T10:00:00.000000+00:00"):
        with patch.object(legal_decisions.clock, "utc_now", lambda: now):
            return legal_decisions.import_decisions(source)

    def count(self, table):
        with closing(sqlite3.connect(legal_path())) as db:
            return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def citing(self, key="p28", act_id="vvg"):
        return legal_store.citing_decisions(act_id, key, 1)["decisions"]


class DecisionImportTests(DecisionCase):
    def test_a_decision_is_stored_once_and_linked(self):
        self.web.federal["KORE1"] = samples.judgment()
        for new in (1, 0):
            run = self.run_at("ris")
            self.assertEqual((run.result, run.counts["new"]), ("complete", new))
        self.assertEqual((self.count("legal_decision_versions"), self.web.calls.count("KORE1")), (1, 1))
        (item,) = self.citing()
        self.assertEqual((item["given"], item["places"], item["unclear"]), (True, ["Leitsatz", "Rn. 2"], []))

    def test_a_correction_adds_a_version_and_keeps_the_old_one(self):
        self.web.federal["KORE1"] = samples.judgment()
        self.run_at("ris")
        self.web.federal["KORE1"], self.web.changed = samples.judgment(reasons=("Nach § 81 VVG ist er frei.",), norms=(), lead="Neu."), ["KORE1", "FREMD1"]
        self.assertEqual(self.run_at("ris", "2026-12-22T10:30:00.000000+00:00").counts["changed"], 1)
        self.assertEqual(self.count("legal_decision_versions"), 2)
        self.assertEqual((self.citing(), len(self.citing("p81"))), ([], 1))
        self.assertNotIn("FREMD1", self.web.calls)
        self.assertEqual(sorted(self.web.windows), [("2026-12-20T09:00:00Z", "2026-12-21T09:00:00Z"), ("2026-12-21T09:00:00Z", "2026-12-22T09:00:00Z"),
                                                    ("2026-12-22T09:00:00Z", "2026-12-22T10:30:00Z")])

    def test_withdrawal_deletes_the_text_and_keeps_the_proof(self):
        self.web.federal["KORE1"] = samples.judgment(reasons=("Geheimname im Text.",))
        self.run_at("ris")
        checksum = legal_store.decision_details("KORE1")["content_hash"]
        self.web.deleted = ["KORE1"]
        self.assertEqual(self.run_at("ris", "2026-12-21T10:00:00.000000+00:00").counts["withdrawn"], 1)
        item = legal_store.decision_details("KORE1")
        self.assertEqual((item["withdrawn_at"][:10], item["content_hash"], item["passages"], item["title"]), ("2026-12-21", checksum, [], ""))
        self.assertEqual((self.citing(), legal_store.search_decisions("", "", 1)["total"]), ([], 0))
        self.assertNotIn(b"Geheimname", legal_path().read_bytes())
        self.web.deleted = []
        self.assertEqual(self.run_at("ris", "2026-12-22T10:00:00.000000+00:00").result, "complete")
        self.assertEqual((legal_store.decision_details("KORE1")["withdrawn_at"], self.count("legal_decision_versions")), (None, 2))

    def test_failures_are_recorded_and_do_not_move_the_change_window(self):
        self.web.federal = {"KORE1": samples.judgment(), "KORE2": samples.judgment("KORE2"), "KORE3": b"kaputt"}
        self.web.failing = {"KORE2"}
        run = self.run_at("ris")
        self.assertEqual((run.result, run.counts["new"], len(run.errors)), ("partial", 1, 2))
        self.assertIsNone(legal_store.last_complete_run("ris"))
        self.web.failing = {"rechtsprechung"}
        self.assertEqual(self.run_at("ris").result, "failed")
        last = legal_store.decision_overview()["runs"][0]["last"]
        self.assertEqual((last["result"], "keine Antwort" in last["detail"]), ("failed", True))

    def test_european_decisions_without_german_text_are_retried(self):
        self.web.union = {"62021CJ0634": ("1", samples.court_page("Zu Art. 22 DSGVO.")), "62022CJ0001": ("1", None)}
        self.assertEqual(self.run_at("eu").counts["new"], 2)
        self.assertEqual(len(self.citing("art22", "dsgvo")), 2)
        self.assertEqual(legal_store.decision_details("62022CJ0001")["passages"], [])
        self.web.calls.clear()
        self.web.union["62022CJ0001"] = ("1", samples.court_page("Nun auf Deutsch."))
        self.assertEqual(self.run_at("eu").counts["changed"], 1)
        self.assertEqual(self.web.calls, ["sparql", "62022CJ0001"])
        self.assertEqual(legal_store.decision_details("62022CJ0001")["language"], "de")
        self.web.union["62021CJ0634"] = ("2", samples.court_page("Zu Art. 22 DSGVO."))
        self.assertEqual(self.run_at("eu").counts["unchanged"], 1)
        self.web.union = {}
        self.assertEqual(self.run_at("eu").result, "failed")  # Ein leeres Verzeichnis ist ein Fehler, kein leerer Bestand.

    def test_other_language_is_marked_until_a_german_text_exists(self):
        self.web.union = {"62022CO0001": ("1", {"fra": samples.french_court_page("Selon l’article 22 du RGPD.")})}
        self.assertEqual(self.run_at("eu").counts["new"], 1)
        found = legal_store.decision_details("62022CO0001")
        self.assertEqual((found["language"], [item["section"] for item in found["passages"]][-1]), ("fr", "Tenor"))
        self.assertEqual({item["name"] for item in found["citations"]}, {"Art. 22 DSGVO", "Art. 6 Klauselrichtlinie"})
        self.assertEqual(self.run_at("eu").counts["unchanged"], 1)
        self.web.union["62022CO0001"] = ("1", {"fra": b"", "deu": samples.court_page("Auf Deutsch.")})
        self.assertEqual(self.run_at("eu").counts["changed"], 1)
        self.assertEqual(legal_store.decision_details("62022CO0001")["language"], "de")

    def test_new_rules_analyse_stored_texts_again(self):
        self.web.federal["KORE1"] = samples.judgment()
        self.run_at("ris")
        self.assertEqual(legal_store.analyse_pending("2026-12-24T1"), 0)
        with patch.object(citations, "VERSION", "zitate-test"):
            self.assertEqual(self.citing(), [])
            self.assertEqual([legal_store.analyse_pending("2026-12-24T1", 1) for _ in range(2)], [1, 0])
            self.assertEqual(len(self.citing()), 1)
        self.assertEqual(self.count("legal_citation_runs"), 2)

    def test_stored_decisions_cannot_be_changed(self):
        self.web.federal = {"KORE1": samples.judgment(), "KORE2": samples.judgment("KORE2")}
        self.run_at("ris")
        self.web.deleted = ["KORE2"]
        self.run_at("ris")
        with closing(sqlite3.connect(legal_path())) as db:
            for table in ({*legal_store._IMMUTABLE_V2} - {"legal_decision_runs"} | {"legal_runs", "legal_decision_passages"}):
                column = db.execute(f"SELECT name FROM pragma_table_info('{table}')").fetchone()[0]
                for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET {column} = {column}"):
                    with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                        db.execute(sql)

    def test_database_of_part_one_is_upgraded_when_read(self):
        with patch.object(legal_store, "MIGRATIONS", legal_store.MIGRATIONS[:1]), legal_store.writing() as db:
            db.execute("INSERT INTO legal_acts VALUES ('vvg', 'gii', 'vvg_2008', 'DE', '2026-12-23')")
        self.assertEqual(legal_store.decision_overview()["courts"], [])
        self.assertEqual((self.count("legal_decisions"), self.count("legal_acts")), (0, 1))

    def test_command_line(self):
        self.web.federal["KORE1"], self.web.union["62021CJ0634"] = samples.judgment(), ("1", samples.court_page("Zu Art. 22 DSGVO."))
        for failing, code, text in ((set(), 0, "1 gefunden, 1 neu"), ({"sparql"}, 1, "gescheitert")):
            self.web.failing = failing
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(legal_decisions.main(["ris", "eu"]), code)
            self.assertIn(text, output.getvalue())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            legal_decisions.main(["fremd"])


class PaceTests(unittest.TestCase):
    def test_provider_limits_are_respected(self):
        now, slept, calls = [100.0], [], []

        def sleep(seconds):
            slept.append(round(seconds, 2))
            now[0] += seconds

        def fetch(url):
            calls.append(url)
            if len(calls) == 2:
                headers = Message()
                headers["Retry-After"] = "7"
                raise urllib.error.HTTPError(url, 429, "", headers, None)
            return "gut"
        with patch.object(legal_web.time, "monotonic", lambda: now[0]), patch.object(legal_web, "HALT", SimpleNamespace(wait=sleep, is_set=lambda: False)):
            pace = legal_web.Pace(60)
            self.assertEqual([legal_web.patient(fetch, pace, "a"), legal_web.patient(fetch, pace, "b")], ["gut", "gut"])
        self.assertEqual((calls, slept), (["a", "b", "b"], [0.0, 1.0, 7.0]))


class DecisionApiTests(DecisionCase):
    def get(self, path, user="internal"):
        answer = request("/api/internal/legal/" + path, user=USERS[user])
        return answer.status, answer.json()

    def test_empty_database(self):
        self.assertEqual(self.get("decisions")[1]["total"], 0)
        self.assertEqual(self.get("acts/vvg/provisions/p28/decisions")[1]["total"], 0)
        self.assertEqual(self.get("decisions/KORE1")[0], 404)
        self.assertEqual(self.get("acts")[1]["decisions"]["courts"], [])
        self.assertFalse(legal_path().exists())

    def test_search_order_and_details(self):
        old = {"day": "2005-01-01", "file": "IV ZR 2/05", "norms": (), "lead": "Zu 100% klar."}
        self.web.federal = {"KORE1": samples.judgment(), "KORE2": samples.judgment("KORE2", **old), "KORE3": samples.judgment("KORE3", norms=(), day="2021-01-01")}
        web = samples.Web()
        web.german(act("vvg"), samples.german(("§ 28", "Obliegenheit", "<P>x</P>")))
        with patch.object(legal_import, "fetch", web):
            legal_import.import_act(act("vvg"))
        self.run_at("ris")
        listed = self.get("acts/vvg/provisions/p28/decisions")[1]
        self.assertEqual([item["id"] for item in listed["decisions"]], ["KORE1", "KORE3", "KORE2"])  # angegeben, zitiert, zweifelhaft
        self.assertEqual(listed["decisions"][2]["unclear"], [citations.REASONS["before"]])
        for query, expected in (("", ["KORE3", "KORE1", "KORE2"]), ("q=2/05", ["KORE2"]), ("q=100%25", ["KORE2"]), ("q=_", []), ("court=EuGH", []),
                                ("q=leitsatz%20vvg", ["KORE3", "KORE1"]), ("page=2", [])):
            with self.subTest(query):
                self.assertEqual([item["id"] for item in self.get("decisions?" + query)[1]["decisions"]], expected)
        (cited,) = self.get("decisions/KORE1")[1]["decision"]["citations"]
        self.assertEqual((cited["name"], cited["given"], cited["known"]), ("§ 28 VVG", True, True))
        for path, status in (("decisions?page=0", 400), ("decisions?page=x", 400), ("decisions?q=" + "a" * 201, 400), ("acts/fremd/provisions/p1/decisions", 404)):
            self.assertEqual(self.get(path)[0], status, path)

    def test_only_internal_users_may_read(self):
        for path in ("decisions", "decisions/KORE1", "acts/vvg/provisions/p28/decisions"):
            for user in USERS:
                if user != "internal":
                    self.assertEqual(self.get(path, user)[0], 403, (path, user))


if __name__ == "__main__":
    unittest.main()
