"""Aufsichtspositionen: Zerlegung, Abruf, Übernahme, eigene Einordnung, Freigabe und Schnittstelle."""
import contextlib
import io
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

import legal_samples as samples
from api_client import USERS, request
from backend.database import legal_store
from backend.database.paths import legal_path
from backend.jobs import legal_decisions, legal_pdf, legal_positions
from backend.modules.law_compliance_reporting.legal import positions
from backend.modules.law_compliance_reporting.legal.formats import FormatError

CIRCULAR = "bafin-rs-09-25-va"
LAWYER = {"username": "recht", "roles": ["internal", "legal"], "customer_id": None}
FILE = "/document/download/0a_en?filename=EIOPA-BoS-14-253-Rev1_GL.pdf"
PDF = """Guidelines on system of governance
                                   EIOPA REGULAR USE

Introduction

1.   These Guidelines are based on Article 41 of Directive
     2009/138/EC.
                                   Page 1/2
\f                                   EIOPA REGULAR USE

Guideline 1 – Policies
2.   The undertaking should write
     policies.
                                   Page 2/2
"""


class FormatTests(unittest.TestCase):
    def test_bafin_page_keeps_numbers_and_skips_navigation(self):
        page = positions.bafin_page(samples.bafin("Aspekte (Art. 275)", "1 Erster Absatz.", "Fortsetzung.", "2 Zweiter.", intro="<p>Zur Vergütung</p><p>Geschäftszeichen: VA 52</p>"))
        self.assertEqual((page.title, page.summary, page.reference, page.published_on, page.repealed), ("Aspekte (Art. 275)", "Zur Vergütung", "VA 52", "2016-12-20", False))
        self.assertEqual(page.passages, (positions.Passage("1. Ziel", "1", "Erster Absatz.\nFortsetzung."), positions.Passage("1. Ziel", "2", "Zweiter.")))

    def test_status_comes_only_from_statements_about_the_document(self):
        self.assertTrue(positions.bafin_page(samples.bafin("Rundschreiben 1/2010 (aufgehoben)", "x")).repealed)
        self.assertFalse(positions.bafin_page(samples.bafin("Rundschreiben 2/2010", "Das Rundschreiben 1/2010 wird aufgehoben.")).repealed)
        for title, text, repealed in (("Guidelines, no longer in force", "", True), ("Guidelines", "These Guidelines have been repealed.", True),
                                      ("Guidelines", "The previous guidelines are repealed.", False)):
            with self.subTest(text or title):
                self.assertEqual(positions.eiopa_page(samples.eiopa(title, description=text)).repealed, repealed)
        page = positions.bafin_page(samples.bafin("Entwurf", "x"))
        self.assertEqual(positions.position("consultation", page).status, "draft")

    def test_eiopa_page_prefers_the_official_german_file(self):
        files = [("Feedback statement", "en", "/document/download/1_en?filename=a.pdf"), ("Guidelines", "en", "/document/download/2_en?filename=EIOPA-BoS-14-253.pdf"),
                 ("Guidelines", "bg", "/document/download/2_bg?filename=b.pdf"), ("Guidelines", "de", "/document/download/2_de?filename=b.pdf")]
        page = positions.eiopa_page(samples.eiopa("Guidelines", *files, description="They are applicable from 30 January 2027."))
        self.assertEqual((page.published_on, page.applicable_from), ("2026-11-24", "2027-01-30"))
        self.assertEqual(positions.main_document(page.documents)[2], "/document/download/2_de?filename=b.pdf")
        self.assertEqual(positions.main_document(page.documents[:2])[1:], ("en", files[1][2]))

    def test_references_match_across_spellings(self):
        for text, key in (("EIOPA-BoS-14/253", "14-253"), ("EIOPA-BoS-14-253_DE", "14-253"), ("EIOPA-BoS-2021/456", "21-456"), ("EIOPA-BoS-20-002", "20-2"),
                          ("EIOPA-CP- 13/08", "cp-13-8"), ("EIOPA-BoS-14-253-Rev1", "14-253-rev1"), ("EIOPA", "")):
            self.assertEqual(positions.reference_key(text), key, text)

    def test_pdf_text_loses_headers_and_joins_lines(self):
        found = positions.pdf_passages(PDF)
        self.assertEqual([(item.section, item.number, item.text) for item in found if item.number],
                         [("Introduction", "1", "These Guidelines are based on Article 41 of Directive 2009/138/EC."),
                          ("Guideline 1 – Policies", "2", "The undertaking should write policies.")])
        self.assertNotIn("Page", str(found))
        contents = "Inhalt\n" + "\n".join(f"{number}. Abschnitt    {number}" for number in range(1, 8)) + "\f1. Abschnitt\n\nText."
        self.assertEqual(positions.pdf_passages(contents), (positions.Passage("1. Abschnitt", "", "Text."),))

    def test_adoption_table(self):
        stand, rows = positions.adoption_table(samples.adoptions(("EIOPA-BoS-14/253", "Titel", "41640", "42370", "partially non-compliant", "Leitlinie 14")))
        self.assertEqual((stand, rows), ("2026-11-18", (positions.Adoption("EIOPA-BoS-14/253", "Titel", "2014-01-01", "2016-01-01", "partially non-compliant", "Leitlinie 14"),)))

    def test_unreadable_sources_are_rejected(self):
        for call in (lambda: positions.adoption_table(b"x"), lambda: positions.adoption_table(samples.adoptions()), lambda: positions.adoption_table(samples.archive({"a": "b"})),
                     lambda: positions.bafin_page(b"<h1>Ohne Datum</h1>"), lambda: positions.eiopa_page(b"<h1>x</h1>"), lambda: legal_pdf.text(b"<html>")):
            with self.assertRaises(FormatError):
                call()


