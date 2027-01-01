"""Rechtsdatenbank: Zerlegung, Fassungen, Abruf und Schnittstelle."""
import contextlib
import io
import os
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
from contextlib import closing
from dataclasses import replace
from email.message import Message
from types import SimpleNamespace
from unittest.mock import patch

import legal_samples as samples
from api_client import USERS, request
from backend.database import legal_store
from backend.database.paths import legal_path
from backend.jobs import legal_import, legal_web
from backend.modules.law_compliance_reporting.legal import formats
from backend.modules.law_compliance_reporting.legal.register import ACTS, DECISION_SOURCES, POSITION_SOURCES, SOURCES, Act, act

VVG, IDD = act("vvg"), act("idd")
P1, P2 = ("§ 1", "Zweck", "<P>(1) Erster Satz.</P><P>(2) Zweiter Satz.</P>"), ("§ 2", "Frist", "<P>Ein Monat.</P>")
P2_NEW = ("§ 2", "Frist", "<P>Zwei Monate.</P>")


class FormatTests(unittest.TestCase):
    def test_german_law_keeps_numbers_lists_tables_and_notes(self):
        body = ("<P>(1) Es gilt:<DL><DT>1.</DT><DD><LA>eins <B>fett</B>,</LA></DD><DT>2.</DT><DD><LA>zwei<BR/>Zeile</LA></DD></DL></P>"
                "<table><tgroup><tbody><row><entry>A</entry><entry>B</entry></row></tbody></tgroup></table><IMG SRC='x'/>")
        result = formats.german_law(samples.german(("§ 3a", "Titel &amp; mehr", body, "<Content><P>Hinweis</P></Content>"), ("Anlage 1", "", "<P>x</P>")))
        self.assertEqual((result.title, result.status), ("Mustergesetz", "Zuletzt geändert durch Art. 1"))
        self.assertEqual([(p.key, p.label, p.title) for p in result.provisions], [("p3a", "§ 3a", "Titel & mehr"), ("anlage-1", "Anlage 1", "")])
        self.assertEqual(result.provisions[0].text, f"(1) Es gilt:\n1. eins fett,\n2. zwei\nZeile\nA | B\n{formats.IMAGE}")
        self.assertEqual(result.provisions[0].note, "Hinweis")

    def test_sections_select_an_extract(self):
        content = samples.german(("§ 1", "", ""), ("§ 5b", "", ""), ("(XXXX) §§ 6 bis 9", "", ""), ("§ 60", "", ""), ("Anlage", "", ""))
        self.assertEqual([p.key for p in formats.german_law(content, ((5, 9),)).provisions], ["p5b", "p6-9"])

    def test_eu_act_joins_numbers_and_skips_markers(self):
        text = ('<div class="norm"><span class="no-parag">(1)  </span><div class="norm inline-element">Es gilt:'
                '<div class="grid-container grid-list"><div class="list grid-list-column-1"><span>a) </span></div>'
                '<div class="grid-list-column-2"><p>erstens <span class="arrow">►M1</span>neu;</p></div></div></div></div>')
        result = formats.eu_act(samples.european(("4a", "Zweck", text), annex="<p>Eintrag</p>"))
        self.assertEqual(result.title, "MUSTERRICHTLINIE über Muster")
        self.assertEqual([(p.key, p.label, p.title, p.text) for p in result.provisions],
                         [("art4a", "Artikel 4a", "Zweck", "(1) Es gilt:\na) erstens neu;"), ("anxi", "ANHANG I", "Liste", "Eintrag")])

    def test_eu_change_markers_inside_sentences_are_removed(self):
        text = "<p>höchstens ►M10 5 400 000 EUR ◄ ;</p><p>►M9 Fasst ◄ sie</p><p>►C1 (2) Zwei ◄</p>"
        item = formats.eu_act(samples.european(("1", "►M1 Titel ◄", text))).provisions[0]
        self.assertEqual((item.title, item.text), ("Titel", "höchstens 5 400 000 EUR;\nFasst sie\n(2) Zwei"))

    def test_older_eu_layout_without_containers(self):
        result = formats.eu_act(samples.european_flat())
        self.assertEqual([(p.key, p.text) for p in result.provisions],
                         [("art1", "(1) Erster.\nZweiter."), ("art8a", "Dritter."), ("anx", "Vierter.")])

    def test_unexpected_or_dangerous_files_are_rejected(self):
        entity = '<!DOCTYPE a [<!ENTITY x "y">]><dokumente>&x;</dokumente>'
        german = {"kein Archiv": b"x", "leer": samples.archive({}), "zwei": samples.archive({"a.xml": "<a/>", "b.xml": "<a/>"}),
                  "Entität": samples.archive({"a.xml": entity}), "kaputt": samples.archive({"a.xml": "<a>"}),
                  "ohne Titel": samples.archive({"a.xml": "<dokumente/>"}), "ohne Vorschrift": samples.german(), "doppelt": samples.german(P2, P2_NEW)}
        lost = samples.european(("1", "", "")).replace(b"</body>", b'<p class="title-article-norm">Artikel 2</p></body>')
        european = {"kaputt": b"<html>", "leer": samples._page(""), "ohne Titel": b"<html/>", "Artikel verloren": lost}
        for parse, cases in ((formats.german_law, german), (formats.eu_act, european)):
            for name, content in cases.items():
                with self.subTest(name), self.assertRaises(formats.FormatError):
                    parse(content)
        with patch.object(formats, "MAX_XML", 50), self.assertRaises(formats.FormatError):
            formats.german_law(samples.german(P1))