class PositionCase(unittest.TestCase):
    def setUp(self):
        self.web, self.pdf = samples.Supervisors(), {"available": True}
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for item in (patch.dict(os.environ, {"KIV_DATA_DIR": temp.name}), patch.object(legal_positions, "fetch", self.web),
                     patch.object(legal_positions, "LIMITS", {"bafin": (10 ** 6, 2, 0, 1), "eiopa": (10 ** 6, 1, 0, 1)}),
                     patch.object(legal_pdf, "available", lambda: self.pdf["available"]), patch.object(legal_pdf, "text", lambda content, columns=False: content.decode())):
            item.start()
            self.addCleanup(item.stop)

    def run_at(self, source, now="2026-12-20T10:00:00.000000+00:00"):
        with patch.object(legal_positions.clock, "utc_now", lambda: now):
            return legal_positions.import_positions(source)

    def governance(self, name="guidelines-system-governance", **options):
        self.web.guideline(name, samples.eiopa("Guidelines on governance", ("Guidelines on governance", "en", FILE), **options))
        self.web.pages[self.web.EIOPA + FILE.split("?")[0]] = PDF.encode()

    def details(self, position_id=CIRCULAR, today="2026-12-20"):
        return legal_store.position_details(position_id, today)


class ImportTests(PositionCase):
    def test_second_run_creates_no_version_and_a_change_exactly_one(self):
        self.web.drafts = ["/SharedDocs/Downloads/DE/Konsultation/2025/dl_kon_05_2025_mago_va.html", "/SharedDocs/Downloads/DE/Konsultation/2025/dl_kon_05_stellungnahme_x_va.html"]
        self.web.pages[self.web.BAFIN + self.web.drafts[0]] = samples.bafin("Entwurf Muster", "x", document="/d.pdf")
        self.web.pages[self.web.BAFIN + "/d.pdf"] = b"1. Ziel\n\nEntwurf zu Art. 275 DVO (EU) 2015/35."
        first = self.run_at("bafin")
        self.assertEqual((first.result, first.found, first.counts["new"], first.adoptions), ("complete", 2, 2, 1))
        self.assertEqual((self.run_at("bafin").counts["unchanged"], self.run_at("bafin").adoptions), (2, 0))
        self.web.pages[self.web.BAFIN + self.web.CIRCULAR] = samples.bafin("Rundschreiben 09/2025 (VA) – Muster", "1 Nach § 26 VAG gilt Neues.")
        self.assertEqual(self.run_at("bafin").counts["changed"], 1)
        found, draft = self.details(), self.details("bafin-kon-05-2025-mago-va")
        self.assertEqual((len(found["versions"]), found["state"], [item["name"] for item in found["citations"]]), (2, "current", ["§ 26 VAG"]))
        self.assertEqual((found["reference"], found["binding"]["id"], found["publisher"]), ("Rundschreiben 09/2025 (VA)", "practice", "Bundesanstalt für Finanzdienstleistungsaufsicht"))
        self.assertEqual((draft["state"], draft["document_url"], [item["key"] for item in draft["citations"]]), ("draft", "https://www.bafin.de/d.pdf?__blob=publicationFile&v=2", ["art275"]))

    def test_eiopa_loads_only_new_and_changed_documents(self):
        self.governance(description="Applicable from 30 January 2027.")
        self.web.guideline("irsg-advice-guidelines", b"")
        self.assertEqual(self.run_at("eiopa").counts["new"], 1)
        found = self.details("eiopa-guidelines-system-governance")
        self.assertEqual((found["state"], found["language"], found["binding"]["id"], [item["name"] for item in found["citations"]]),
                         ("future", "en", "comply_or_explain", ["Art. 41 Solvency II"]))
        self.assertEqual(self.details("eiopa-guidelines-system-governance", "2027-01-30")["state"], "current")
        self.web.calls.clear()
        self.assertEqual(self.run_at("eiopa").found, 1)
        self.assertEqual(self.web.calls, [self.web.EIOPA + "/sitemap.xml"])

    def test_rejected_documents_are_caught_up_later(self):
        self.governance()
        file = self.web.EIOPA + FILE.split("?")[0]
        self.web.rejected = {file}
        self.assertEqual(self.run_at("eiopa").result, "partial")
        self.assertEqual(self.details("eiopa-guidelines-system-governance")["passages"], [])
        self.web.rejected = set()
        self.assertEqual(self.run_at("eiopa").counts["changed"], 1)
        self.assertTrue(self.details("eiopa-guidelines-system-governance")["passages"])
        for number in range(6):
            self.governance(f"guidelines-{number}")
        self.web.rejected = {f"{self.web.EIOPA}/publications/guidelines-{number}_en" for number in range(6)}
        self.web.calls.clear()
        stopped = self.run_at("eiopa")
        self.assertEqual((stopped.result, len(self.web.calls)), ("partial", 4))  # Seitenübersicht und drei Ablehnungen
        self.assertIn("3 Dokumente bleiben offen", stopped.errors[-1])

    def test_important_topics_come_first_because_the_provider_allows_few_calls(self):
        for name in ("guidelines-basis-risk", "guidelines-complaints-handling-insurance-undertakings", "guidelines-restrictions", "opinion-artificial-intelligence-governance"):
            self.governance(name)
        self.run_at("eiopa")
        order = [call.rsplit("/", 1)[1].removesuffix("_en") for call in self.web.calls if "/publications/" in call]
        self.assertEqual(order, ["guidelines-complaints-handling-insurance-undertakings", "opinion-artificial-intelligence-governance", "guidelines-basis-risk", "guidelines-restrictions"])

    def test_without_pdf_program_the_text_follows_later(self):
        self.governance()
        self.pdf["available"] = False
        self.run_at("eiopa")
        self.assertEqual(self.details("eiopa-guidelines-system-governance")["passages"], [])
        self.pdf["available"] = True
        self.assertEqual(self.run_at("eiopa").counts["changed"], 1)

    def test_adoption_note_can_end_a_guideline(self):
        self.governance(day="1 January 2014")
        self.web.pages[self.web.EIOPA + FILE.split("?")[0]] = PDF.replace("Introduction", "EIOPA-BoS-14/253\n\nIntroduction").encode()
        self.web.guideline("guidelines-system-governance", samples.eiopa("Guidelines", ("Guidelines", "en", FILE.replace("EIOPA-BoS-14-253-Rev1_GL", "x"))))
        self.run_at("bafin")
        self.run_at("eiopa")
        self.assertEqual((self.details("eiopa-guidelines-system-governance")["adoption"]["statement"], self.details("eiopa-guidelines-system-governance")["state"]), ("compliant", "current"))
        self.web.pages[self.web.BAFIN + self.web.TABLE + ".xlsx"] = samples.adoptions(("EIOPA-BoS-14/253", "T", "41640", "42370", "compliant", "Die Leitlinien wurden aufgehoben."))
        self.assertEqual(self.run_at("bafin").adoptions, 1)
        self.assertEqual(self.details("eiopa-guidelines-system-governance")["state"], "repealed")

    def test_document_missing_in_a_complete_run_is_marked(self):
        self.run_at("bafin")
        self.web.links = ["/SharedDocs/Veroeffentlichungen/DE/Merkblatt/VA/mb_neu.html"]
        self.web.pages[self.web.BAFIN + self.web.links[0]] = samples.bafin("Merkblatt", "x")
        self.run_at("bafin", "2026-12-21T10:00:00.000000+00:00")
        self.assertEqual((self.details()["delisted"], self.details("bafin-mb-neu")["delisted"]), (True, False))

    def test_command_line(self):
        for pages, code, text in ((self.web.pages, 0, "1 gefunden, 1 neu"), ({}, 1, "mit Fehlern")):
            self.web.pages = pages
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(legal_positions.main(["bafin"]), code)
            self.assertIn(text, output.getvalue())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            legal_positions.main(["fremd"])

    def test_database_of_part_two_is_upgraded_and_keeps_its_runs(self):
        with patch.object(legal_store, "MIGRATIONS", legal_store.MIGRATIONS[:2]), legal_store.writing() as db:
            db.execute("INSERT INTO legal_decision_runs VALUES (1, 'ris', '2026-12-01', '2026-12-01', 'complete', '', 1, 1, 0, 0, 0)")
        self.assertEqual(legal_store.last_complete_run("ris"), "2026-12-01")
        self.assertEqual(legal_store.position_overview()["counts"], [])


class ClassificationTests(PositionCase):
    def setUp(self):
        super().setUp()
        self.run_at("bafin")

    def body(self, **changes):
        return {"version_id": self.details()["version_id"], "adoption": "open", "relation": "specifies", "stance": "follow", "reasoning": "Gilt für unsere Geschäftsorganisation.",
                "scopes": {"line": ["privathaftpflicht"], "process": ["claim-handling"]}} | changes

    def send(self, path="", body=None, user=USERS["internal"], position_id=CIRCULAR):
        answer = request(f"/api/internal/legal/positions/{position_id}/classifications{path}", self.body() if body is None else body, user)
        return answer.status, answer.json()

    def test_history_release_and_separation_from_the_wording(self):
        before = self.details()["passages"]
        status, made = self.send()
        self.assertEqual(status, 200)
        self.assertEqual(self.send(f"/{made['id']}/release", {})[0], 403)
        self.assertEqual(self.send(f"/{made['id']}/release", {}, LAWYER)[0], 200)
        self.assertEqual(self.send(f"/{made['id']}/release", {}, LAWYER)[0], 400)
        self.assertEqual(self.send(body=self.body(stance="deviate"))[0], 200)
        found = self.details()
        self.assertEqual([(item["stance"]["id"], item["actor"], item["released_by"]) for item in found["history"]], [("deviate", "internal", None), ("follow", "internal", "recht")])
        self.assertEqual((found["passages"], found["classification"]["scopes"]), (before, {"line": ["privathaftpflicht"], "process": ["claim-handling"]}))

    def test_invalid_classifications_are_rejected(self):
        for changes in ({"stance": "x"}, {"adoption": None}, {"reasoning": "kurz"}, {"reasoning": 5}, {"scopes": {"line": ["fremd"]}}, {"scopes": {"fremd": []}}, {"scopes": []},
                        {"scopes": {}}, {"version_id": 99}, {"version_id": True}, {"mehr": 1}):
            with self.subTest(changes):
                self.assertEqual(self.send(body=self.body(**changes))[0], 400)
        self.assertEqual(self.send(body=[])[0], 400)
        self.assertEqual(self.send(position_id="bafin-fremd")[0], 404)
        for number in ("99", "x"):
            self.assertEqual(self.send(f"/{number}/release", {}, LAWYER)[0], 404)
        self.assertEqual(self.details()["history"], [])

    def test_new_version_and_matching_decision_require_a_new_check(self):
        number = self.send()[1]["id"]
        self.assertEqual(self.details()["recheck"], [])
        courts = samples.Courts()
        courts.federal["KORE1"] = samples.judgment(norms=(("VAG", "§ 23", ""),), day="2026-11-01")
        courts.federal["KORE2"] = samples.judgment("KORE2", norms=(("VAG", "§ 23", ""),), day="2016-02-01", file="IV ZR 9/16")
        with patch.object(legal_decisions, "fetch", courts), patch.object(legal_decisions, "PACES", {"ris": 10 ** 6}):
            legal_decisions.import_decisions("ris")
        (reason,) = self.details()["recheck"]
        self.assertIn("IV ZR 1/20", reason)
        self.assertNotIn("IV ZR 9/16", reason)  # älter als die Position
        self.web.pages[self.web.BAFIN + self.web.CIRCULAR] = samples.bafin("Rundschreiben 09/2025 (VA) – Muster", "1 Neu.")
        self.run_at("bafin")
        self.assertIn("neue Fassung", self.details()["recheck"][0])
        self.assertEqual(self.send(f"/{number}/release", {}, LAWYER)[0], 400)
        self.assertEqual(self.send()[0], 200)
        self.assertEqual(self.details()["recheck"], [])

    def test_stored_positions_and_classifications_cannot_be_changed(self):
        number = self.send()[1]["id"]
        self.send(f"/{number}/release", {}, LAWYER)
        with closing(sqlite3.connect(legal_path())) as db:
            for table in legal_store._IMMUTABLE_V3:
                column = db.execute(f"SELECT name FROM pragma_table_info('{table}')").fetchone()[0]
                for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET {column} = {column}"):
                    with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                        db.execute(sql)