class RegisterTests(unittest.TestCase):
    def test_register_is_consistent(self):
        self.assertEqual({item.source for item in ACTS.values()} | set(DECISION_SOURCES) | set(POSITION_SOURCES), set(SOURCES))  # ohne eigene Rechtsakte
        self.assertEqual({item.binding for item in ACTS.values() if "Richtlinie" in item.name}, {"transposition"})
        for changes in ({"id": "A"}, {"source": "x"}, {"binding": "x"}, {"sections": ((5, 1),)}):
            with self.subTest(changes), self.assertRaises(ValueError):
                Act(**{"id": "a", "source": "gii", "reference": "a", "abbreviation": "A", "name": "A", "binding": "direct"} | changes)


class LegalCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.web = samples.Web()
        for item in (patch.dict(os.environ, {"KIV_DATA_DIR": temp.name}), patch.object(legal_import, "fetch", self.web),
                     patch.object(legal_import, "_PACE", legal_web.Pace(10 ** 6)), patch.object(legal_web, "RETRY_SECONDS", 0)):
            item.start()
            self.addCleanup(item.stop)

    def load(self, item, today="2026-12-24", now=None):
        with patch.object(legal_import.clock, "utc_now", lambda: now or today + "T10:00:00.000000+00:00"):
            return legal_import.import_act(item, today)

    def count(self, table):
        with closing(sqlite3.connect(legal_path())) as db:
            return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