class ApiTests(PositionCase):
    def get(self, path, user="internal"):
        answer = request("/api/internal/legal/" + path, user=USERS[user])
        return answer.status, answer.json()

    def test_empty_database(self):
        self.assertEqual(self.get("positions")[1]["total"], 0)
        self.assertEqual((self.get("adoptions")[1], self.get("positions/x")[0]), ({"adoptions": []}, 404))
        self.assertEqual(self.get("acts/vag/provisions/p23/positions")[1]["total"], 0)
        self.assertFalse(legal_path().exists())

    def test_search_filters_and_provisions(self):
        self.governance()
        self.run_at("bafin")
        self.run_at("eiopa")
        guideline = "eiopa-guidelines-system-governance"
        for query, expected in (("", [guideline, CIRCULAR]), ("source=bafin", [CIRCULAR]), ("kind=guideline", [guideline]), ("state=draft", []), ("stance=none", [guideline, CIRCULAR]),
                                ("stance=follow", []), ("q=muster%20vag", [CIRCULAR]), ("q=253", [guideline]), ("q=%25", []), ("page=2", [])):
            with self.subTest(query):
                self.assertEqual([item["id"] for item in self.get("positions?" + query)[1]["positions"]], expected)
        (cited,) = self.get("acts/vag/provisions/p23/positions")[1]["positions"]
        self.assertEqual((cited["id"], cited["places"]), (CIRCULAR, ["Rn. 1"]))
        self.assertEqual(self.get("adoptions")[1]["adoptions"][0]["reference"], "EIOPA-BoS-14/253")
        self.assertFalse(self.get("positions/" + CIRCULAR)[1]["can_release"])
        for path, status in (("positions?state=x", 400), ("positions?page=0", 400), ("positions?q=" + "a" * 201, 400), ("acts/fremd/provisions/p1/positions", 404)):
            self.assertEqual(self.get(path)[0], status, path)

    def test_only_internal_users_may_read(self):
        for path in ("positions", "positions/x", "adoptions", "acts/vag/provisions/p23/positions"):
            for user in ("customer", "technical"):
                self.assertEqual(self.get(path, user)[0], 403, (path, user))


if __name__ == "__main__":
    unittest.main()