class ImportTests(LegalCase):
    def test_annexes_with_names_are_never_stored(self):
        item = act("sanktionen-ukraine")
        for content in (samples.european(("2", "", "<p>Gelder werden eingefroren.</p>"), annex="<p>Erika Muster</p>"), samples.european_flat()):
            self.web.european(item, {"2026-10-01": content})
            self.assertEqual(self.load(item), ["new"])
        with closing(sqlite3.connect(legal_path())) as db:
            self.assertEqual({row[0] for row in db.execute("SELECT key FROM legal_provision_versions")}, {"art2", "art1", "art8a"})

    def test_changed_excerpt_is_read_again_although_the_source_is_unchanged(self):
        self.web.german(VVG, samples.german(P1, P2), etag="gleich")
        self.load(replace(VVG, sections=((1, 1),)))
        self.assertEqual(self.load(VVG, "2026-12-25"), ["new"])
        self.assertEqual(self.load(VVG, "2026-12-26"), ["unchanged"])

    def test_unchanged_content_creates_no_version(self):
        self.web.german(VVG, samples.german(P1, P2))
        self.assertEqual(self.load(VVG), ["new"])
        self.web.german(VVG, samples.german(P1, P2, build="2"))  # Neu erzeugte Datei mit gleichem Inhalt
        self.assertEqual(self.load(VVG, "2026-12-25"), ["unchanged"])
        self.assertEqual((self.count("legal_act_versions"), self.count("legal_provision_versions"), self.count("legal_fetches")), (1, 2, 2))
        self.assertEqual(legal_store.overview("2026-12-25")["acts"][0]["succeeded_at"][:10], "2026-12-25")

    def test_changed_provision_creates_exactly_one_new_wording(self):
        self.web.german(VVG, samples.german(P1, P2))
        self.load(VVG)
        self.web.german(VVG, samples.german(P1, P2_NEW, ("§ 3", "Neu", "")))
        self.assertEqual(self.load(VVG, "2027-01-10"), ["new"])
        self.assertEqual((self.count("legal_act_versions"), self.count("legal_provision_versions")), (2, 4))
        details = legal_store.act_details("vvg", "2027-01-10")
        self.assertEqual([(v["state"], v["changes"]) for v in details["versions"]],
                         [("current", {"added": 1, "removed": 0, "changed": 1}), ("past", None)])
        wordings = legal_store.provision_details("vvg", "p2", "2027-01-10")["wordings"]
        self.assertEqual([w["text"] for w in wordings], ["Zwei Monate.", "Ein Monat."])
        self.assertEqual(len(legal_store.provision_details("vvg", "p1", "2027-01-10")["wordings"][0]["versions"]), 2)

    def test_every_earlier_day_and_state_of_knowledge_stays_available(self):
        self.web.european(IDD, {"2024-10-09": samples.european(("1", "Alt", "<p>Falsch.</p>"))})
        self.load(IDD, "2026-12-24")
        self.web.european(IDD, {"2024-10-09": samples.european(("1", "Alt", "<p>Berichtigt.</p>"))})
        self.assertEqual(self.load(IDD, "2026-12-30"), ["new"])
        old, new = (legal_store.act_details("idd", "2026-12-30", "2025-01-01", known) for known in ("2026-12-25T00:00:00.000000+00:00", None))
        self.assertLess(old["version"]["id"], new["version"]["id"])
        self.assertEqual([v["state"] for v in new["versions"]], ["current", "replaced"])
        self.assertIsNone(legal_store.act_details("idd", "2026-12-30", "2024-10-08")["version"])
        self.assertIsNone(legal_store.act_details("idd", "2026-12-30", "2025-01-01", "2026-12-23T00:00:00.000000+00:00")["version"])

    def test_future_versions_are_recognizable_and_older_ones_skipped(self):
        one, two = samples.european(("1", "A", "<p>x</p>"), ("2", "B", "<p>x</p>")), samples.european(("1", "A", "<p>y</p>"))
        self.web.european(IDD, {"2020-01-01": one, "2024-10-09": one, "2027-01-30": two})
        self.assertEqual(self.load(IDD), ["new", "new"])
        details = legal_store.act_details("idd", "2026-12-24")
        self.assertEqual([(v["valid_from"], v["state"]) for v in details["versions"]], [("2027-01-30", "future"), ("2024-10-09", "current")])
        self.assertEqual(details["version"]["valid_from"], "2024-10-09")
        self.assertEqual(legal_store.act_details("idd", "2026-12-24", "2027-02-01")["version"]["valid_from"], "2027-01-30")
        entry = next(item for item in legal_store.overview("2026-12-24")["acts"] if item["id"] == "idd")
        self.assertEqual((entry["future"], entry["current"]["valid_from"]), (1, "2024-10-09"))
        self.assertIsNone(legal_store.provision_details("idd", "art2", "2026-12-24")["wordings"][0]["id"])  # Künftig entfallen
        self.assertEqual(legal_store.act_details("idd", "2027-01-30")["versions"][0]["state"], "current")

    def test_failures_are_recorded_and_cleared_by_the_next_success(self):
        self.assertEqual(self.load(IDD), ["failed"])  # Verzeichnis nicht erreichbar
        self.assertEqual(self.load(VVG), ["failed"])
        self.web.german(VVG, b"<html>Wartung</html>")
        self.assertEqual(self.load(VVG), ["failed"])
        entry = legal_store.overview("2026-12-24")["acts"][0]
        self.assertIn("FormatError", entry["failure"]["detail"])
        self.assertEqual((entry["current"], entry["succeeded_at"]), (None, None))
        self.web.german(VVG, samples.german(P1))
        self.web.european(IDD, {"2024-10-09": samples.european(("1", "A", "<p>x</p>"))})
        self.assertEqual(self.load(VVG) + self.load(IDD), ["new", "new"])
        self.assertEqual([item["failure"] for item in legal_store.overview("2026-12-24")["acts"] if item["current"]], [None, None])

    def test_unreadable_directory_and_missing_current_version_fail(self):
        page = "https://publications.europa.eu/webapi/rdf/sparql"
        for content in (b"<html>", b'{"results": {}}', b'{"results": {"bindings": []}}', b"[]"):
            self.web.pages[page] = (content, "")
            self.assertEqual(self.load(IDD), ["failed"], content)
        self.web.european(IDD, {"2030-01-01": samples.european(("1", "A", ""))})
        self.assertEqual(self.load(IDD), ["failed"])

    def test_the_official_journal_counts_until_an_amendment_is_consolidated(self):
        item = act("dora-meldungen")
        journal = samples.european(("5", "Fristen", "<p>Vier Stunden.</p>")).replace(b"title-article-norm", b"oj-ti-art")
        for versions in ({}, {"2025-02-20": b""}):  # Eine angekündigte Konsolidierung ohne Änderung ist nicht abrufbar
            self.web.european(item, versions)
            self.web.pages["https://publications.europa.eu/resource/celex/32025R0301"] = (journal, "")
            self.load(item)
        details = legal_store.act_details(item.id, "2026-12-24")
        self.assertEqual([(v["valid_from"], v["state"]) for v in details["versions"]], [("2025-03-12", "current")])
        self.web.european(item, {"2026-12-01": samples.european(("5", "Fristen", "<p>Sechs Stunden.</p>"))})
        self.load(item)
        self.assertEqual(legal_store.act_details(item.id, "2026-12-24")["version"]["valid_from"], "2026-12-01")
        self.assertTrue(item.public_url.endswith("CELEX:32025R0301"))

    def test_etag_avoids_the_download_until_the_format_changes(self):
        self.web.german(VVG, samples.german(P1), '"1"')
        self.assertEqual([self.load(VVG), self.load(VVG)], [["new"], ["unchanged"]])
        with patch.object(formats, "VERSION", "zerlegung-test"):
            self.assertEqual(self.load(VVG), ["unchanged"])
        self.assertEqual([etag for _, etag in self.web.calls], ["", '"1"', ""])

    def test_stored_versions_cannot_be_changed(self):
        self.web.german(VVG, samples.german(P1))
        self.load(VVG)
        with closing(sqlite3.connect(legal_path())) as db:
            for table in legal_store._IMMUTABLE_V1:
                column = db.execute(f"SELECT name FROM pragma_table_info('{table}')").fetchone()[0]
                for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET {column} = {column}"):
                    with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                        db.execute(sql)

    def test_failed_storage_leaves_nothing_behind(self):
        self.web.german(VVG, samples.german(P1))
        with patch.object(legal_store.repository, "_fetch", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.load(VVG)
        self.assertEqual((self.count("legal_acts"), self.count("legal_act_versions")), (0, 0))

    def test_parallel_first_imports_store_one_version(self):
        self.web.german(VVG, samples.german(P1, P2))
        results, start = [], threading.Barrier(4)

        def run():
            start.wait()
            results.extend(legal_import.import_act(VVG))
        threads = [threading.Thread(target=run) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(results), ["new"] + ["unchanged"] * 3)

    def test_reading_never_writes(self):
        with legal_store.writing():
            pass
        with legal_store.reading() as db, self.assertRaises(sqlite3.OperationalError):
            db.execute("INSERT INTO legal_acts VALUES ('a', 'gii', 'a', 'DE', '')")

    def test_newer_database_is_not_touched(self):
        with legal_store.writing():
            pass
        with closing(sqlite3.connect(legal_path())) as db:
            db.execute("PRAGMA user_version = 99")
        with self.assertRaises(RuntimeError), legal_store.writing():
            pass

    def test_command_line_reports_each_act_and_failures(self):
        self.web.german(VVG, samples.german(P1))
        for arguments, code, text in ((["vvg"], 0, "VVG: neue Fassung"), (["vvg", "idd"], 1, "IDD: gescheitert")):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(legal_import.main(arguments), code)
            self.assertIn(text, output.getvalue())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            legal_import.main(["fremd"])


class FetchTests(unittest.TestCase):
    """Der echte Abruf mit ersetzter Verbindung."""
    def fetch(self, answer, **options):
        sent = []

        def open_(request_, timeout):
            sent.append(request_)
            if isinstance(answer, Exception):
                raise answer
            return contextlib.nullcontext(SimpleNamespace(read=io.BytesIO(answer).read, headers={"ETag": '"2"'}))
        with patch.object(legal_web.urllib.request, "build_opener", lambda *_: SimpleNamespace(open=open_)):
            return legal_web.fetch("http://publications.europa.eu/a", **options), sent[0]

    def test_request_is_encrypted_neutral_and_conditional(self):
        result, sent = self.fetch(b"x", etag='"1"')
        self.assertEqual((result.content, result.etag, sent.full_url), (b"x", '"2"', "https://publications.europa.eu/a"))
        self.assertEqual((sent.get_header("User-agent"), sent.get_header("If-none-match")), (legal_web.AGENT, '"1"'))

    def test_not_modified_and_other_errors(self):
        error = lambda code: urllib.error.HTTPError("https://x", code, "", Message(), None)
        self.assertIsNone(self.fetch(error(304), etag='"1"')[0].content)
        for code, options in ((404, {"etag": '"1"'}), (304, {})):
            with self.assertRaises(urllib.error.HTTPError):
                self.fetch(error(code), **options)
        with patch.object(formats, "MAX_XML", 3), self.assertRaises(formats.FormatError):
            self.fetch(b"xxxx")

    def test_only_registered_hosts_are_followed(self):
        handler, start = legal_web._Redirects(), legal_web.urllib.request.Request("https://publications.europa.eu/a")
        target = handler.redirect_request(start, None, 303, "", Message(), "http://publications.europa.eu/b")
        self.assertEqual(target.full_url, "https://publications.europa.eu/b")
        for url in ("https://example.invalid/", "file:///etc/passwd", "http://publications.europa.eu:8080/", "http://publications.europa.eu@example.invalid/"):
            with self.subTest(url), self.assertRaises(urllib.error.URLError):
                handler.redirect_request(start, None, 303, "", Message(), url)


class ApiTests(LegalCase):
    def get(self, path, user="internal"):
        answer = request("/api/internal/legal/acts" + path, user=USERS[user])
        return answer.status, answer.json()

    def test_empty_database_is_readable_and_not_created(self):
        status, body = self.get("")
        self.assertEqual((status, len(body["acts"])), (200, len(ACTS)))
        self.assertEqual(self.get("/vvg")[1]["act"]["versions"], [])
        self.assertEqual(self.get("/vvg/provisions/p1")[0], 404)
        self.assertFalse(legal_path().exists())

    def test_acts_and_provisions(self):
        self.web.european(IDD, {"2024-10-09": samples.european(("1", "A", "<p>x</p>")), "2099-01-30": samples.european(("1", "A", "<p>y</p>"))})
        self.load(IDD)
        self.assertEqual(self.get("/idd")[1]["act"]["provisions"], [{"key": "art1", "label": "Artikel 1", "title": "A"}])
        self.assertEqual(self.get("/idd?on=2099-02-01")[1]["act"]["version"]["valid_from"], "2099-01-30")
        self.assertIsNone(self.get("/idd?known=2020-01-01T00:00:00Z")[1]["act"]["version"])
        self.assertEqual([w["text"] for w in self.get("/idd/provisions/art1")[1]["provision"]["wordings"]], ["y", "x"])
        for path, status in (("/fremd", 404), ("/fremd/provisions/art1", 404), ("/idd/provisions/art9", 404), ("/idd?on=x", 400), ("/idd?known=x", 400)):
            self.assertEqual(self.get(path)[0], status, path)

    def test_only_internal_users_may_read(self):
        for user in USERS:
            if user != "internal":
                self.assertEqual(self.get("", user)[0], 403, user)
        self.assertEqual(request("/api/internal/legal/acts", user=None).status, 401)


if __name__ == "__main__":
    unittest.main()
